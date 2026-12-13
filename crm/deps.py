"""Request context and permission checks.

The identity provider (S2-IAM) is stubbed: a gateway is expected to forward the
authenticated org, user and permission codes. Replace `request_context` with a
authentication introspection call when S2-IAM is integrated; the permission codes
stay the same.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException

PERM_CONTACT_READ = "crm.contact.read"
PERM_CONTACT_MERGE = "crm.contact.merge"


@dataclass(frozen=True)
class RequestContext:
    org_id: uuid.UUID
    user_id: uuid.UUID | None
    permissions: frozenset[str]


def _parse_uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=401,
            detail={"code": "CRM_UNAUTHENTICATED", "message": f"invalid {field} header"},
        ) from exc


def request_context(
    x_org_id: Annotated[str | None, Header(alias="X-Org-Id")] = None,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
    x_permissions: Annotated[str | None, Header(alias="X-Permissions")] = None,
) -> RequestContext:
    if not x_org_id:
        raise HTTPException(
            status_code=401,
            detail={"code": "CRM_UNAUTHENTICATED", "message": "X-Org-Id header is required"},
        )
    org_id = _parse_uuid(x_org_id, "X-Org-Id")
    user_id = _parse_uuid(x_user_id, "X-User-Id") if x_user_id else None
    permissions = frozenset(
        item.strip() for item in (x_permissions or "").split(",") if item.strip()
    )
    return RequestContext(org_id=org_id, user_id=user_id, permissions=permissions)


def require_permission(code: str):
    """Build a dependency that requires one permission code."""

    def dependency(
        context: Annotated[RequestContext, Depends(request_context)],
    ) -> RequestContext:
        if code not in context.permissions:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "CRM_FORBIDDEN",
                    "message": f"missing permission {code}",
                },
            )
        return context

    return dependency
