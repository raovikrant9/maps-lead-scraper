"""50 · Owner: the person who runs each kept company (optional, needs `owner.enabled: true`).

Searches a people database by the company's website for titles containing any of
`owner.titles`, and keeps the best match: the earliest title in your list wins, so put the one
you'd most like to reach first (e.g. owner before general manager). Saves `owner_name`,
`owner_title`, `owner_linkedin`. Companies with no match keep blank owner fields; many small
local businesses simply aren't in people databases.

Cost: 1 Prospeo credit per company that returns results. Stops and shows the estimate unless
`--spend`. `--limit N` checks N companies; `--force` re-checks ones already checked.
For verified emails of these people, feed the export into an email finder / verifier (the
companion `signal-outbound` and `abm-engine` repos include a strict two-verifier gate).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from mls.common import now, say
from mls.providers import people_at
from mls.runlog import StageRun


def best(people: list[dict], titles: list[str]) -> dict | None:
    """The person whose title matches the earliest entry in `titles` (ties: first returned)."""
    ranked = []
    for i, p in enumerate(people):
        t = (p.get("title") or "").lower()
        hit = next((k for k, w in enumerate(titles) if w.lower() in t), None)
        if hit is not None:
            ranked.append((hit, i, p))
    return min(ranked)[2] if ranked else None


def run(ctx, opts) -> None:
    db, o = ctx["db"], ctx["cfg"].get("owner") or {}
    if not o.get("enabled"):
        say("50 owner: off (set owner.enabled: true in the config to look up owners).")
        return
    sql = "SELECT id, name, domain FROM businesses WHERE status = 'kept' AND domain IS NOT NULL"
    if not opts.get("force"):
        sql += " AND owner_checked_at IS NULL"
    todo = db.q(sql + " ORDER BY reviews DESC, id")
    if opts.get("limit"):
        todo = todo[: opts["limit"]]
    if not todo:
        say("50 owner: nothing to do (every kept company with a website was checked). --force re-checks.")
        return
    say(f"50 owner: {len(todo)} companies -> up to {len(todo)} Prospeo credits")
    if not opts.get("spend"):
        say("STOPPED before spending. Continue with: python run.py stage s50_owner --spend  (add --limit 10 to test)")
        return
    titles = o["titles"]
    with StageRun(db, "s50_owner") as r, ThreadPoolExecutor(4) as pool:
        for b, people in pool.map(lambda b: (b, people_at(b["domain"], titles)), todo):
            if people:
                r.spend("prospeo", 1)
            p = best(people, titles)
            db.x("UPDATE businesses SET owner_name = ?, owner_title = ?, owner_linkedin = ?, owner_checked_at = ? "
                 "WHERE id = ?", (p and p["name"], p and p["title"], p and p["linkedin_url"], now(), b["id"]))
            r.count("found" if p else "not_found")
        db.commit()
    say(f"50 done: owner found for {r.counts.get('found', 0)} of {len(todo)} companies.")
    sample = db.q("SELECT id, name, owner_name, owner_title FROM businesses WHERE owner_name IS NOT NULL "
                  "ORDER BY reviews DESC LIMIT 3")
    for s in sample:
        say(f"   {s['id']}  {s['name']:32} {s['owner_name']} ({s['owner_title']})")
