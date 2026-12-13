from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from crm.models import Company, Contact, Interaction, Lead


def make_company(session: Session, org_id: uuid.UUID, name: str) -> Company:
    company = Company(org_id=org_id, name=name)
    session.add(company)
    session.commit()
    return company


def make_contact(
    session: Session,
    org_id: uuid.UUID,
    *,
    name: str,
    mobile: str | None = None,
    email: str | None = None,
    wechat_unionid: str | None = None,
    wechat_openid: str | None = None,
    wechat_bound_at: datetime | None = None,
    company_id: uuid.UUID | None = None,
    member_level: str = "none",
) -> Contact:
    contact = Contact(
        org_id=org_id,
        name=name,
        mobile=mobile,
        email=email,
        wechat_unionid=wechat_unionid,
        wechat_openid=wechat_openid,
        wechat_bound_at=wechat_bound_at,
        company_id=company_id,
        member_level=member_level,
    )
    session.add(contact)
    session.commit()
    return contact


def make_interaction(
    session: Session,
    org_id: uuid.UUID,
    contact_id: uuid.UUID,
    subject: str,
    *,
    channel: str = "manual",
    occurred_at: datetime | None = None,
) -> Interaction:
    row = Interaction(
        org_id=org_id,
        contact_id=contact_id,
        subject=subject,
        channel=channel,
        occurred_at=occurred_at or datetime.now(timezone.utc),
    )
    session.add(row)
    session.commit()
    return row


def make_lead(
    session: Session,
    org_id: uuid.UUID,
    contact_id: uuid.UUID,
    title: str,
    *,
    status: str = "new",
    source: str | None = None,
) -> Lead:
    row = Lead(
        org_id=org_id,
        contact_id=contact_id,
        title=title,
        status=status,
        source=source,
    )
    session.add(row)
    session.commit()
    return row
