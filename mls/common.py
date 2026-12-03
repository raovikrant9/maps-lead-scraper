"""Shared helpers: settings (.env), time, and the normalisers that dedupe depends on.

Keys are read from ONE place: the `.env` file in the repo root (copy `.env.example`).
Real environment variables win over `.env`, so cron / Docker / CI can inject them.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent

if sys.version_info < (3, 9):
    raise SystemExit("Python 3.9+ required.")


def _load_dotenv() -> None:
    f = ROOT / ".env"
    if not f.exists():
        return
    for line in f.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


_load_dotenv()


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name, "").strip()
    return v or default


def demo_mode() -> bool:
    return (env("DEMO_MODE") or "").lower() in ("1", "true", "yes")


def need(*names: str) -> None:
    """Exit with a clear message if a required key is missing (never in demo mode)."""
    if demo_mode():
        return
    missing = [n for n in names if not env(n)]
    if missing:
        raise SystemExit(f"Missing keys: {', '.join(missing)}\n"
                         f"Add them to {ROOT / '.env'} (see .env.example).")


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def say(msg: str = "") -> None:
    print(msg, flush=True)


# Second-level suffixes where the "root" domain is three labels (acme.co.uk), not two.
_SLD = {"co.uk", "org.uk", "ac.uk", "com.au", "net.au", "co.nz", "co.in", "co.jp", "com.br", "com.mx",
        "co.za", "com.sg", "co.kr"}


def root_domain(value: str | None) -> str | None:
    """'https://www.shop.acme.com/about' -> 'acme.com'. None for empty or non-domains."""
    if not value:
        return None
    host = re.sub(r"^[a-z]+://", "", value.strip().lower()).split("/")[0].split("?")[0].split(":")[0].strip(".")
    if "." not in host or " " in host:
        return None
    labels = host.split(".")
    if len(labels) >= 3 and ".".join(labels[-2:]) in _SLD:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def norm_phone(value: str | None, country: str = "us") -> str | None:
    """Digits only, national form for US/CA ('+1 (555) 010-0123' -> '5550100123'). None if too short."""
    d = re.sub(r"\D", "", value or "")
    if country in ("us", "ca") and len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d if len(d) >= 7 else None


# Hosts that are listings, not the business's own website. Matched on the host's labels,
# so "facebook" catches facebook.com and m.facebook.com.
SOCIAL = {"facebook", "instagram", "linkedin", "twitter", "x", "tiktok", "youtube", "pinterest", "nextdoor"}
DIRECTORY = {"yelp", "yellowpages", "bbb", "angi", "angieslist", "homeadvisor", "thumbtack", "houzz",
             "manta", "mapquest", "porch", "superpages", "chamberofcommerce", "groupon", "zocdoc",
             "healthgrades", "sites"}  # sites.google.com and similar page builders


def website_type(url: str | None) -> str:
    """website | social | directory | none. Only `website` domains are used to merge locations."""
    if not url:
        return "none"
    host = urlparse(url if "://" in url else "http://" + url).netloc.lower()
    labels = set(host.split("."))
    if labels & SOCIAL:
        return "social"
    if labels & DIRECTORY:
        return "directory"
    return "website" if "." in host else "none"


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")
