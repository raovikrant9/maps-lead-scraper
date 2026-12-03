# Config reference (`config/search.yaml`)

One YAML file describes what to search for, where, and what to keep. It is the only thing you
change to aim the scraper at a new market. Start from an example:

```bash
python run.py init --from config/examples/hvac-contractors.yaml    # or dental-clinics.yaml
```

Every command checks the config first and lists any problems before it runs.

---

## `name` (required)

A short slug. It names the database (`data/<name>.db`) and the exports. Different searches with
different names get separate databases.

## `search`: what and where (stage 10)

| Key | Type | Meaning |
|---|---|---|
| `queries` | list, required | search terms, as you'd type them into Google Maps (`hvac contractor`, `family dentistry`). Use a few phrasings: each finds some businesses the others miss, and overlaps are merged in stage 20. |
| `territories` | list | location strings, best as `City, State, Country` (`Mesa, Arizona, United States`). |
| `zip_codes` | list | postal codes, each searched as `<zip>, <zip_country>`. Use them for dense, even coverage of one metro. |
| `zip_country` | text | country appended to ZIP codes (default `United States`). |
| `country` | text | Google country code for the search (default `us`). |
| `max_pages` | 1-10 | pages per query × territory (default 3). Each page is up to ~20 listings and 1 credit; a pair stops early when a page comes back short. |

At least one of `territories` or `zip_codes` is required. Every query is searched in every
territory, so the number of pairs is `len(queries) × (len(territories) + len(zip_codes))`.

**Coverage tip.** Google decides how wide an area to search around each location, and deep
pages repeat the same businesses. For a big metro, list its suburbs or ZIP codes instead of
raising `max_pages`.

## `filters`: who to keep (stage 30)

All optional. Checked in this order; a company is marked with the first rule it fails.

| Key | Type | Drops a company when |
|---|---|---|
| `max_locations` | int | it has more merged listings than this (national chains) |
| `require_website` | bool | it has no real website (only a social or directory page, or nothing) |
| `require_phone` | bool | it has no phone number |
| `min_reviews` | int | total reviews across its locations are fewer |
| `max_reviews` | int | total reviews are more (household-name brands) |
| `min_rating` | 0-5 | its review-weighted rating is lower |
| `categories_any` | list | its Maps category contains none of these words (case-insensitive) |
| `exclude_categories` | list | its category contains one of these words |
| `exclude_names` | list | its name contains one of these words |
| `exclude_domains` | list | its website's root domain is listed (customers, competitors) |

Filters are free: change them and run `python run.py stage s30_filter` again.

## `enrich`: free enrichment (stage 40)

| Key | Default | Meaning |
|---|---|---|
| `mx` | `true` | look up MX records and classify the inbox provider (`google`, `microsoft`, `proofpoint`, `mimecast`, `godaddy`, `other`, `none`) |
| `website_scan` | `true` | read the company's homepage and contact pages and keep emails on its own domain |
| `website_pages` | `3` | how many of these to try, in order: homepage, `/contact`, `/contact-us`, `/about`, `/about-us` |

## `owner`: who runs it (stage 50, optional)

| Key | Meaning |
|---|---|
| `enabled` | `true` to run the lookup (needs `PROSPEO_API_KEY`) |
| `titles` | title words, most wanted first (`[owner, founder, president, general manager]`). A person matches if their title contains the word; the earliest match in this list wins. |

Small local businesses are often missing from people databases, so expect blanks.
