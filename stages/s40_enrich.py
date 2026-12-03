"""40 · Enrich: inbox provider and public contact emails for every kept company with a website. Free.

- **MX** (`enrich.mx`, default on): who hosts the company's email (Google, Microsoft, GoDaddy...)
  -> `mx`, `esp`. `none` means the domain can't receive email at all.
- **Website emails** (`enrich.website_scan`, default on): reads the homepage and up to
  `enrich.website_pages` common contact pages (/contact, /about...) and keeps addresses on the
  company's own domain -> `site_emails`. These are usually role inboxes (info@, office@); verify
  them before sending.

`--limit N` enriches N companies; `--force` redoes ones already enriched. Runs 8 at a time.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from mls.common import now, say
from mls.db import j
from mls.providers import classify_esp, mx_hosts, site_emails
from mls.runlog import StageRun


def run(ctx, opts) -> None:
    db, e = ctx["db"], ctx["cfg"].get("enrich") or {}
    do_mx, do_site = e.get("mx", True), e.get("website_scan", True)
    pages = int(e.get("website_pages", 3))
    sql = "SELECT id, domain FROM businesses WHERE status = 'kept' AND domain IS NOT NULL"
    if not opts.get("force"):
        sql += " AND enriched_at IS NULL"
    todo = db.q(sql + " ORDER BY reviews DESC, id")
    if opts.get("limit"):
        todo = todo[: opts["limit"]]
    if not todo:
        say("40 enrich: nothing to do (no un-enriched kept companies with a website). --force redoes them.")
        return
    say(f"40 enrich: {len(todo)} companies (MX: {'on' if do_mx else 'off'}, website scan: "
        f"{'up to ' + str(pages) + ' pages each' if do_site else 'off'}). Free.")

    def one(b):
        mx = mx_hosts(b["domain"]) if do_mx else []
        return b, mx, (site_emails(b["domain"], pages) if do_site else [])

    with StageRun(db, "s40_enrich") as r, ThreadPoolExecutor(8) as pool:
        for b, mx, emails in pool.map(one, todo):
            db.x("UPDATE businesses SET mx = ?, esp = ?, site_emails = ?, enriched_at = ? WHERE id = ?",
                 (",".join(mx) or None, classify_esp(mx) if do_mx else None, j(emails) if do_site else None, now(), b["id"]))
            r.count("enriched")
            if emails:
                r.count("with_site_email")
        db.commit()
    esp = db.q("SELECT esp, COUNT(*) AS n FROM businesses WHERE status = 'kept' AND esp IS NOT NULL "
               "GROUP BY esp ORDER BY n DESC")
    say(f"40 done: {r.counts.get('enriched', 0)} enriched, {r.counts.get('with_site_email', 0)} with an email on "
        "their own site. Inbox providers: " + (", ".join(f"{x['esp']} {x['n']}" for x in esp) or "n/a"))
    say("Next: stage 50 (owner lookup, optional) or: python run.py export")
