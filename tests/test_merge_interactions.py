"""AC4: interactions of the merged contact end up under the master contact."""
from __future__ import annotations

from sqlalchemy import func, select

from crm.models import Interaction, Lead
from tests.factories import make_contact, make_interaction, make_lead
from tests.helpers import auth_headers, merge_body


def count_for(session, model, contact_id) -> int:
    value = session.scalar(
        select(func.count()).select_from(model).where(model.contact_id == contact_id)
    )
    return int(value or 0)


def test_all_duplicate_interactions_move_to_master(client, session, org_id):
    master = make_contact(session, org_id, name="王芳")
    duplicate = make_contact(session, org_id, name="王芳", mobile="13800000009")
    for index in range(3):
        make_interaction(session, org_id, duplicate.id, f"被合并互动{index}")
    make_interaction(session, org_id, master.id, "主记录原有互动")
    make_lead(session, org_id, duplicate.id, "被合并线索甲")
    make_lead(session, org_id, duplicate.id, "被合并线索乙")

    response = client.post(
        "/api/crm/contacts/merge",
        json=merge_body(master.id, [duplicate.id]),
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    assert response.json()["migrated"] == {"interactions": 3, "leads": 2}

    listed = client.get(
        f"/api/crm/contacts/{master.id}/interactions", headers=auth_headers(org_id)
    )
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["count"] == 4
    assert {item["contact_id"] for item in body["items"]} == {str(master.id)}
    assert {item["subject"] for item in body["items"]} >= {
        "被合并互动0",
        "被合并互动1",
        "被合并互动2",
    }

    session.expire_all()
    assert count_for(session, Interaction, duplicate.id) == 0
    assert count_for(session, Lead, duplicate.id) == 0
    assert count_for(session, Interaction, master.id) == 4
    assert count_for(session, Lead, master.id) == 2

    deleted_lookup = client.get(
        f"/api/crm/contacts/{duplicate.id}/interactions", headers=auth_headers(org_id)
    )
    assert deleted_lookup.status_code == 404
