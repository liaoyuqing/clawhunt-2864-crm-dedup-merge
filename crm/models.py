"""ORM models for CRM contacts, companies, interactions and leads."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class OrgScopedMixin:
    """Columns required on every business table by the platform convention."""

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Company(OrgScopedMixin, Base):
    __tablename__ = "crm_companies"

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    __table_args__ = (Index("ix_crm_companies_org_name", "org_id", "name"),)


class Contact(OrgScopedMixin, Base):
    __tablename__ = "crm_contacts"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    mobile: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    wechat_unionid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    wechat_openid: Mapped[str | None] = mapped_column(String(128), nullable=True)
    wechat_bound_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("crm_companies.id"), nullable=True, index=True
    )
    member_level: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'none'")
    )
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("crm_contacts.id"), nullable=True, index=True
    )

    company: Mapped[Company | None] = relationship()

    __table_args__ = (
        CheckConstraint(
            "member_level IN ('primary', 'staff', 'none')",
            name="member_level_allowed",
        ),
        Index("ix_crm_contacts_org_name", "org_id", "name"),
        Index(
            "uq_crm_contacts_org_mobile",
            "org_id",
            "mobile",
            unique=True,
            postgresql_where=text("mobile IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_crm_contacts_org_email",
            "org_id",
            "email",
            unique=True,
            postgresql_where=text("email IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_crm_contacts_org_wechat_unionid",
            "org_id",
            "wechat_unionid",
            unique=True,
            postgresql_where=text("wechat_unionid IS NOT NULL AND deleted_at IS NULL"),
        ),
    )


class Interaction(OrgScopedMixin, Base):
    __tablename__ = "crm_interactions"

    contact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("crm_contacts.id"), nullable=False, index=True
    )
    channel: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'manual'"))
    subject: Mapped[str | None] = mapped_column(String(200), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Lead(OrgScopedMixin, Base):
    __tablename__ = "crm_leads"

    contact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("crm_contacts.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("'new'"))
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
