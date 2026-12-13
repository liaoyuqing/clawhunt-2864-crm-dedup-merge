"""Merge validation, preview and field selection behaviour."""
from __future__ import annotations

import uuid

from crm.models import Contact
from tests.factories import make_company, make_contact, make_interaction
from tests.helpers import auth_headers, merge_body


def test_confirm_false_is_rejected(client, session, org_id):
    master = make_contact(session, org_id, name="王芳")
    duplicate = make_contact(session, org_id, name="王芳")
    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id], confirm=False),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"]["code"] == "CRM_MERGE_INVALID"


def test_more_than_five_duplicates_is_rejected(client, session, org_id):
    master = make_contact(session, org_id, name="王芳")
    duplicates = [make_contact(session, org_id, name="王芳") for _ in range(6)]
    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [item.id for item in duplicates]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 422, response.text


def test_master_listed_as_duplicate_is_rejected(client, session, org_id):
    master = make_contact(session, org_id, name="王芳")
    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [master.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 400, response.text
    assert response.json()["detail"]["code"] == "CRM_MERGE_INVALID"


def test_duplicate_from_another_organization_returns_404(client, session, org_id):
    master = make_contact(session, org_id, name="王芳")
    duplicate = make_contact(session, uuid.uuid4(), name="王芳")
    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 404, response.text
    assert response.json()["detail"]["code"] == "CRM_CONTACT_NOT_FOUND"


def test_preview_reports_conflicts_and_counts_without_writing(
    client, session, org_id
):
    make_company(session, org_id, "星河科技有限公司")
    master = make_contact(session, org_id, name="王芳", mobile="13800000001")
    duplicate = make_contact(session, org_id, name="王芳芳", mobile="13800000002")
    make_interaction(session, org_id, duplicate.id, "互动甲")
    make_interaction(session, org_id, duplicate.id, "互动乙")
    master_updated_at = session.get(Contact, master.id).updated_at

    response = client.post(
        "/api/crm/contacts/merge/preview",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["writes"] is False
    assert body["migration"] == {"interactions": 2, "leads": 0}
    conflict = next(item for item in body["field_conflicts"] if item["field"] == "name")
    assert conflict["master_value"] == "王芳"
    assert conflict["duplicates"][0]["value"] == "王芳芳"

    session.expire_all()
    refreshed_master = session.get(Contact, master.id)
    assert refreshed_master.name == "王芳"
    assert refreshed_master.updated_at == master_updated_at
    assert refreshed_master.mobile == "13800000001"
    assert session.get(Contact, duplicate.id).merged_into_id is None


def test_field_choice_can_take_duplicate_name(client, session, org_id):
    master = make_contact(session, org_id, name="王芳")
    duplicate = make_contact(session, org_id, name="王芳芳")
    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(
            master.id, [duplicate.id], field_choices={"name": "duplicate"}
        ),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    assert response.json()["master"]["name"] == "王芳芳"
    session.expire_all()
    assert session.get(Contact, master.id).name == "王芳芳"
