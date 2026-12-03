"""Free enrichment from public sources: MX records (who hosts the inbox) and the business's own website.

- `mx_hosts(domain)`: Google DNS-over-HTTPS, no key.
- `site_emails(domain)`: fetches the homepage and a few common contact pages and returns
  addresses on the business's own domain (info@, office@, a named person@...). Only pages a
  browser would see are read; check the site's terms and robots.txt before running it at scale.
"""
from __future__ import annotations

import re
import time

import requests

UA = "Mozilla/5.0 (compatible; maps-lead-scraper; +https://github.com/)"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PAGES = ["", "/contact", "/contact-us", "/about", "/about-us"]
_MX: dict = {}


def mx_hosts(domain: str, tries: int = 3) -> list[str]:
    domain = (domain or "").lower()
    if domain in _MX:
        return _MX[domain]
    for a in range(tries):
        try:
            r = requests.get("https://dns.google/resolve", params={"name": domain, "type": "MX"}, timeout=15)
            if r.status_code == 200:
                hosts = [x["data"].split()[-1].rstrip(".").lower()
                         for x in r.json().get("Answer") or [] if x.get("type") == 15]
                _MX[domain] = hosts
                return hosts
        except requests.RequestException:
            pass
        time.sleep(0.8 * (a + 1))
    return []


def classify_esp(hosts: list[str]) -> str:
    """google | microsoft | proofpoint | mimecast | godaddy | other | none."""
    m = " ".join(hosts or []).lower()
    if not m.strip():
        return "none"
    for esp, words in (("google", ("google", "aspmx", "googlemail")),
                       ("microsoft", ("outlook", "office365")),
                       ("proofpoint", ("pphosted", "proofpoint")),
                       ("mimecast", ("mimecast",)),
                       ("godaddy", ("secureserver",))):
        if any(w in m for w in words):
            return esp
    return "other"


def emails_in(html: str, domain: str) -> list[str]:
    """Addresses on `domain` (or its subdomains) found in a page, de-duplicated, image names dropped."""
    found = []
    for e in EMAIL.findall(html or ""):
        e = e.lower().strip(".")
        host = e.split("@")[1]
        if (host == domain or host.endswith("." + domain)) and not e.endswith((".png", ".jpg", ".webp", ".svg")):
            if e not in found:
                found.append(e)
    return found


def site_emails(domain: str, max_pages: int = 3) -> list[str]:
    out: list[str] = []
    for path in PAGES[:max_pages]:
        try:
            r = requests.get(f"https://{domain}{path}", headers={"User-Agent": UA}, timeout=12, allow_redirects=True)
        except requests.RequestException:
            continue
        if r.status_code == 200 and "html" in r.headers.get("content-type", ""):
            out += [e for e in emails_in(r.text, domain) if e not in out]
        time.sleep(0.5)
    return out
