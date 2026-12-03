#!/usr/bin/env python3
"""maps-lead-scraper: one command to drive the pipeline. `python run.py -h` for help.

  python run.py demo                                   # whole pipeline offline on invented businesses, no keys
  python run.py init --from config/examples/<x>.yaml   # create config/search.yaml
  python run.py all                                    # stages 10 -> 50, stops before anything paid
  python run.py all --spend                            # ... and runs the paid parts
  python run.py stage s10_search --spend --limit 2     # one stage (a cheap first test)
  python run.py status                                 # listings, companies, filters, spend
  python run.py export [--all]                         # CSV, one row per company

Options that apply everywhere: --config <path> (default config/search.yaml, or $MLS_CONFIG).
"""
from __future__ import annotations

import argparse
import importlib
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

if len(sys.argv) > 1 and sys.argv[1] == "demo":  # must be set before providers are imported
    os.environ["DEMO_MODE"] = "1"

from mls import config as config_mod  # noqa: E402
from mls.common import demo_mode, say  # noqa: E402
from mls.db import DB, unj  # noqa: E402

PIPELINE = ["s10_search", "s20_dedupe", "s30_filter", "s40_enrich", "s50_owner"]
STAGES = PIPELINE + ["s90_export"]
DEMO_CONFIG = ROOT / "config" / "examples" / "hvac-contractors.yaml"


def context(cfg_path: str | None, fresh: bool = False) -> dict:
    cfg = config_mod.load(cfg_path)
    name = ("demo-" if demo_mode() else "") + cfg["name"]
    if fresh:
        for f in (ROOT / "data").glob(f"{name}.db*"):
            f.unlink()
    return {"cfg": cfg, "db": DB(name), "name": name}


def stage(name: str, ctx: dict, opts: dict) -> None:
    importlib.import_module(f"stages.{name}").run(ctx, opts)


def cmd_init(src: str | None, cfg_path: str | None) -> None:
    dest = config_mod.path_for(cfg_path)
    if dest.exists():
        say(f"config exists: {dest.relative_to(ROOT)} (kept)")
        return
    src_p = Path(src) if src else DEMO_CONFIG
    src_p = src_p if src_p.is_absolute() else ROOT / src_p
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src_p, dest)
    say(f"created {dest.relative_to(ROOT)} from {src_p.relative_to(ROOT)}. Edit it, add SERPER_API_KEY to .env, "
        "then: python run.py all")


def cmd_status(ctx: dict) -> None:
    db = ctx["db"]
    say(f"config: {Path(ctx['cfg']['_path']).name}   database: {db.where}")
    s = db.one("SELECT COUNT(*) AS pairs, COALESCE(SUM(results), 0) AS n FROM searches")
    say(f"searched: {s['pairs']} query x territory pairs, {db.one('SELECT COUNT(*) AS n FROM places')['n']} unique listings")
    live = db.one("SELECT COUNT(*) AS n FROM businesses WHERE status IS NULL OR status != 'merged'")["n"]
    say(f"companies: {live}")
    for r in db.q("SELECT COALESCE(status, 'not filtered') AS s, COUNT(*) AS n FROM businesses "
                  "WHERE status IS NULL OR status != 'merged' GROUP BY status ORDER BY n DESC"):
        say(f"   {r['s']:28} {r['n']}")
    kept = db.one("SELECT SUM(CASE WHEN enriched_at IS NOT NULL THEN 1 ELSE 0 END) AS e, "
                  "SUM(CASE WHEN owner_name IS NOT NULL THEN 1 ELSE 0 END) AS o FROM businesses WHERE status = 'kept'")
    say(f"kept companies enriched: {kept['e'] or 0}, with an owner: {kept['o'] or 0}")
    totals: dict = {}
    for r in db.q("SELECT stage, cost FROM stage_runs"):
        for prov, units in (unj(r["cost"], {}) or {}).items():
            totals.setdefault(r["stage"], {}).setdefault(prov, 0)
            totals[r["stage"]][prov] += units
    say("spend so far: " + ("; ".join(f"{st} " + ", ".join(f"{p} {u:g}" for p, u in c.items())
                                      for st, c in sorted(totals.items())) or "nothing yet"))


def cmd_demo() -> None:
    say("DEMO MODE: invented businesses on .test domains, unassignable (555) 0xx phone numbers. No keys, no network.\n")
    ctx = context(str(DEMO_CONFIG), fresh=True)
    for s in PIPELINE:
        say("")
        stage(s, ctx, {"spend": True})
    say("")
    stage("s90_export", ctx, {})
    stage("s90_export", ctx, {"all": True})
    say("\nDEMO DONE. Open the CSVs in exports/: the kept list, and the full list with each filter reason.\n"
        "Then: python run.py init --from config/examples/hvac-contractors.yaml, add SERPER_API_KEY to .env, "
        "and python run.py all")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["demo", "init", "all", "stage", "status", "export"])
    ap.add_argument("targets", nargs="*", help="stage name")
    ap.add_argument("--config", help="search config (default config/search.yaml or $MLS_CONFIG)")
    ap.add_argument("--from", dest="src", help="init: example config to copy")
    ap.add_argument("--spend", action="store_true", help="run the paid parts (otherwise stop and show the cost)")
    ap.add_argument("--force", action="store_true", help="redo work that is already done")
    ap.add_argument("--limit", type=int, help="s10: first N query x territory pairs; s40/s50: first N companies")
    ap.add_argument("--all", action="store_true", help="export: include filtered companies")
    a = ap.parse_args()
    opts = {k: v for k, v in vars(a).items() if k not in ("command", "targets", "config", "src")}
    if a.command == "demo":
        return cmd_demo()
    if a.command == "init":
        return cmd_init(a.src, a.config)
    ctx = context(a.config)
    if a.command == "all":
        for s in PIPELINE:
            say("")
            stage(s, ctx, opts)
    elif a.command == "stage":
        if len(a.targets) != 1 or a.targets[0] not in STAGES:
            ap.error(f"usage: run.py stage <name>. Stages: {', '.join(STAGES)}")
        stage(a.targets[0], ctx, opts)
    elif a.command == "status":
        cmd_status(ctx)
    elif a.command == "export":
        stage("s90_export", ctx, opts)


if __name__ == "__main__":
    main()
