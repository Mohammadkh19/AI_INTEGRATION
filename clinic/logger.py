import json
import time
from pathlib import Path


def mask_phone(p):
    return p[:4] + "***" + p[-2:] if len(p) > 6 else "***"


class EventLog:
    """Structured log: every step of every conversation is recorded here (challenge 3: logging)."""

    def __init__(self, path=None):
        self.events = []
        self.path = Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event, **fields):
        rec = {"t": round(time.time(), 3), "event": event, **fields}
        self.events.append(rec)
        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def of(self, event):
        return [e for e in self.events if e["event"] == event]
