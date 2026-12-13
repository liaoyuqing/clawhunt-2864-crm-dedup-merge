from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

ROOT = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get("CRM_TEST_DATABASE_URL", "")
if not TEST_DATABASE_URL:
    raise RuntimeError(
        "CRM_TEST_DATABASE_URL is required, e.g. a PostgreSQL 16 database URL"
    )

# The application reads its database URL from the environment only.
os.environ["CRM_DATABASE_URL"] = TEST_DATABASE_URL

from crm import db as crm_db  # noqa: E402
from crm.services import change_log  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    admin_engine = create_engine(TEST_DATABASE_URL, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    admin_engine.dispose()

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    # alembic.ini uses configparser, so % in a percent-encoded URL must be doubled.
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL.replace("%", "%%"))
    command.upgrade(config, "head")

    yield
    crm_db.engine.dispose()


@pytest.fixture(autouse=True)
def clean_tables():
    change_log.set_change_recorder(None)
    with crm_db.engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE TABLE crm_interactions, crm_leads, crm_contacts, crm_companies CASCADE"
            )
        )
    yield
    change_log.set_change_recorder(None)


@pytest.fixture()
def session() -> Session:
    factory = sessionmaker(bind=crm_db.engine, expire_on_commit=False, class_=Session)
    with factory() as db_session:
        yield db_session


@pytest.fixture()
def client() -> TestClient:
    from crm.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def org_id() -> uuid.UUID:
    return uuid.uuid4()


def auth_headers(
    org_id: uuid.UUID,
    permissions: tuple[str, ...] = ("crm.contact.read", "crm.contact.merge"),
) -> dict[str, str]:
    return {
        "X-Org-Id": str(org_id),
        "X-User-Id": str(uuid.uuid4()),
        "X-Permissions": ",".join(permissions),
    }
