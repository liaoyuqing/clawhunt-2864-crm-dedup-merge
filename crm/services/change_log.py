"""Change recording hook.

`record_change` is called after a merge is applied. Until the shared audit
service is wired in, a null recorder keeps the integration point explicit and
side-effect free.
"""
from __future__ import annotations

import uuid
from typing import Any, Protocol

from sqlalchemy.orm import Session


class ChangeRecorder(Protocol):
    def record(
        self,
        session: Session,
        *,
        org_id: uuid.UUID,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> None: ...


class NullChangeRecorder:
    """Default stub: accepts the event and does nothing."""

    def record(
        self,
        session: Session,
        *,
        org_id: uuid.UUID,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID,
        payload: dict[str, Any],
    ) -> None:
        return None


_recorder: ChangeRecorder = NullChangeRecorder()


def set_change_recorder(recorder: ChangeRecorder | None) -> None:
    global _recorder
    _recorder = recorder or NullChangeRecorder()


def record_change(
    session: Session,
    *,
    org_id: uuid.UUID,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    payload: dict[str, Any] | None = None,
) -> None:
    _recorder.record(
        session,
        org_id=org_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        payload=payload or {},
    )
