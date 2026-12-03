"""Record every stage run (counts + provider spend) in `stage_runs`."""
from __future__ import annotations

import uuid

from .common import now
from .db import j


class StageRun:
    def __init__(self, db, stage: str):
        self.db, self.stage, self.counts, self.cost = db, stage, {}, {}

    def __enter__(self):
        self.started = now()
        return self

    def spend(self, provider: str, units: float = 1) -> None:
        self.cost[provider] = self.cost.get(provider, 0) + units

    def count(self, key: str, n: int = 1) -> None:
        self.counts[key] = self.counts.get(key, 0) + n

    def __exit__(self, *exc):
        self.db.x("INSERT INTO stage_runs (id, stage, started_at, finished_at, counts, cost) VALUES (?, ?, ?, ?, ?, ?)",
                  (uuid.uuid4().hex, self.stage, self.started, now(), j(self.counts), j(self.cost)))
        self.db.commit()
        return False
