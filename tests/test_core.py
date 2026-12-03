"""Tests for the parts that must never silently change: normalisers, dedupe grouping, filters, config.

Run: python -m unittest discover tests
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mls import config  # noqa: E402
from mls.common import norm_phone, root_domain, website_type  # noqa: E402
from mls.providers.web import classify_esp, emails_in  # noqa: E402
from stages.s10_search import split_address  # noqa: E402
from stages.s20_dedupe import bkey, group, summarise  # noqa: E402
from stages.s30_filter import verdict  # noqa: E402
from stages.s50_owner import best  # noqa: E402


def place(key, name, domain=None, phone=None, city="Phoenix", reviews=10, rating=4.5):
    return {"place_key": key, "name": name, "domain": domain, "phone_norm": phone, "phone": phone, "city": city,
            "state": "AZ", "postal_code": None, "address": f"1 Main St, {city}, AZ", "category": "HVAC contractor",
            "website": f"https://{domain}" if domain else None, "website_type": "website" if domain else "none",
            "reviews": reviews, "rating": rating, "territory": city, "query": "hvac", "found_at": key}


class Normalisers(unittest.TestCase):
    def test_root_domain(self):
        self.assertEqual(root_domain("https://www.acme.com/locations/phoenix"), "acme.com")
        self.assertEqual(root_domain("shop.acme.co.uk"), "acme.co.uk")

    def test_phone(self):
        self.assertEqual(norm_phone("+1 (555) 010-1234"), "5550101234")
        self.assertEqual(norm_phone("555.010.1234"), "5550101234")
        self.assertIsNone(norm_phone("12"))

    def test_website_type(self):
        self.assertEqual(website_type("https://www.facebook.com/acme"), "social")
        self.assertEqual(website_type("https://m.yelp.com/biz/acme"), "directory")
        self.assertEqual(website_type("https://acme.com"), "website")
        self.assertEqual(website_type(None), "none")

    def test_address(self):
        self.assertEqual(split_address("12 Main St, Phoenix, AZ 85004, United States"), ("Phoenix", "AZ", "85004"))
        self.assertEqual(split_address("12 Main St, Austin, TX 78701"), ("Austin", "TX", "78701"))

    def test_esp_and_site_emails(self):
        self.assertEqual(classify_esp(["aspmx.l.google.com"]), "google")
        self.assertEqual(classify_esp([]), "none")
        html = 'mail <a href="mailto:Info@Acme.com">x</a> other@example.com logo@2x.png sales@shop.acme.com'
        self.assertEqual(emails_in(html, "acme.com"), ["info@acme.com", "sales@shop.acme.com"])


class Dedupe(unittest.TestCase):
    def test_chain_collapses_by_domain_and_phone_transitively(self):
        rows = [place("1", "Acme Air", "acme.com", "111", "Phoenix", reviews=50),
                place("2", "Acme Air Mesa", "acme.com", "222", "Mesa", reviews=200),
                place("3", "Acme Air (no site)", None, "222", "Mesa"),       # linked by phone to #2
                place("4", "Other Co", "other.com", "333")]
        groups = sorted(group(rows), key=len, reverse=True)
        self.assertEqual([len(g) for g in groups], [3, 1])
        s = summarise(groups[0])
        self.assertEqual(s["locations"], 3)
        self.assertEqual(s["hq_city"], "Mesa")          # the most-reviewed location is the HQ
        self.assertEqual(bkey(groups[0]), "d:acme.com")

    def test_social_links_never_merge(self):
        rows = [place("1", "A", None, None), place("2", "B", None, None)]
        self.assertEqual(len(group(rows)), 2)


class Filters(unittest.TestCase):
    F = {"require_website": True, "min_reviews": 10, "max_locations": 5, "min_rating": 4.0,
         "categories_any": ["hvac"], "exclude_names": ["depot"]}

    def b(self, **kw):
        base = {"website_type": "website", "domain": "acme.com", "phone": "1", "reviews": 50, "rating": 4.5,
                "locations": 1, "category": "HVAC contractor", "name": "Acme Air"}
        return {**base, **kw}

    def test_rules(self):
        self.assertEqual(verdict(self.b(), self.F), "kept")
        self.assertEqual(verdict(self.b(website_type="social"), self.F), "filtered:no_website")
        self.assertEqual(verdict(self.b(reviews=3), self.F), "filtered:too_few_reviews")
        self.assertEqual(verdict(self.b(locations=40, reviews=9000), self.F), "filtered:too_many_locations")
        self.assertEqual(verdict(self.b(category="Plumber"), self.F), "filtered:category")
        self.assertEqual(verdict(self.b(name="Big Depot"), self.F), "filtered:excluded_name")


class Owner(unittest.TestCase):
    def test_earliest_title_wins(self):
        people = [{"name": "a", "title": "General Manager"}, {"name": "b", "title": "Owner & President"}]
        self.assertEqual(best(people, ["owner", "general manager"])["name"], "b")
        self.assertIsNone(best(people, ["ceo"]))


class Config(unittest.TestCase):
    def test_examples_valid(self):
        for f in (ROOT / "config" / "examples").glob("*.yaml"):
            with self.subTest(f=f.name):
                config.load(str(f))

    def test_zip_territories(self):
        cfg = {"search": {"territories": ["Austin, Texas, United States"], "zip_codes": ["78701"]}}
        self.assertEqual(config.territories(cfg), ["Austin, Texas, United States", "78701, United States"])

    def test_catches_problems(self):
        errs = config.check({"name": "x", "search": {"queries": [], "max_pages": 50}})
        self.assertEqual(len(errs), 3)


class DemoEndToEnd(unittest.TestCase):
    def test_demo(self):
        out = subprocess.run([sys.executable, str(ROOT / "run.py"), "demo"], capture_output=True, text=True,
                             cwd=ROOT, timeout=120, env={**os.environ, "DEMO_MODE": "1"})
        self.assertEqual(out.returncode, 0, out.stderr)
        for s in ("10 done:", "20 dedupe:", "locations -> one HQ record", "30 filter:", "40 done:", "50 done:",
                  "DEMO DONE"):
            self.assertIn(s, out.stdout)


if __name__ == "__main__":
    unittest.main()
