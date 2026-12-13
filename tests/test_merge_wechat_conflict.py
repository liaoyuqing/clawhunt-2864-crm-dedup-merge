"""AC3: different WeChat unionids return 409 and both rows stay untouched."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select

from crm.models import Contact
from tests.factories import make_contact
from tests.helpers import auth_headers, merge_body

TRACKED = (
    "name",
    "mobile",
    "email",
    "wechat_unionid",
    "wechat_openid",
    "wechat_bound_at",
    "company_id",
    "member_level",
    "merged_into_id",
    "deleted_at",
    "created_at",
    "updated_at",
)


def snapshot(session, contact_id) -> dict:
    session.expire_all()
    contact = session.get(Contact, contact_id)
    return {field: getattr(contact, field) for field in TRACKED}


def test_different_unionids_return_409_and_leave_both_rows_unchanged(
    client, session, org_id
):
    bound_at = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    master = make_contact(
        session,
        org_id,
        name="王芳",
        mobile="13800000001",
        wechat_unionid="union-master",
        wechat_openid="openid-master",
        wechat_bound_at=bound_at,
        member_level="staff",
    )
    duplicate = make_contact(
        session,
        org_id,
        name="王芳",
        mobile="13800000002",
        wechat_unionid="union-duplicate",
        wechat_openid="openid-duplicate",
        wechat_bound_at=bound_at,
    )
    before_master = snapshot(session, master.id)
    before_duplicate = snapshot(session, duplicate.id)

    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "CRM_MERGE_WECHAT_CONFLICT"
    assert {item["wechat_unionid"] for item in detail["conflicts"]} == {
        "union-master",
        "union-duplicate",
    }

    assert snapshot(session, master.id) == before_master
    assert snapshot(session, duplicate.id) == before_duplicate


def test_master_inherits_single_bound_wechat_identity(client, session, org_id):
    bound_at = datetime(2026, 2, 3, 4, 5, 6, tzinfo=timezone.utc)
    master = make_contact(session, org_id, name="王芳", mobile="13800000001")
    duplicate = make_contact(
        session,
        org_id,
        name="王芳",
        wechat_unionid="union-only",
        wechat_openid="openid-only",
        wechat_bound_at=bound_at,
    )

    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    body = response.json()["master"]
    assert body["wechat_unionid"] == "union-only"
    assert body["wechat_openid"] == "openid-only"
    assert datetime.fromisoformat(body["wechat_bound_at"]).astimezone(
        timezone.utc
    ) == bound_at

    session.expire_all()
    refreshed_duplicate = session.get(Contact, duplicate.id)
    assert refreshed_duplicate.wechat_unionid is None
    assert refreshed_duplicate.wechat_openid is None
