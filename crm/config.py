"""Runtime configuration. Secrets and endpoints are read from environment variables only."""
from __future__ import annotations

import os

DATABASE_URL_ENV = "CRM_DATABASE_URL"


class ConfigurationError(RuntimeError):
    """Raised when a required environment variable is missing."""


def database_url() -> str:
    value = os.environ.get(DATABASE_URL_ENV, "").strip()
    if not value:
        raise ConfigurationError(
            f"{DATABASE_URL_ENV} is not set; provide a PostgreSQL 16 connection URL"
        )
    return value
