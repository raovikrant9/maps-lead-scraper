"""Load and check the search config (config/search.yaml by default). Reference: docs/CONFIG.md."""
from __future__ import annotations

from pathlib import Path

import yaml

from .common import ROOT, env

DEFAULT = ROOT / "config" / "search.yaml"


def path_for(arg: str | None = None) -> Path:
    p = Path(arg or env("MLS_CONFIG") or DEFAULT)
    return p if p.is_absolute() else ROOT / p


def load(arg: str | None = None) -> dict:
    p = path_for(arg)
    if not p.exists():
        raise SystemExit(f"No config at {p}.\nStart from an example: python run.py init "
                         "--from config/examples/hvac-contractors.yaml")
    cfg = yaml.safe_load(p.read_text()) or {}
    errors = check(cfg)
    if errors:
        raise SystemExit(f"{p} has problems:\n  - " + "\n  - ".join(errors))
    cfg["_path"] = str(p)
    return cfg


def territories(cfg: dict) -> list[str]:
    """Every location string to search: `territories` plus each ZIP code as '<zip>, <zip_country>'."""
    s = cfg.get("search") or {}
    out = list(s.get("territories") or [])
    out += [f"{z}, {s.get('zip_country', 'United States')}" for z in s.get("zip_codes") or []]
    return out


def check(cfg: dict) -> list[str]:
    errs = []
    if not cfg.get("name"):
        errs.append("`name` is required (it also names the database: data/<name>.db)")
    s = cfg.get("search") or {}
    if not s.get("queries"):
        errs.append("search.queries needs at least one search term (e.g. 'hvac contractor')")
    if not (s.get("territories") or s.get("zip_codes")):
        errs.append("search needs `territories` (e.g. 'Austin, Texas, United States') or `zip_codes`")
    mp = s.get("max_pages", 3)
    if not isinstance(mp, int) or not 1 <= mp <= 10:
        errs.append("search.max_pages must be a whole number from 1 to 10")
    f = cfg.get("filters") or {}
    for k in ("min_reviews", "max_reviews", "max_locations"):
        if k in f and f[k] is not None and not isinstance(f[k], int):
            errs.append(f"filters.{k} must be a whole number")
    if "min_rating" in f and f["min_rating"] is not None and not 0 <= float(f["min_rating"]) <= 5:
        errs.append("filters.min_rating must be between 0 and 5")
    o = cfg.get("owner") or {}
    if o.get("enabled") and not o.get("titles"):
        errs.append("owner.titles is required when owner.enabled is true")
    return errs
