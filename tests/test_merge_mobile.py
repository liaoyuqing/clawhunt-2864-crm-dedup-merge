"""AC2: a duplicate mobile moves to an empty master without a unique-index error."""
from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from crm.models import Contact
from tests.factories import make_company, make_contact
from tests.helpers import auth_headers, merge_body


def test_merge_moves_mobile_to_empty_master(client, session, org_id):
    company = make_company(session, org_id, "星河科技有限公司")
    master = make_contact(
        session, org_id, name="王芳", mobile=None, company_id=company.id, member_level="staff"
    )
    duplicate = make_contact(
        session,
        org_id,
        name="王芳",
        mobile="13800000009",
        email="dup@example.com",
        company_id=company.id,
    )

    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["master"]["mobile"] == "13800000009"
    assert body["master_id"] == str(master.id)
    assert body["merged_ids"] == [str(duplicate.id)]

    session.expire_all()
    refreshed_master = session.get(Contact, master.id)
    refreshed_duplicate = session.get(Contact, duplicate.id)
    assert refreshed_master.mobile == "13800000009"
    assert refreshed_duplicate.mobile is None
    assert refreshed_duplicate.email is None
    assert refreshed_duplicate.merged_into_id == master.id
    assert refreshed_duplicate.deleted_at is not None


def test_partial_unique_index_is_still_enforced_after_merge(session, org_id, client):
    master = make_contact(session, org_id, name="王芳")
    duplicate = make_contact(session, org_id, name="王芳", mobile="13800000009")
    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text

    session.add(Contact(org_id=org_id, name="冲突记录", mobile="13800000009"))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
