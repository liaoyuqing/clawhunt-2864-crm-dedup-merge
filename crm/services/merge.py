"""Contact merge service: row locking, conflict checks, field selection and migration."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..models import Contact, Interaction, Lead
from ..schemas import MergeRequest
from .change_log import record_change

MERGE_FIELDS = (
    "name",
    "mobile",
    "email",
    "wechat_unionid",
    "wechat_openid",
    "wechat_bound_at",
    "company_id",
)
CONFLICT_FIELDS = ("name", "mobile", "email", "wechat_unionid", "company_id")
LEVEL_ORDER = {"none": 0, "staff": 1, "primary": 2}


class MergeError(Exception):
    status_code = 409
    code = "CRM_MERGE_CONFLICT"

    def __init__(self, message: str, *, conflicts: list | None = None) -> None:
        super().__init__(message)
        self.conflicts = conflicts or []


class MergeValidationError(MergeError):
    status_code = 400
    code = "CRM_MERGE_INVALID"


class MergeNotFoundError(MergeError):
    status_code = 404
    code = "CRM_CONTACT_NOT_FOUND"


class WechatConflictError(MergeError):
    code = "CRM_MERGE_WECHAT_CONFLICT"


class PrimaryConflictError(MergeError):
    code = "CRM_MERGE_PRIMARY_CONFLICT"


def _is_empty(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _load_contacts(
    session: Session,
    org_id: uuid.UUID,
    contact_ids: set[uuid.UUID],
    *,
    for_update: bool,
) -> dict[uuid.UUID, Contact]:
    statement = select(Contact).where(
        Contact.org_id == org_id,
        Contact.id.in_(contact_ids),
    )
    if for_update:
        # Lock every participating row in ascending id order to avoid deadlocks.
        statement = statement.order_by(Contact.id).with_for_update()
    return {contact.id: contact for contact in session.scalars(statement).all()}


def _validate_targets(
    session: Session,
    org_id: uuid.UUID,
    request: MergeRequest,
    *,
    for_update: bool,
) -> tuple[Contact, list[Contact]]:
    contact_ids = {request.master_id, *request.duplicate_ids}
    found = _load_contacts(session, org_id, contact_ids, for_update=for_update)

    master = found.get(request.master_id)
    if master is None or master.deleted_at is not None:
        raise MergeNotFoundError(f"master contact {request.master_id} not found")
    if master.merged_into_id is not None:
        raise MergeValidationError(f"master contact {request.master_id} was already merged")
    if request.master_id in request.duplicate_ids:
        raise MergeValidationError("master_id must not be listed in duplicate_ids")

    duplicates: list[Contact] = []
    for duplicate_id in sorted(request.duplicate_ids):
        contact = found.get(duplicate_id)
        if contact is None or contact.deleted_at is not None:
            raise MergeNotFoundError(
                f"duplicate contact {duplicate_id} not found in this organization"
            )
        if contact.merged_into_id is not None:
            raise MergeValidationError(f"duplicate contact {duplicate_id} was already merged")
        duplicates.append(contact)
    return master, duplicates


def _wechat_conflicts(master: Contact, duplicates: list[Contact]) -> list[dict]:
    bound: list[dict] = []
    for contact in [master, *duplicates]:
        unionid = (contact.wechat_unionid or "").strip()
        if unionid:
            bound.append({"contact_id": contact.id, "wechat_unionid": unionid})
    if len({item["wechat_unionid"] for item in bound}) > 1:
        return bound
    return []


def _select_value(
    field: str,
    master: Contact,
    duplicates: list[Contact],
    choices: dict[str, str],
):
    choice = choices.get(field, "auto")
    if choice == "master":
        return getattr(master, field)
    if choice == "duplicate":
        for duplicate in duplicates:
            value = getattr(duplicate, field)
            if not _is_empty(value):
                return value
    value = getattr(master, field)
    if not _is_empty(value):
        return value
    for duplicate in duplicates:
        value = getattr(duplicate, field)
        if not _is_empty(value):
            return value
    return getattr(master, field)


def _effective_company_id(
    master: Contact,
    duplicates: list[Contact],
    choices: dict[str, str],
) -> uuid.UUID | None:
    return _select_value("company_id", master, duplicates, choices)


def _primary_conflicts(
    duplicates: list[Contact],
    effective_company_id: uuid.UUID | None,
) -> list[dict]:
    conflicts = []
    for duplicate in duplicates:
        if duplicate.member_level != "primary" or duplicate.company_id is None:
            continue
        if duplicate.company_id != effective_company_id:
            conflicts.append(
                {
                    "contact_id": duplicate.id,
                    "company_id": duplicate.company_id,
                    "member_level": "primary",
                }
            )
    return conflicts


def _result_member_level(master: Contact, duplicates: list[Contact]) -> str:
    contacts = [master, *duplicates]
    return max(contacts, key=lambda item: LEVEL_ORDER.get(item.member_level, 0)).member_level


def _field_conflicts(master: Contact, duplicates: list[Contact]) -> list[dict]:
    conflicts = []
    for field in CONFLICT_FIELDS:
        master_value = getattr(master, field)
        differing = []
        for duplicate in duplicates:
            value = getattr(duplicate, field)
            if not _is_empty(master_value) and not _is_empty(value) and value != master_value:
                differing.append({"duplicate_id": duplicate.id, "value": value})
        if differing:
            conflicts.append(
                {"field": field, "master_value": master_value, "duplicates": differing}
            )
    return conflicts


def _migration_counts(
    session: Session,
    org_id: uuid.UUID,
    duplicate_ids: list[uuid.UUID],
) -> dict[str, int]:
    interactions = session.scalar(
        select(func.count())
        .select_from(Interaction)
        .where(
            Interaction.org_id == org_id,
            Interaction.contact_id.in_(duplicate_ids),
        )
    )
    leads = session.scalar(
        select(func.count())
        .select_from(Lead)
        .where(Lead.org_id == org_id, Lead.contact_id.in_(duplicate_ids))
    )
    return {"interactions": int(interactions or 0), "leads": int(leads or 0)}


def preview_merge(
    session: Session,
    *,
    org_id: uuid.UUID,
    request: MergeRequest,
) -> dict:
    """Read-only preview: no row is locked or written."""
    master, duplicates = _validate_targets(session, org_id, request, for_update=False)
    duplicate_ids = [contact.id for contact in duplicates]
    effective_company_id = _effective_company_id(master, duplicates, request.field_choices)
    wechat_conflicts = _wechat_conflicts(master, duplicates)
    primary_conflicts = _primary_conflicts(duplicates, effective_company_id)
    blocking = []
    if wechat_conflicts:
        blocking.append("CRM_MERGE_WECHAT_CONFLICT")
    if primary_conflicts:
        blocking.append("CRM_MERGE_PRIMARY_CONFLICT")

    return {
        "master_id": master.id,
        "duplicate_ids": duplicate_ids,
        "field_conflicts": _field_conflicts(master, duplicates),
        "migration": _migration_counts(session, org_id, duplicate_ids),
        "member_level": _result_member_level(master, duplicates),
        "effective_company_id": effective_company_id,
        "wechat_conflicts": wechat_conflicts,
        "primary_conflicts": primary_conflicts,
        "blocking": blocking,
        "writes": False,
    }


def _contact_payload(contact: Contact) -> dict:
    return {
        "id": contact.id,
        "name": contact.name,
        "mobile": contact.mobile,
        "email": contact.email,
        "wechat_unionid": contact.wechat_unionid,
        "wechat_openid": contact.wechat_openid,
        "wechat_bound_at": contact.wechat_bound_at,
        "company_id": contact.company_id,
        "member_level": contact.member_level,
        "merged_into_id": contact.merged_into_id,
        "deleted_at": contact.deleted_at,
    }


def merge_contacts(
    session: Session,
    *,
    org_id: uuid.UUID,
    request: MergeRequest,
) -> dict:
    if request.confirm is not True:
        raise MergeValidationError("confirm=true is required to merge contacts")

    master, duplicates = _validate_targets(session, org_id, request, for_update=True)

    wechat_conflicts = _wechat_conflicts(master, duplicates)
    if wechat_conflicts:
        raise WechatConflictError(
            "contacts are bound to different WeChat unionids; unbind one side first",
            conflicts=wechat_conflicts,
        )

    effective_company_id = _effective_company_id(master, duplicates, request.field_choices)
    primary_conflicts = _primary_conflicts(duplicates, effective_company_id)
    if primary_conflicts:
        raise PrimaryConflictError(
            "a duplicate contact is the primary member of another company; transfer it first",
            conflicts=primary_conflicts,
        )

    member_level = _result_member_level(master, duplicates)
    selected = {
        field: _select_value(field, master, duplicates, request.field_choices)
        for field in MERGE_FIELDS
    }

    # Clear every unique identity value on the merged records before writing the
    # master values. PostgreSQL validates partial unique indexes per statement,
    # so the flush below is required to avoid a transient duplicate key.
    for duplicate in duplicates:
        duplicate.mobile = None
        duplicate.email = None
        duplicate.wechat_unionid = None
        duplicate.wechat_openid = None
    session.flush()

    for field, value in selected.items():
        setattr(master, field, value)
    master.member_level = member_level
    session.flush()

    duplicate_ids = [duplicate.id for duplicate in duplicates]
    interaction_count = session.execute(
        update(Interaction)
        .where(
            Interaction.org_id == org_id,
            Interaction.contact_id.in_(duplicate_ids),
        )
        .values(contact_id=master.id, updated_at=func.now())
    ).rowcount or 0
    lead_count = session.execute(
        update(Lead)
        .where(Lead.org_id == org_id, Lead.contact_id.in_(duplicate_ids))
        .values(contact_id=master.id, updated_at=func.now())
    ).rowcount or 0

    deleted_at = datetime.now(timezone.utc)
    for duplicate in duplicates:
        duplicate.merged_into_id = master.id
        duplicate.deleted_at = deleted_at
    session.flush()

    record_change(
        session,
        org_id=org_id,
        action="merge",
        entity_type="crm_contact",
        entity_id=master.id,
        payload={
            "merged_ids": [str(contact_id) for contact_id in duplicate_ids],
            "interactions": int(interaction_count),
            "leads": int(lead_count),
            "member_level": member_level,
        },
    )
    session.commit()

    return {
        "master_id": master.id,
        "merged_ids": duplicate_ids,
        "member_level": member_level,
        "migrated": {
            "interactions": int(interaction_count),
            "leads": int(lead_count),
        },
        "master": _contact_payload(master),
    }
