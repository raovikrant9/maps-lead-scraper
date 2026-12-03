"""30 · Filter: keep the companies worth contacting, and record why the rest were dropped.

Every company gets `status = kept` or `filtered:<first rule it failed>` (checked in the order
below), from `filters:` in the config (all optional):

| rule | drops a company when |
|---|---|
| `max_locations` | it has more listings than this (national chains you can't sell to locally) |
| `require_website` | it has no real website (only a Facebook / Yelp page, or nothing) |
| `require_phone` | it has no phone number |
| `min_reviews` / `max_reviews` | total reviews across its locations are outside the range (tiny or brand-new shops / big brands) |
| `min_rating` | its review-weighted rating is lower |
| `categories_any` | its Maps category contains none of these words |
| `exclude_categories` / `exclude_names` | its category / name contains one of these words |
| `exclude_domains` | its root domain is listed (customers, competitors) |

Free and instant: change the rules and re-run as often as you like. Nothing is deleted.
"""
from __future__ import annotations

from mls.common import root_domain, say
from mls.runlog import StageRun


def _has(text, words) -> bool:
    t = (text or "").lower()
    return any(w.lower() in t for w in words or [])


def verdict(b: dict, f: dict) -> str:
    if f.get("require_website") and b.get("website_type") != "website":
        return "filtered:no_website"
    if f.get("require_phone") and not b.get("phone"):
        return "filtered:no_phone"
    if f.get("max_locations") is not None and (b.get("locations") or 1) > f["max_locations"]:
        return "filtered:too_many_locations"
    reviews = b.get("reviews") or 0
    if f.get("min_reviews") is not None and reviews < f["min_reviews"]:
        return "filtered:too_few_reviews"
    if f.get("max_reviews") is not None and reviews > f["max_reviews"]:
        return "filtered:too_many_reviews"
    if f.get("min_rating") is not None and (b.get("rating") or 0) < float(f["min_rating"]):
        return "filtered:low_rating"
    if f.get("categories_any") and not _has(b.get("category"), f["categories_any"]):
        return "filtered:category"
    if _has(b.get("category"), f.get("exclude_categories")):
        return "filtered:excluded_category"
    if _has(b.get("name"), f.get("exclude_names")):
        return "filtered:excluded_name"
    if b.get("domain") and b["domain"] in {root_domain(d) for d in f.get("exclude_domains") or []}:
        return "filtered:excluded_domain"
    return "kept"


def run(ctx, opts) -> None:
    db, f = ctx["db"], ctx["cfg"].get("filters") or {}
    rows = db.q("SELECT * FROM businesses WHERE status IS NULL OR status != 'merged'")
    if not rows:
        say("30 filter: no companies yet. Run stages 10 and 20 first.")
        return
    counts: dict = {}
    with StageRun(db, "s30_filter") as r:
        for b in rows:
            v = verdict(b, f)
            counts[v] = counts.get(v, 0) + 1
            db.x("UPDATE businesses SET status = ? WHERE id = ?", (v, b["id"]))
        r.counts.update(counts)
        db.commit()
    kept = counts.pop("kept", 0)
    say(f"30 filter: {len(rows)} companies -> {kept} kept"
        + ("; dropped: " + ", ".join(f"{k.split(':')[1]} {v}" for k, v in sorted(counts.items(), key=lambda x: -x[1]))
           if counts else ""))
    say("Next: stage 40 (MX + website emails, free).")
