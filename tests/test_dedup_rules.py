"""AC1: all five duplicate rules have hit and miss cases."""
from __future__ import annotations

import pytest

from crm.dedup.contact import find_duplicates
from crm.dedup.normalize import normalize_contact, normalize_email, normalize_mobile
from tests.factories import make_company, make_contact
from tests.helpers import auth_headers


@pytest.fixture()
def seeded(session, org_id):
    company_a = make_company(session, org_id, "星河科技有限公司")
    company_a_twin = make_company(session, org_id, "星河科技有限公司")
    company_b = make_company(session, org_id, "云海文化传播")
    contact = make_contact(
        session,
        org_id,
        name="张伟",
        mobile="13900000001",
        email="zhang@example.com",
        wechat_unionid="union-001",
        company_id=company_a.id,
        member_level="staff",
    )
    return {
        "company_a": company_a,
        "company_a_twin": company_a_twin,
        "company_b": company_b,
        "contact": contact,
    }


def rules(matches) -> tuple[str, ...]:
    assert len(matches) == 1, matches
    return matches[0].matched_rules


def test_mobile_rule_hits_after_normalization(session, org_id, seeded):
    probe = normalize_contact(mobile="+86 139-0000-0001")
    matches = find_duplicates(session, org_id=org_id, probe=probe)
    assert rules(matches) == ("mobile",)
    assert matches[0].score == 100


def test_mobile_rule_misses_different_number(session, org_id, seeded):
    probe = normalize_contact(mobile="13900000002")
    assert find_duplicates(session, org_id=org_id, probe=probe) == []


def test_unionid_rule_hits(session, org_id, seeded):
    probe = normalize_contact(wechat_unionid=" union-001 ")
    matches = find_duplicates(session, org_id=org_id, probe=probe)
    assert rules(matches) == ("wechat_unionid",)
    assert matches[0].score == 100


def test_unionid_rule_misses(session, org_id, seeded):
    probe = normalize_contact(wechat_unionid="union-999")
    assert find_duplicates(session, org_id=org_id, probe=probe) == []


def test_email_rule_hits_after_normalization(session, org_id, seeded):
    probe = normalize_contact(email="  ZHANG@Example.COM ")
    matches = find_duplicates(session, org_id=org_id, probe=probe)
    assert rules(matches) == ("email",)
    assert matches[0].score == 90


def test_email_rule_misses(session, org_id, seeded):
    probe = normalize_contact(email="other@example.com")
    assert find_duplicates(session, org_id=org_id, probe=probe) == []


def test_same_company_same_name_rule_hits(session, org_id, seeded):
    probe = normalize_contact(name="张伟", company_id=seeded["company_a"].id)
    matches = find_duplicates(session, org_id=org_id, probe=probe)
    assert "same_company_same_name" in rules(matches)
    assert matches[0].score == 80


def test_same_company_same_name_rule_misses_different_name(session, org_id, seeded):
    probe = normalize_contact(name="李娜", company_id=seeded["company_a"].id)
    assert find_duplicates(session, org_id=org_id, probe=probe) == []


def test_similar_company_name_rule_hits(session, org_id, seeded):
    probe = normalize_contact(
        name="张伟",
        company_id=seeded["company_a_twin"].id,
        company_name="星河科技有限公司",
    )
    matches = find_duplicates(session, org_id=org_id, probe=probe)
    assert matches[0].matched_rules == ("similar_company_name",)
    assert matches[0].score == 60


def test_similar_company_name_rule_hits_a_similar_name(session, org_id, seeded):
    probe = normalize_contact(
        name="张伟",
        company_id=seeded["company_a_twin"].id,
        company_name="星河科技服务有限公司",
    )
    matches = find_duplicates(session, org_id=org_id, probe=probe)
    assert matches[0].matched_rules == ("similar_company_name",)
    assert matches[0].score == 60


def test_similar_company_name_rule_misses(session, org_id, seeded):
    probe = normalize_contact(
        name="张伟",
        company_id=seeded["company_b"].id,
        company_name="云海文化传播",
    )
    assert find_duplicates(session, org_id=org_id, probe=probe) == []


def test_normalization_helpers():
    assert normalize_mobile("+86 139-0000-0001") == "13900000001"
    assert normalize_mobile("0086 139 0000 0001") == "13900000001"
    assert normalize_email("  User@Example.COM ") == "user@example.com"


def test_duplicate_check_endpoint_returns_scored_matches(client, session, org_id, seeded):
    response = client.post(
        "/api/crm/contacts/duplicate-check",
        json={
            "name": "张伟",
            "mobile": "+86 139-0000-0001",
            "email": "ZHANG@example.com",
            "company_id": str(seeded["company_a"].id),
        },
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 1
    match = body["matches"][0]
    assert match["contact_id"] == str(seeded["contact"].id)
    assert match["score"] == 100
    assert set(match["matched_rules"]) >= {"mobile", "email"}


def test_contact_duplicates_endpoint_uses_stored_unionid(client, session, org_id, seeded):
    response = client.get(
        f"/api/crm/contacts/{seeded['contact'].id}/duplicates",
        headers=auth_headers(org_id),
    )
    assert response.status_code == 200, response.text
    assert response.json()["count"] == 0
