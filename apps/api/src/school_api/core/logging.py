"""Structured JSON logs to stdout, carrying the correlation id."""

import json
import logging
import sys
from datetime import UTC, datetime

from school_api.core.context import get_correlation_id

_RESERVED = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": get_correlation_id(),
        }
        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True
    # The application writes its own access log (core/middleware.py) with the route template
    # instead of the path, because paths carry signed file tokens. uvicorn's own access log
    # writes the raw path, so it stays off even when uvicorn runs without --no-access-log:
    # uvicorn logs access lines only while that logger has a handler, its own or the root's.
    access = logging.getLogger("uvicorn.access")
    access.handlers = []
    access.propagate = False
