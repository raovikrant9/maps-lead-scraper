"""The provider interface every stage calls. One place to swap a vendor.

Stages import from here, never from a vendor module. To use a different Maps source (Outscraper,
SerpApi, Google Places API) or people source (Apollo), write a module with the same function and
return shape and point the name below at it. `demo.py` is a complete second implementation.

  places(query, location, page, gl) -> [ {title, type, address, phoneNumber, website, rating,
                                          ratingCount, latitude, longitude, cid} ]   (<= PAGE_SIZE)
  mx_hosts(domain)                  -> [mx host]
  classify_esp(mx_hosts)            -> google | microsoft | ... | none
  site_emails(domain, max_pages)    -> [email on that domain]
  people_at(domain, titles)         -> [ {name, title, linkedin_url} ]
"""
from __future__ import annotations

from ..common import demo_mode
from . import prospeo, serper, web

if demo_mode():
    from . import demo as _maps
    from . import demo as _web
    from . import demo as _people
else:
    _maps, _web, _people = serper, web, prospeo

places = _maps.places
mx_hosts = _web.mx_hosts
site_emails = _web.site_emails
people_at = _people.people_at
classify_esp = web.classify_esp
PAGE_SIZE = serper.PAGE_SIZE
