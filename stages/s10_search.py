"""10 · Search: every query x territory on Google Maps, page by page, into `places`.

For each pair it fetches page 1, 2, ... up to `search.max_pages`, and stops early as soon as a
page comes back short (Google has nothing more for that pair). Every listing is stored once,
keyed by its Google place id, with the query, territory and page that first found it.

Cost: 1 Serper credit per page. Stops and shows the estimate unless `--spend`. `--limit N`
searches only the first N pairs (a cheap test). Pairs already searched are skipped unless
`--force`; responses are cached for 30 days, so even a forced re-run is free.
"""
from __future__ import annotations

import hashlib
import re

from mls.common import norm_phone, now, root_domain, say, website_type
from mls.config import territories
from mls.db import j
from mls.providers import PAGE_SIZE, places
from mls.runlog import StageRun

UPSERT = """INSERT INTO places (place_key, query, territory, page, name, category, address, city, state, postal_code,
    phone, phone_norm, website, domain, website_type, rating, reviews, latitude, longitude, payload, found_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT (place_key) DO UPDATE SET name = excluded.name, category = excluded.category,
    address = excluded.address, phone = excluded.phone, phone_norm = excluded.phone_norm,
    website = excluded.website, domain = excluded.domain, website_type = excluded.website_type,
    rating = excluded.rating, reviews = excluded.reviews, payload = excluded.payload"""

COUNTRIES = {"united states", "usa", "us", "canada", "united kingdom", "uk", "australia"}


def split_address(address: str | None) -> tuple[str | None, str | None, str | None]:
    """'12 Main St, Phoenix, AZ 85004, United States' -> ('Phoenix', 'AZ', '85004'). Best effort."""
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    if parts and parts[-1].lower() in COUNTRIES:
        parts = parts[:-1]
    if len(parts) < 2:
        return None, None, None
    m = re.match(r"^([A-Za-z .]+?)\s*([A-Z0-9]{3,4}\s?[A-Z0-9]{0,3}|\d{5}(?:-\d{4})?)?$", parts[-1])
    state, postal = (m.group(1).strip(), m.group(2)) if m else (parts[-1], None)
    return parts[-2], state or None, postal


def to_row(pl: dict, query: str, territory: str, page: int, country: str) -> tuple:
    key = str(pl.get("cid") or pl.get("placeId") or
              hashlib.sha1(f"{pl.get('title')}|{pl.get('address')}".encode()).hexdigest()[:16])
    website = pl.get("website")
    wtype = website_type(website)
    city, state, postal = split_address(pl.get("address"))
    return (key, query, territory, page, pl.get("title"), pl.get("type") or pl.get("category"), pl.get("address"),
            city, state, postal, pl.get("phoneNumber"), norm_phone(pl.get("phoneNumber"), country), website,
            root_domain(website) if wtype == "website" else None, wtype, pl.get("rating"), pl.get("ratingCount"),
            pl.get("latitude"), pl.get("longitude"), j(pl), now())


def run(ctx, opts) -> None:
    db, cfg = ctx["db"], ctx["cfg"]
    s = cfg["search"]
    gl, max_pages = s.get("country", "us"), int(s.get("max_pages", 3))
    pairs = [(q, t) for t in territories(cfg) for q in s["queries"]]
    if not opts.get("force"):
        done = {(r["query"], r["territory"]) for r in db.q("SELECT query, territory FROM searches")}
        pairs = [p for p in pairs if p not in done]
    if opts.get("limit"):
        pairs = pairs[: opts["limit"]]
    if not pairs:
        say("10 search: nothing to do (every query x territory already searched). --force searches again.")
        return
    say(f"10 search: {len(pairs)} query x territory pairs, up to {max_pages} pages each "
        f"-> {len(pairs)} to {len(pairs) * max_pages} Serper credits")
    if not opts.get("spend"):
        say("STOPPED before spending. Continue with: python run.py stage s10_search --spend  (add --limit 2 to test)")
        return
    with StageRun(db, "s10_search") as r:
        for i, (q, t) in enumerate(pairs, 1):
            n = 0
            for page in range(1, max_pages + 1):
                rows = places(q, t, page, gl)
                r.spend("serper", 1)
                db.many(UPSERT, [to_row(pl, q, t, page, gl) for pl in rows])
                n += len(rows)
                if len(rows) < PAGE_SIZE:
                    break
            db.x("INSERT INTO searches (query, territory, pages, results, searched_at) VALUES (?, ?, ?, ?, ?) "
                 "ON CONFLICT (query, territory) DO UPDATE SET pages = excluded.pages, results = excluded.results, "
                 "searched_at = excluded.searched_at", (q, t, page, n, now()))
            db.commit()
            r.count("listings_seen", n)
            flag = "   <-- nothing found: check the territory spelling" if n == 0 else ""
            say(f"   [{i}/{len(pairs)}] {q!r} in {t}: {n} listings, {page} page(s){flag}")
    total = db.one("SELECT COUNT(*) AS n FROM places")["n"]
    say(f"10 done: {total} unique listings in `places`. Next: stage 20 (dedupe + chains).")
