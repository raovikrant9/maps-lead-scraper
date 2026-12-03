"""20 · Dedupe: listings -> one row per company, with multi-location chains collapsed to one HQ.

Maps returns one listing per *location*, and the same location under several queries. Two
listings are the same company when they share:

- a **website root domain** (only real websites: Facebook / Yelp / directory links never merge), or
- a **phone number** (normalised to digits).

Links are transitive (A shares a domain with B, B shares a phone with C -> one company). Listings
with neither stay separate, keyed by name + city. Each company gets a permanent id (B000001...)
that survives re-runs, plus:

- `locations` / `location_cities`: how many listings were merged and where they are,
- `hq_*`: the address of the location with the most reviews (usually the flagship; a heuristic,
  so check it for companies you care about),
- `rating` (review-weighted), `reviews` (summed), and the territories and queries that found it.

Free. Re-runs rebuild the grouping from all listings and keep existing ids. A company whose key
disappears because new listings merged it into another is marked `status = merged`.
"""
from __future__ import annotations

from mls.common import now, say
from mls.db import j
from mls.runlog import StageRun


class _UF:
    def __init__(self):
        self.p: dict = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def group(rows: list[dict]) -> list[list[dict]]:
    """Group listings into companies by shared domain or phone (transitively)."""
    uf = _UF()
    for r in rows:
        k = "L:" + r["place_key"]
        uf.find(k)
        if r.get("domain"):
            uf.union(k, "d:" + r["domain"])
        if r.get("phone_norm"):
            uf.union(k, "p:" + r["phone_norm"])
    groups: dict = {}
    for r in rows:
        groups.setdefault(uf.find("L:" + r["place_key"]), []).append(r)
    return list(groups.values())


def bkey(members: list[dict]) -> str:
    doms = sorted({m["domain"] for m in members if m.get("domain")})
    if doms:
        return "d:" + doms[0]
    phones = sorted({m["phone_norm"] for m in members if m.get("phone_norm")})
    if phones:
        return "p:" + phones[0]
    m = members[0]
    return f"n:{(m.get('name') or '').lower()}|{(m.get('city') or '').lower()}"


def summarise(members: list[dict]) -> dict:
    hq = sorted(members, key=lambda m: (-(m.get("reviews") or 0), m["found_at"], m["place_key"]))[0]
    reviews = sum(m.get("reviews") or 0 for m in members)
    rated = [(m["rating"], m.get("reviews") or 0) for m in members if m.get("rating") is not None]
    weight = sum(w for _, w in rated)
    rating = (round(sum(r * w for r, w in rated) / weight, 2) if weight
              else (round(sum(r for r, _ in rated) / len(rated), 2) if rated else None))
    site = next((m for m in [hq] + members if m.get("domain")), None)
    return {
        "name": hq["name"], "category": hq["category"],
        "website": f"https://{site['domain']}" if site else (hq.get("website") or None),
        "domain": site["domain"] if site else None,
        "website_type": "website" if site else hq.get("website_type"),
        "phone": hq.get("phone") or next((m["phone"] for m in members if m.get("phone")), None),
        "hq_address": hq["address"], "hq_city": hq["city"], "hq_state": hq["state"], "hq_postal_code": hq["postal_code"],
        "locations": len(members), "location_cities": j(sorted({m["city"] for m in members if m.get("city")})),
        "rating": rating, "reviews": reviews,
        "territories": j(sorted({m["territory"] for m in members})), "queries": j(sorted({m["query"] for m in members})),
    }


FIELDS = ["name", "category", "website", "domain", "website_type", "phone", "hq_address", "hq_city", "hq_state",
          "hq_postal_code", "locations", "location_cities", "rating", "reviews", "territories", "queries"]


def run(ctx, opts) -> None:
    db = ctx["db"]
    rows = db.q("SELECT * FROM places ORDER BY found_at, place_key")
    if not rows:
        say("20 dedupe: no listings yet. Run stage 10 first.")
        return
    with StageRun(db, "s20_dedupe") as r:
        existing = {b["bkey"]: b["id"] for b in db.q("SELECT id, bkey FROM businesses")}
        next_n, seen, ts = db.next_id(), set(), now()
        for members in group(rows):
            key, data = bkey(members), summarise(members)
            seen.add(key)
            if key in existing:
                bid = existing[key]
                db.x(f"UPDATE businesses SET {', '.join(f + ' = ?' for f in FIELDS)}, "
                     "status = CASE WHEN status = 'merged' THEN NULL ELSE status END, updated_at = ? WHERE id = ?",
                     [data[f] for f in FIELDS] + [ts, bid])
                r.count("updated")
            else:
                bid = f"B{next_n:06d}"
                next_n += 1
                db.x(f"INSERT INTO businesses (id, bkey, {', '.join(FIELDS)}, created_at, updated_at) "
                     f"VALUES (?, ?, {', '.join('?' * len(FIELDS))}, ?, ?)", [bid, key] + [data[f] for f in FIELDS] + [ts, ts])
                r.count("new")
            if len(members) > 1:
                r.count("multi_location")
            db.many("UPDATE places SET business_id = ? WHERE place_key = ?", [(bid, m["place_key"]) for m in members])
        gone = [k for k in existing if k not in seen]
        db.many("UPDATE businesses SET status = 'merged', updated_at = ? WHERE bkey = ?", [(ts, k) for k in gone])
        db.commit()
    n = len(seen)
    say(f"20 dedupe: {len(rows)} listings -> {n} companies ({r.counts.get('new', 0)} new, "
        f"{r.counts.get('updated', 0)} updated). {r.counts.get('multi_location', 0)} have more than one listing.")
    for b in db.q("SELECT id, name, locations, location_cities FROM businesses WHERE locations > 2 "
                  "AND (status IS NULL OR status != 'merged') ORDER BY locations DESC LIMIT 3"):
        say(f"   {b['id']}  {b['name']:32} {b['locations']} locations -> one HQ record")
    say("Next: stage 30 (filters).")
