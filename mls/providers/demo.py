"""Demo providers: the same functions as serper.py / web.py / prospeo.py, answered offline.

On with DEMO_MODE=1 (or `python run.py demo`). Every business is invented, lives on the reserved
`.test` TLD and has a (555) 0xx-xxxx phone number (an exchange starting with 0 is never assigned
in the North American numbering plan), so nothing here can touch a real business. Output is deterministic, so the demo and the tests are repeatable.

The data is shaped like real Maps results on purpose: a few multi-location companies that show
up in several territories (same website, different addresses), listings with only a Facebook or
Yelp page, listings with no website at all, and the same business returned by two queries.
"""
from __future__ import annotations

import hashlib

from ..common import slug

A = ["Summit", "Desert", "Copper", "Blue Mesa", "Canyon", "Polar", "Sunrise", "Redline", "Ironwood", "Juniper",
     "Mesa", "Cactus", "Valley", "Highland", "Pinecrest", "Riverbend", "Granite", "Lakeside", "Oakridge", "Brightwater"]
B = {"hvac": ["Heating & Air", "Comfort Systems", "Climate Control", "Mechanical", "Air Pros", "HVAC Services"],
     "dental": ["Dental", "Family Dentistry", "Smiles", "Dental Studio", "Orthodontics", "Dental Care"],
     "generic": ["Services", "Group", "Co", "Pros", "Solutions", "& Sons"]}
STREETS = ["Main St", "Oak Ave", "Industrial Pkwy", "Commerce Dr", "Cedar Ln", "Market St", "Park Blvd", "Mill Rd"]


def _h(*parts) -> int:
    return int(hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest(), 16)


def _kind(query: str) -> str:
    q = query.lower()
    if any(w in q for w in ("hvac", "air", "heating", "furnace", "cooling")):
        return "hvac"
    if any(w in q for w in ("dent", "orthodon", "teeth")):
        return "dental"
    return "generic"


def _business(kind: str, k: int, city: str, state: str) -> dict:
    """Business number k of this kind. Low k values are 'chains' that exist in every territory."""
    n = _h(kind, k)
    name = f"{A[n % 20]} {B[kind][(n // 20) % 6]}"
    chain = k < 3                      # three chains with branches in every territory (k=0: a big brand)
    site_roll = (n // 120) % 10
    if chain or site_roll < 6:
        website = (f"https://www.{slug(name).replace('-', '')}.test/locations/{slug(city)}" if chain
                   else f"https://{slug(name).replace('-', '')}{slug(city).replace('-', '')}.test/")
    elif site_roll < 8:
        website = f"https://facebook.test/{slug(name)}"   # a social page, not a real website
    elif site_roll < 9:
        website = f"https://yelp.test/biz/{slug(name)}-{slug(city)}"
    else:
        website = None
    loc = _h(kind, k, city)
    return {
        "title": name, "type": {"hvac": "HVAC contractor", "dental": "Dentist"}.get(kind, "Local business"),
        "address": f"{100 + loc % 8800} {STREETS[loc % 8]}, {city}, {state} {85000 + loc % 900:05d}",
        "phoneNumber": f"(555) 0{(loc if chain else n) % 100:02d}-{(loc if chain else n) // 100 % 10000:04d}",
        "website": website, "rating": round(3.4 + (n % 17) / 10, 1),
        "ratingCount": [3, 8, 14, 27, 41, 66, 120, 210, 380, 520][(n // 7) % 10] * (3 if chain else 1),
        "latitude": 33.0 + (loc % 1000) / 1000, "longitude": -112.0 - (loc % 1000) / 1000,
        "cid": str(_h("cid", kind, k, city) % 10**18),
    }


def places(query: str, location: str, page: int = 1, gl: str = "us") -> list[dict]:
    parts = [p.strip() for p in location.split(",")]
    city = parts[0]
    state = parts[1] if len(parts) > 2 else "AZ"
    if city.isdigit():  # a ZIP code territory
        city, state = f"Zip {city}", "AZ"
    kind = _kind(query)
    total = 26 + _h("size", query, location) % 18            # 26-43 listings per query + territory
    # overlapping pools: two queries in the same city return many of the same businesses
    offset = _h("offset", query) % 6
    base = 3 + (_h("city", city) % 50) * 60                   # independents are local to one city
    pool = []
    for k in range(total):
        b = _business(kind, k if k < 3 else base + k + offset, city, state)
        pool.append(b)
        if k == 0:                                               # a big brand: several branches per city
            for extra in (1, 2):
                pool.append({**b, "cid": b["cid"] + str(extra), "ratingCount": b["ratingCount"] // (extra + 1),
                             "address": f"{200 * extra + 7} {STREETS[extra]}, {city}, {state} 850{extra}0",
                             "phoneNumber": f"(555) 0{extra}{_h(city) % 10}-{2000 + extra * 111:04d}"})
        if not b["website"] and k % 2:                           # same shop listed twice, same phone
            pool.append({**b, "title": b["title"] + " LLC", "cid": b["cid"] + "1"})
    return pool[(page - 1) * 20: page * 20]


def mx_hosts(domain: str) -> list[str]:
    return [["aspmx.l.google.test"], ["acme.mail.protection.outlook.test"], ["smtp.secureserver.test"],
            ["aspmx.l.google.test"], ["mx.mailhost.test"], []][_h("mx", domain) % 6]


def site_emails(domain: str, max_pages: int = 3) -> list[str]:
    roll = _h("site", domain) % 4
    return [[], [f"info@{domain}"], [f"office@{domain}", f"service@{domain}"], [f"hello@{domain}"]][roll]


FIRST = ["Alex", "Jordan", "Sam", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn"]
LAST = ["Mercer", "Okafor", "Lindqvist", "Ramos", "Hale", "Novak", "Castillo", "Brandt", "Iyer", "Whitlock"]
TITLES = ["Owner", "President", "General Manager", "Operations Manager", "Founder & CEO", "Office Manager"]


def people_at(domain: str, titles: list[str]) -> list[dict]:
    n = _h("people", domain)
    if n % 3 == 0:  # many small businesses aren't in people databases at all
        return []
    out = []
    for k in range(1 + n % 3):
        m = _h("person", domain, k)
        first, last = FIRST[m % 10], LAST[(m // 10) % 10]
        out.append({"name": f"{first} {last}", "title": TITLES[(m // 100) % len(TITLES)],
                    "linkedin_url": f"https://linkedin.test/in/{slug(first + ' ' + last)}-{m % 10**4}"})
    words = [t.lower() for t in titles]
    return [p for p in out if any(w in p["title"].lower() for w in words)]
