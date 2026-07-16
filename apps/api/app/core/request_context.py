from __future__ import annotations

import re
from contextvars import ContextVar
from uuid import uuid4

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9_.:-]+$")


def current_request_id() -> str | None:
    return _request_id.get()


def set_request_id(request_id: str) -> object:
    return _request_id.set(request_id)


def reset_request_id(token: object) -> None:
    _request_id.reset(token)  # type: ignore[arg-type]


def prepare_request_id(value: str | None, *, max_length: int) -> str:
    if value is None:
        return str(uuid4())
    stripped = value.strip()
    if not stripped or len(stripped) > max_length or not SAFE_REQUEST_ID.fullmatch(stripped):
        return str(uuid4())
    return stripped
