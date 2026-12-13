from __future__ import annotations

import uuid

DEFAULT_PERMISSIONS = ("crm.contact.read", "crm.contact.merge")


def auth_headers(
    org_id: uuid.UUID, permissions: tuple[str, ...] = DEFAULT_PERMISSIONS
) -> dict[str, str]:
    return {
        "X-Org-Id": str(org_id),
        "X-User-Id": str(uuid.uuid4()),
        "X-Permissions": ",".join(permissions),
    }


def merge_body(
    master_id: uuid.UUID,
    duplicate_ids: list[uuid.UUID],
    *,
    field_choices: dict[str, str] | None = None,
    confirm: bool = True,
) -> dict:
    return {
        "master_id": str(master_id),
        "duplicate_ids": [str(item) for item in duplicate_ids],
        "field_choices": field_choices or {},
        "confirm": confirm,
    }
