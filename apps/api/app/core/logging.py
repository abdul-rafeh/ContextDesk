from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings
from app.core.request_context import current_request_id

SENSITIVE_KEYS = {
    "authorization",
    "token",
    "api_key",
    "openai_api_key",
    "database_url",
    "signed_url",
    "prompt",
    "content",
    "vector",
}


class JsonLogFormatter(logging.Formatter):
    def __init__(self, *, service: str, environment: str, version: str) -> None:
        super().__init__()
        self.service = service
        self.environment = environment
        self.version = version

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname.lower(),
            "service": self.service,
            "environment": self.environment,
            "version": self.version,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None) or current_request_id()
        if request_id:
            payload["request_id"] = request_id
        for key, value in record.__dict__.items():
            if (
                key.startswith("_")
                or key in payload
                or key in logging.LogRecord("", 0, "", 0, "", (), None).__dict__
            ):
                continue
            if key.lower() in SENSITIVE_KEYS:
                payload[key] = "[redacted]"
            elif isinstance(value, str | int | float | bool) or value is None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_logging(settings: Settings, *, service: str = "api") -> None:
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler()
    if settings.app_env.lower() == "development":
        handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
    else:
        handler.setFormatter(
            JsonLogFormatter(
                service=f"contextdesk-{service}",
                environment=settings.app_env,
                version=settings.app_version,
            )
        )
    root.addHandler(handler)
    root.setLevel(logging.INFO)
