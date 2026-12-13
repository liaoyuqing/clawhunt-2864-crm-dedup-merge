"""Permission gate and organization isolation."""
from __future__ import annotations

from tests.factories import make_contact
from tests.helpers import auth_headers, merge_body


def test_merge_requires_crm_contact_merge(client, session, org_id):
    master = make_contact(session, org_id, name="王芳")
    duplicate = make_contact(session, org_id, name="王芳")
    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id, ("crm.contact.read",)),
    )
    assert response.status_code == 403, response.text
    assert response.json()["detail"]["code"] == "CRM_FORBIDDEN"


def test_duplicate_check_requires_read_permission(client, session, org_id):
    response = client.post(
        "/api/crm/contacts/duplicate-check",
        json={"name": "王芳"},
        headers=auth_headers(org_id, ("crm.contact.merge",)),
    )
    assert response.status_code == 403, response.text


def test_missing_org_header_returns_401(client):
    response = client.post("/api/crm/contacts/duplicate-check", json={"name": "王芳"})
    assert response.status_code == 401, response.text


def test_healthz_is_public(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
