"""Member identity: primary > staff > none and cross-company primary conflicts."""
from __future__ import annotations

from crm.models import Contact
from tests.factories import make_company, make_contact
from tests.helpers import auth_headers, merge_body


def test_primary_of_another_company_returns_409(client, session, org_id):
    company_a = make_company(session, org_id, "星河科技有限公司")
    company_b = make_company(session, org_id, "云海文化传播")
    master = make_contact(
        session, org_id, name="王芳", company_id=company_a.id, member_level="staff"
    )
    duplicate = make_contact(
        session, org_id, name="王芳", company_id=company_b.id, member_level="primary"
    )

    preview = client.post(
        "/api/crm/contacts/merge/preview",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["blocking"] == ["CRM_MERGE_PRIMARY_CONFLICT"]

    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "CRM_MERGE_PRIMARY_CONFLICT"

    session.expire_all()
    assert session.get(Contact, master.id).deleted_at is None
    assert session.get(Contact, duplicate.id).merged_into_id is None


def test_primary_level_wins_when_company_matches(client, session, org_id):
    company = make_company(session, org_id, "星河科技有限公司")
    master = make_contact(
        session, org_id, name="王芳", company_id=company.id, member_level="staff"
    )
    duplicate = make_contact(
        session, org_id, name="王芳", company_id=company.id, member_level="primary"
    )

    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    assert response.json()["member_level"] == "primary"
    session.expire_all()
    assert session.get(Contact, master.id).member_level == "primary"


def test_none_master_gets_staff_level(client, session, org_id):
    master = make_contact(session, org_id, name="王芳", member_level="none")
    duplicate = make_contact(session, org_id, name="王芳", member_level="staff")

    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    assert response.json()["member_level"] == "staff"
