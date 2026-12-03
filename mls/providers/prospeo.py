"""Prospeo (https://prospeo.io): who runs the business, by company website.

One `search-person` request per business (1 credit when it returns results; repeats within 30
days are free, and responses are cached in data/cache/prospeo/). Title words are "contains"
matches. Small local businesses are often missing from people databases: expect gaps, and treat
the owner columns as a head start, not a guarantee.
"""
from __future__ import annotations

import hashlib
import json
import time

import requests

from ..common import ROOT, env, need

CACHE = ROOT / "data" / "cache" / "prospeo"


def people_at(domain: str, titles: list[str]) -> list[dict]:
    """People at `domain` whose title contains any of `titles` -> [{name, title, linkedin_url}]."""
    body = {"page": 1, "filters": {"company": {"websites": {"include": [domain]}},
                                   "person_job_title": {"include": list(titles), "match_mode": "CONTAINS"}}}
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (hashlib.md5(json.dumps(body, sort_keys=True).encode()).hexdigest() + ".json")
    if f.exists() and time.time() - f.stat().st_mtime < 30 * 86400:
        data = json.loads(f.read_text())
    else:
        need("PROSPEO_API_KEY")
        data = {}
        for a in range(4):
            try:
                r = requests.post("https://api.prospeo.io/search-person", json=body, timeout=45,
                                  headers={"X-KEY": env("PROSPEO_API_KEY"), "Content-Type": "application/json"})
            except requests.RequestException:
                time.sleep(1.5 * (a + 1))
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2.0 * (a + 1))
                continue
            data = r.json() if r.text else {}
            break
        if data.get("error") and data.get("error_code") != "NO_RESULTS":
            raise RuntimeError(f"prospeo search-person: {data.get('error_code') or data}")
        f.write_text(json.dumps(data))
    out = []
    for row in data.get("results") or []:
        p = row.get("person") or {}
        out.append({"name": p.get("full_name"), "title": p.get("current_job_title"),
                    "linkedin_url": p.get("linkedin_url")})
    return out
