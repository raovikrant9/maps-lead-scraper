"""SQLite store: one file per search config at data/<name>.db. Schema is created on first use.

Four tables:
- `places`      every Maps result exactly as found (one row per listing, keyed by Google place id)
- `businesses`  one row per company after dedupe: chains collapsed to one HQ row, permanent ids
- `searches`    which query x territory pairs have been searched (so re-runs skip them)
- `stage_runs`  counts and spend per stage run
"""
from __future__ import annotations

import json
import sqlite3

from .common import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS places (
    place_key     TEXT PRIMARY KEY,      -- Google cid / place id (falls back to name + address)
    query         TEXT, territory TEXT, page INTEGER,
    name          TEXT, category TEXT, address TEXT, city TEXT, state TEXT, postal_code TEXT,
    phone         TEXT, phone_norm TEXT, website TEXT, domain TEXT, website_type TEXT,
    rating        REAL, reviews INTEGER, latitude REAL, longitude REAL,
    business_id   TEXT,                  -- set by stage 20
    payload       TEXT, found_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS businesses (
    id            TEXT PRIMARY KEY,      -- permanent: B000001
    bkey          TEXT UNIQUE NOT NULL,  -- what makes it one company: d:<domain> | p:<phone> | n:<name|city>
    name          TEXT, category TEXT,
    website       TEXT, domain TEXT, website_type TEXT, phone TEXT,
    hq_address    TEXT, hq_city TEXT, hq_state TEXT, hq_postal_code TEXT,
    locations     INTEGER, location_cities TEXT,
    rating        REAL, reviews INTEGER, territories TEXT, queries TEXT,
    status        TEXT,                  -- kept | filtered:<reason> (stage 30)
    mx            TEXT, esp TEXT, site_emails TEXT, enriched_at TEXT,
    owner_name    TEXT, owner_title TEXT, owner_linkedin TEXT, owner_checked_at TEXT,
    created_at    TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS searches (
    query TEXT NOT NULL, territory TEXT NOT NULL, pages INTEGER, results INTEGER, searched_at TEXT,
    PRIMARY KEY (query, territory)
);
CREATE TABLE IF NOT EXISTS stage_runs (
    id TEXT PRIMARY KEY, stage TEXT NOT NULL, started_at TEXT, finished_at TEXT, counts TEXT, cost TEXT
);
"""


def j(value) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False, sort_keys=True)


def unj(value, default=None):
    if value in (None, ""):
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


class DB:
    def __init__(self, name: str):
        path = ROOT / "data" / f"{name}.db"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.where = str(path.relative_to(ROOT))
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def q(self, sql: str, params=()) -> list[dict]:
        return [dict(r) for r in self.conn.execute(sql, tuple(params)).fetchall()]

    def one(self, sql: str, params=()):
        rows = self.q(sql, params)
        return rows[0] if rows else None

    def x(self, sql: str, params=()) -> None:
        self.conn.execute(sql, tuple(params))

    def many(self, sql: str, rows) -> None:
        self.conn.executemany(sql, [tuple(r) for r in rows])

    def commit(self) -> None:
        self.conn.commit()

    def next_id(self, prefix: str = "B") -> int:
        row = self.one("SELECT MAX(id) AS m FROM businesses WHERE id LIKE ?", (f"{prefix}%",))
        return int(row["m"][len(prefix):]) + 1 if row and row["m"] else 1
