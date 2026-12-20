"""Structured (JSON) logging for Fog Watch.

Each event is written as one JSON object per line, so CloudWatch Logs Insights
can filter by event name and field, for example:

    fields @timestamp, event, routeId | filter event = "alert_failed"
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from typing import Any, TextIO


def log_event(event: str, *, level: str = "INFO", stream: TextIO | None = None, **fields: Any) -> dict[str, Any]:
    """Write one structured log line and return the record (useful for tests)."""
    record: dict[str, Any] = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "event": event,
        **fields,
    }
    print(json.dumps(record, default=str), file=stream or sys.stdout, flush=True)
    return record
