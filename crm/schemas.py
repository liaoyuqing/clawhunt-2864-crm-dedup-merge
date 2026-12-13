"""Request models for the contact duplicate and merge endpoints."""
from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

FieldChoice = Literal["auto", "master", "duplicate"]

MERGEABLE_FIELDS = (
    "name",
    "mobile",
    "email",
    "wechat_unionid",
    "wechat_openid",
    "wechat_bound_at",
    "company_id",
)


class DuplicateCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    mobile: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=320)
    company_id: uuid.UUID | None = None


class MergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    master_id: uuid.UUID
    duplicate_ids: list[uuid.UUID] = Field(min_length=1, max_length=5)
    field_choices: dict[str, FieldChoice] = Field(default_factory=dict)
    confirm: bool = False

    @field_validator("duplicate_ids")
    @classmethod
    def _unique_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate_ids must not contain duplicates")
        return value

    @field_validator("field_choices")
    @classmethod
    def _known_fields(cls, value: dict[str, str]) -> dict[str, str]:
        unknown = sorted(set(value) - set(MERGEABLE_FIELDS))
        if unknown:
            raise ValueError(f"unknown mergeable fields: {', '.join(unknown)}")
        return value
