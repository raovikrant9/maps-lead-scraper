"""Serper (https://serper.dev): Google Maps results through the `places` endpoint.

Pricing at time of writing: 1 credit per request, packs work out to roughly $0.30-$1 per 1,000.
A page holds up to ~20 places. Responses are cached in data/cache/serper/ (default 30 days),
so re-running a search never pays twice.

Geography is pinned by the `location` string ("Austin, Texas, United States", "78701, United
States"). Google decides how far around that point it looks, so for dense metros split the area
into suburbs or ZIP codes instead of asking for more pages.
"""
from __future__ import annotations

import hashlib
import json
import time

import requests

from ..common import ROOT, env, need

CACHE = ROOT / "data" / "cache" / "serper"
CACHE_DAYS = 30
PAGE_SIZE = 20


def places(query: str, location: str, page: int = 1, gl: str = "us") -> list[dict]:
    """One page of Maps results -> raw Serper place dicts (title, address, phoneNumber, website, cid...)."""
    body = {"q": query, "location": location, "gl": gl, "page": page}
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (hashlib.md5(json.dumps(body, sort_keys=True).encode()).hexdigest() + ".json")
    if f.exists() and time.time() - f.stat().st_mtime < CACHE_DAYS * 86400:
        return json.loads(f.read_text())
    need("SERPER_API_KEY")
    for a in range(4):
        try:
            r = requests.post("https://google.serper.dev/places", json=body, timeout=45,
                              headers={"X-API-KEY": env("SERPER_API_KEY"), "Content-Type": "application/json"})
        except requests.RequestException:
            time.sleep(1.5 * (a + 1))
            continue
        if r.status_code == 200:
            out = r.json().get("places") or []
            f.write_text(json.dumps(out))
            return out
        if r.status_code in (401, 403):
            raise SystemExit("Serper rejected the key (check SERPER_API_KEY and your credit balance).")
        time.sleep(2.0 * (a + 1))
    raise RuntimeError(f"Serper places failed for {query!r} in {location!r}")
