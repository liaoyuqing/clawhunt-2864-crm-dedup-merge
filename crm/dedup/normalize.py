"""Contact normalization used before every duplicate comparison."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

_WHITESPACE = re.compile(r"\s+")
_NON_DIGIT = re.compile(r"\D+")


def normalize_name(value: str | None) -> str:
    """Trim, collapse whitespace and case-fold a person name."""
    return _WHITESPACE.sub(" ", value or "").strip().lower()


def normalize_mobile(value: str | None) -> str:
    """Keep digits only and drop the China country prefix (0086 / 86)."""
    digits = _NON_DIGIT.sub("", value or "")
    if digits.startswith("0086"):
        digits = digits[4:]
    elif digits.startswith("86") and len(digits) == 13:
        digits = digits[2:]
    return digits


def normalize_email(value: str | None) -> str:
    return (value or "").strip().lower()


def normalize_unionid(value: str | None) -> str:
    return (value or "").strip()


def normalize_company_name(value: str | None) -> str:
    return _WHITESPACE.sub(" ", value or "").strip().lower()


@dataclass(frozen=True)
class NormalizedContact:
    """Normalized comparison key for one contact (or a duplicate-check probe)."""

    name: str
    mobile: str
    email: str
    wechat_unionid: str
    company_id: uuid.UUID | None
    company_name: str


def normalize_contact(
    *,
    name: str | None = None,
    mobile: str | None = None,
    email: str | None = None,
    wechat_unionid: str | None = None,
    company_id: uuid.UUID | None = None,
    company_name: str | None = None,
) -> NormalizedContact:
    return NormalizedContact(
        name=normalize_name(name),
        mobile=normalize_mobile(mobile),
        email=normalize_email(email),
        wechat_unionid=normalize_unionid(wechat_unionid),
        company_id=company_id,
        company_name=normalize_company_name(company_name),
    )
