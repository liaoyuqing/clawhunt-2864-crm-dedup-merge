"""Initial CRM contact dedup schema.

Revision ID: 0001
Revises:
Create Date: 2026-12-13
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "crm_companies",
        sa.Column("id", UUID, server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("org_id", UUID, nullable=False),
        sa.Column("site_id", UUID, nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", UUID, nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_crm_companies"),
    )
    op.create_index("ix_crm_companies_org_id", "crm_companies", ["org_id"])
    op.create_index("ix_crm_companies_org_name", "crm_companies", ["org_id", "name"])

    op.create_table(
        "crm_contacts",
        sa.Column("id", UUID, server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("org_id", UUID, nullable=False),
        sa.Column("site_id", UUID, nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("mobile", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("wechat_unionid", sa.String(length=128), nullable=True),
        sa.Column("wechat_openid", sa.String(length=128), nullable=True),
        sa.Column("wechat_bound_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("company_id", UUID, nullable=True),
        sa.Column("member_level", sa.String(length=16), server_default=sa.text("'none'"), nullable=False),
        sa.Column("merged_into_id", UUID, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", UUID, nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "member_level IN ('primary', 'staff', 'none')",
            name="ck_crm_contacts_member_level_allowed",
        ),
        sa.ForeignKeyConstraint(["company_id"], ["crm_companies.id"], name="fk_crm_contacts_company_id_crm_companies"),
        sa.ForeignKeyConstraint(["merged_into_id"], ["crm_contacts.id"], name="fk_crm_contacts_merged_into_id_crm_contacts"),
        sa.PrimaryKeyConstraint("id", name="pk_crm_contacts"),
    )
    op.create_index("ix_crm_contacts_org_id", "crm_contacts", ["org_id"])
    op.create_index("ix_crm_contacts_company_id", "crm_contacts", ["company_id"])
    op.create_index("ix_crm_contacts_merged_into_id", "crm_contacts", ["merged_into_id"])
    op.create_index("ix_crm_contacts_org_name", "crm_contacts", ["org_id", "name"])
    op.create_index(
        "uq_crm_contacts_org_mobile",
        "crm_contacts",
        ["org_id", "mobile"],
        unique=True,
        postgresql_where=sa.text("mobile IS NOT NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_crm_contacts_org_email",
        "crm_contacts",
        ["org_id", "email"],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_crm_contacts_org_wechat_unionid",
        "crm_contacts",
        ["org_id", "wechat_unionid"],
        unique=True,
        postgresql_where=sa.text("wechat_unionid IS NOT NULL AND deleted_at IS NULL"),
    )

    op.create_table(
        "crm_interactions",
        sa.Column("id", UUID, server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("org_id", UUID, nullable=False),
        sa.Column("site_id", UUID, nullable=True),
        sa.Column("contact_id", UUID, nullable=False),
        sa.Column("channel", sa.String(length=32), server_default=sa.text("'manual'"), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", UUID, nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["contact_id"], ["crm_contacts.id"], name="fk_crm_interactions_contact_id_crm_contacts"),
        sa.PrimaryKeyConstraint("id", name="pk_crm_interactions"),
    )
    op.create_index("ix_crm_interactions_org_id", "crm_interactions", ["org_id"])
    op.create_index("ix_crm_interactions_contact_id", "crm_interactions", ["contact_id"])

    op.create_table(
        "crm_leads",
        sa.Column("id", UUID, server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("org_id", UUID, nullable=False),
        sa.Column("site_id", UUID, nullable=True),
        sa.Column("contact_id", UUID, nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=32), server_default=sa.text("'new'"), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", UUID, nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["contact_id"], ["crm_contacts.id"], name="fk_crm_leads_contact_id_crm_contacts"),
        sa.PrimaryKeyConstraint("id", name="pk_crm_leads"),
    )
    op.create_index("ix_crm_leads_org_id", "crm_leads", ["org_id"])
    op.create_index("ix_crm_leads_contact_id", "crm_leads", ["contact_id"])


def downgrade() -> None:
    op.drop_table("crm_leads")
    op.drop_table("crm_interactions")
    op.drop_table("crm_contacts")
    op.drop_table("crm_companies")
