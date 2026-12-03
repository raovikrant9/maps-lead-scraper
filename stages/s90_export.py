"""90 · Export: companies to CSV for a CRM import, a sequencer, Clay or Google Sheets. Free.

    python run.py export          # kept companies, most-reviewed first
    python run.py export --all    # every company, with the filter reason in `status`

Writes exports/<config name>_companies_<date>.csv (`_companies_all_` with --all). One row per company: chains appear once,
with the HQ address, the number of locations and the cities they're in.
"""
from __future__ import annotations

import csv
from datetime import date

from mls.common import ROOT, say
from mls.db import unj

COLS = ["id", "name", "category", "website", "domain", "phone", "hq_address", "hq_city", "hq_state",
        "hq_postal_code", "locations", "location_cities", "rating", "reviews", "esp", "site_emails",
        "owner_name", "owner_title", "owner_linkedin", "status", "territories", "queries"]


def run(ctx, opts) -> None:
    db = ctx["db"]
    sql = "SELECT * FROM businesses WHERE " + ("status != 'merged'" if opts.get("all") else "status = 'kept'")
    rows = db.q(sql + " ORDER BY reviews DESC, id")
    out = ROOT / "exports"
    out.mkdir(exist_ok=True)
    path = out / f"{ctx['name']}_companies{'_all' if opts.get('all') else ''}_{date.today().isoformat()}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:   # BOM: opens cleanly in Excel
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        for b in rows:
            w.writerow({**b, **{k: "; ".join(unj(b[k], []) or []) for k in
                                ("location_cities", "site_emails", "territories", "queries")}})
    say(f"90 export: {len(rows)} companies{' (all)' if opts.get('all') else ' (kept)'} -> {path.relative_to(ROOT)}")
