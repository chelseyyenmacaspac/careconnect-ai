"""Append-only audit trail (lecture: every tool call, plan change, and approval
should be attributable). Only redacted text is ever written here."""
from __future__ import annotations

import json
import time
from typing import Any, Dict

from . import config


def record(event: str, **fields: Any) -> Dict[str, Any]:
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **fields}
    config.AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(config.AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, default=str) + "\n")
    return entry
