"""Structured JSON log writer. Never logs task titles or authentication data."""
import json
import os

from .quota import _now_ist

# Fields that must never appear in log output
_REDACTED = {"title", "token", "api_key", "secret", "password", "credential"}


class StructuredLogger:
    def __init__(self, log_dir: str):
        self._log_dir = log_dir

    def log(self, event: str, **fields) -> None:
        os.makedirs(self._log_dir, exist_ok=True)
        now = _now_ist()
        date_str = now.strftime("%Y-%m-%d")
        log_file = os.path.join(self._log_dir, f"controller-{date_str}.jsonl")
        entry = {
            "timestamp": now.isoformat(),
            "event": event,
            **{k: v for k, v in fields.items() if k not in _REDACTED},
        }
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, default=str) + "\n")
