"""Five weighted contact duplicate-detection rules.

Rules are evaluated on normalized values (see crm.dedup.normalize). The fifth
rule uses the PostgreSQL pg_trgm similarity operator on company names, therefore
the service requires PostgreSQL 16 with the pg_trgm extension.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.orm import Session

from ..models import Company, Contact
from .normalize import NormalizedContact, normalize_contact


@dataclass(frozen=True)
class DedupRule:
    code: str
    score: int
    description: str


RULES: tuple[DedupRule, ...] = (
    DedupRule("mobile", 100, "normalized mobile is equal"),
    DedupRule("wechat_unionid", 100, "normalized wechat unionid is equal"),
    DedupRule("email", 90, "normalized email is equal"),
    DedupRule("same_company_same_name", 80, "same company and same normalized name"),
    DedupRule("similar_company_name", 60, "same name and pg_trgm company similarity >= 0.6"),
)
RULE_BY_CODE: dict[str, DedupRule] = {rule.code: rule for rule in RULES}
COMPANY_NAME_SIMILARITY_THRESHOLD = 0.6
MAX_MATCHES = 20


@dataclass(frozen=True)
class DuplicateMatch:
    contact_id: uuid.UUID
    score: int
    matched_rules: tuple[str, ...]
    name: str
    mobile: str | None
    email: str | None
    company_id: uuid.UUID | None
    company_name: str | None


def _normalized_mobile_column():
    digits = func.regexp_replace(func.coalesce(Contact.mobile, ""), r"\D", "", "g")
    return case(
        (func.left(digits, 4) == "0086", func.substring(digits, 5)),
        (and_(func.left(digits, 2) == "86", func.length(digits) == 13), func.substring(digits, 3)),
        else_=digits,
    )


def _company_name_trigram_column():
    """UTF-8 hex rendering of a company name, ready for the pg_trgm operator.

    pg_trgm keeps only alphanumeric word characters. On PostgreSQL 16 with the
    built pg_trgm 1.6, CJK characters are treated as non-word and dropped, which
    makes an all-Chinese name produce no trigrams at all (similarity always 0).
    Rendering the name as a hex byte string keeps the comparison character-level
    and leaves identical names at similarity 1.0.
    """
    return func.encode(func.convert_to(func.lower(func.btrim(Company.name)), "UTF8"), "hex")


def _company_name_trigram(value: str) -> str:
    return value.encode("utf-8").hex()


def _candidate_filters(probe: NormalizedContact) -> list:
    filters = []
    if probe.mobile:
        filters.append(_normalized_mobile_column() == probe.mobile)
    if probe.wechat_unionid:
        filters.append(func.btrim(Contact.wechat_unionid) == probe.wechat_unionid)
    if probe.email:
        filters.append(func.lower(func.btrim(Contact.email)) == probe.email)
    if probe.name:
        normalized_name = func.lower(
            func.regexp_replace(func.btrim(Contact.name), r"\s+", " ", "g")
        )
        filters.append(normalized_name == probe.name)
    return filters


def _score(
    probe: NormalizedContact,
    candidate: NormalizedContact,
    company_similarity: float,
) -> tuple[int, tuple[str, ...]]:
    matched: list[str] = []
    if probe.mobile and candidate.mobile and probe.mobile == candidate.mobile:
        matched.append("mobile")
    if (
        probe.wechat_unionid
        and candidate.wechat_unionid
        and probe.wechat_unionid == candidate.wechat_unionid
    ):
        matched.append("wechat_unionid")
    if probe.email and candidate.email and probe.email == candidate.email:
        matched.append("email")
    if (
        probe.name
        and candidate.name
        and probe.name == candidate.name
        and probe.company_id
        and candidate.company_id
        and probe.company_id == candidate.company_id
    ):
        matched.append("same_company_same_name")
    if (
        probe.name
        and candidate.name
        and probe.name == candidate.name
        and probe.company_name
        and candidate.company_name
        and (company_similarity or 0.0) >= COMPANY_NAME_SIMILARITY_THRESHOLD
    ):
        matched.append("similar_company_name")
    if not matched:
        return 0, ()
    return max(RULE_BY_CODE[code].score for code in matched), tuple(matched)


def find_duplicates(
    session: Session,
    *,
    org_id: uuid.UUID,
    probe: NormalizedContact,
    exclude_contact_id: uuid.UUID | None = None,
    limit: int = MAX_MATCHES,
) -> list[DuplicateMatch]:
    """Return duplicate candidates ordered by score (highest first)."""
    filters = _candidate_filters(probe)
    if not filters:
        return []

    if probe.company_name:
        similarity = func.similarity(
            _company_name_trigram_column(),
            _company_name_trigram(probe.company_name),
        )
    else:
        similarity = literal(0.0)

    statement = (
        select(Contact, Company.name.label("company_name"), similarity.label("company_similarity"))
        .outerjoin(Company, Company.id == Contact.company_id)
        .where(
            Contact.org_id == org_id,
            Contact.deleted_at.is_(None),
            Contact.merged_into_id.is_(None),
            or_(*filters),
        )
        .limit(200)
    )
    if exclude_contact_id is not None:
        statement = statement.where(Contact.id != exclude_contact_id)

    matches: list[DuplicateMatch] = []
    for contact, company_name, company_similarity in session.execute(statement).all():
        candidate = normalize_contact(
            name=contact.name,
            mobile=contact.mobile,
            email=contact.email,
            wechat_unionid=contact.wechat_unionid,
            company_id=contact.company_id,
            company_name=company_name,
        )
        score, matched = _score(probe, candidate, company_similarity)
        if score <= 0:
            continue
        matches.append(
            DuplicateMatch(
                contact_id=contact.id,
                score=score,
                matched_rules=matched,
                name=contact.name,
                mobile=contact.mobile,
                email=contact.email,
                company_id=contact.company_id,
                company_name=company_name,
            )
        )

    matches.sort(key=lambda item: (-item.score, item.name, str(item.contact_id)))
    return matches[:limit]
