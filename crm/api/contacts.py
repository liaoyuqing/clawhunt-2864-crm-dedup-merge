"""Contact duplicate-check and merge endpoints."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_session
from ..dedup.contact import DuplicateMatch, find_duplicates
from ..dedup.normalize import normalize_contact
from ..deps import (
    PERM_CONTACT_MERGE,
    PERM_CONTACT_READ,
    RequestContext,
    require_permission,
)
from ..models import Company, Contact, Interaction
from ..schemas import DuplicateCheckRequest, MergeRequest
from ..services.merge import preview_merge, merge_contacts

router = APIRouter(prefix="/api/crm/contacts", tags=["crm-contacts"])

SessionDep = Annotated[Session, Depends(get_session)]
ReadContext = Annotated[RequestContext, Depends(require_permission(PERM_CONTACT_READ))]
MergeContext = Annotated[RequestContext, Depends(require_permission(PERM_CONTACT_MERGE))]


def _company_name(session: Session, org_id: uuid.UUID, company_id: uuid.UUID | None) -> str | None:
    if company_id is None:
        return None
    company = session.get(Company, company_id)
    if company is None or company.org_id != org_id or company.deleted_at is not None:
        return None
    return company.name


def _require_company(
    session: Session, org_id: uuid.UUID, company_id: uuid.UUID | None
) -> str | None:
    name = _company_name(session, org_id, company_id)
    if company_id is not None and name is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "CRM_COMPANY_NOT_FOUND", "message": f"company {company_id} not found"},
        )
    return name


def _serialize_match(match: DuplicateMatch) -> dict:
    return {
        "contact_id": match.contact_id,
        "score": match.score,
        "matched_rules": list(match.matched_rules),
        "name": match.name,
        "mobile": match.mobile,
        "email": match.email,
        "company_id": match.company_id,
        "company_name": match.company_name,
    }


@router.post("/duplicate-check")
def duplicate_check(
    payload: DuplicateCheckRequest,
    session: SessionDep,
    context: ReadContext,
) -> dict:
    company_name = _require_company(session, context.org_id, payload.company_id)
    probe = normalize_contact(
        name=payload.name,
        mobile=payload.mobile,
        email=payload.email,
        company_id=payload.company_id,
        company_name=company_name,
    )
    matches = find_duplicates(session, org_id=context.org_id, probe=probe)
    return {
        "matches": [_serialize_match(match) for match in matches],
        "count": len(matches),
        "probe": {
            "name": probe.name,
            "mobile": probe.mobile,
            "email": probe.email,
            "company_id": probe.company_id,
        },
    }


@router.post("/merge/preview")
def merge_preview(
    payload: MergeRequest,
    session: SessionDep,
    context: MergeContext,
) -> dict:
    return preview_merge(session, org_id=context.org_id, request=payload)


@router.post("/merge")
def merge(
    payload: MergeRequest,
    session: SessionDep,
    context: MergeContext,
) -> dict:
    return merge_contacts(session, org_id=context.org_id, request=payload)


@router.get("/{contact_id}")
def get_contact(
    contact_id: uuid.UUID,
    session: SessionDep,
    context: ReadContext,
) -> dict:
    contact = session.get(Contact, contact_id)
    if contact is None or contact.org_id != context.org_id or contact.deleted_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "CRM_CONTACT_NOT_FOUND", "message": f"contact {contact_id} not found"},
        )
    return {
        "id": contact.id,
        "name": contact.name,
        "mobile": contact.mobile,
        "email": contact.email,
        "wechat_unionid": contact.wechat_unionid,
        "wechat_openid": contact.wechat_openid,
        "wechat_bound_at": contact.wechat_bound_at,
        "company_id": contact.company_id,
        "company_name": _company_name(session, context.org_id, contact.company_id),
        "member_level": contact.member_level,
        "merged_into_id": contact.merged_into_id,
        "deleted_at": contact.deleted_at,
    }


@router.get("/{contact_id}/duplicates")
def contact_duplicates(
    contact_id: uuid.UUID,
    session: SessionDep,
    context: ReadContext,
) -> dict:
    contact = session.get(Contact, contact_id)
    if contact is None or contact.org_id != context.org_id or contact.deleted_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "CRM_CONTACT_NOT_FOUND", "message": f"contact {contact_id} not found"},
        )
    company_name = _company_name(session, context.org_id, contact.company_id)
    probe = normalize_contact(
        name=contact.name,
        mobile=contact.mobile,
        email=contact.email,
        wechat_unionid=contact.wechat_unionid,
        company_id=contact.company_id,
        company_name=company_name,
    )
    matches = find_duplicates(
        session,
        org_id=context.org_id,
        probe=probe,
        exclude_contact_id=contact.id,
    )
    return {
        "contact_id": contact.id,
        "matches": [_serialize_match(match) for match in matches],
        "count": len(matches),
    }


@router.get("/{contact_id}/interactions")
def contact_interactions(
    contact_id: uuid.UUID,
    session: SessionDep,
    context: ReadContext,
) -> dict:
    contact = session.get(Contact, contact_id)
    if contact is None or contact.org_id != context.org_id or contact.deleted_at is not None:
        raise HTTPException(
            status_code=404,
            detail={"code": "CRM_CONTACT_NOT_FOUND", "message": f"contact {contact_id} not found"},
        )
    rows = session.scalars(
        select(Interaction)
        .where(
            Interaction.org_id == context.org_id,
            Interaction.contact_id == contact_id,
        )
        .order_by(Interaction.occurred_at, Interaction.id)
    ).all()
    return {
        "contact_id": contact.id,
        "count": len(rows),
        "items": [
            {
                "id": row.id,
                "contact_id": row.contact_id,
                "channel": row.channel,
                "subject": row.subject,
                "occurred_at": row.occurred_at,
            }
            for row in rows
        ],
    }
