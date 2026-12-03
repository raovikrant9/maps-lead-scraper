# maps-lead-scraper

Turn **"every HVAC contractor in five metros"** into a clean company list. Describe the business
types and territories in one YAML file. It searches Google Maps for every combination, merges
the duplicates (including multi-location chains, collapsed to **one HQ record**), drops the
businesses you don't want with rules you can read, and adds the inbox provider, the emails on
each company's own website and, optionally, the owner's name, title and LinkedIn profile.

```
 config/search.yaml ──▶ 10 search ──────▶ 20 dedupe ─────────▶ 30 filter ──────▶ 40 enrich ───────▶ 50 owner ──────▶ 90 export
  queries x territories   Google Maps via    same website or     reviews, rating,   MX -> inbox        owner / GM by    CSV, one row
  (cities or ZIP codes)   Serper, page by    phone = same        chains, website,   provider; emails   website (opt.,   per company
                          page, cached       company; chains     categories, names  on the company's   Prospeo)
                                             -> one HQ row       (reasons kept)     own site (free)
```

Built for **GTM engineers, RevOps teams and agencies** who sell to local and regional businesses
(home services, healthcare practices, trades, distributors) and need a TAM that counts
*companies*, not map pins. Code you own, cheap to run, and re-aimed at a new market by editing
one file.

**Contents:** [Try it without keys](#try-it-in-2-minutes-no-api-keys) · [Setup](#setup) ·
[Run it](#run-it-on-your-market) · [Stages](#what-each-stage-does) · [Dedupe and chains](#how-dedupe-and-chains-work) ·
[Outputs](#outputs) · [Swap a provider](#swapping-a-provider) · [Design choices](#design-choices) ·
[Troubleshooting](#troubleshooting) · [Repo map](#repo-map)

---

## Try it in 2 minutes (no API keys)

```bash
git clone <this repo> && cd maps-lead-scraper
python3 -m pip install -r requirements.txt
python3 run.py demo
```

The demo runs every stage on invented businesses (fictional names on reserved `.test` domains,
with phone numbers that can't exist) using offline fake providers
([mls/providers/demo.py](mls/providers/demo.py)). Nothing is fetched or spent. The fake data
has the same messiness as real Maps results: the same shop under several queries, regional
chains with a branch in every city, a big brand with several branches per city, businesses with
only a Facebook or Yelp page, and duplicate listings sharing a phone number. You'll see:

```
10 search: 15 query x territory pairs, up to 3 pages each -> 15 to 45 Serper credits
   [1/15] 'hvac contractor' in Phoenix, Arizona, United States: 42 listings, 3 page(s)
   ...
20 dedupe: 235 listings -> 181 companies (181 new, 0 updated). 33 have more than one listing.
   B000023  Blue Mesa Heating & Air          15 locations -> one HQ record
30 filter: 181 companies -> 79 kept; dropped: no_website 74, too_few_reviews 21, low_rating 6, too_many_locations 1
40 done: 79 enriched, 59 with an email on their own site. Inbox providers: google 31, none 14, microsoft 14, other 12, godaddy 8
50 done: owner found for 47 of 79 companies.
```

It writes two CSVs to `exports/`: the kept companies, and every company with the reason it
was dropped (`status`), so you can check the filters did what you meant.

---

## Setup

**Needs:** Python 3.9+. Two dependencies (`requests`, `PyYAML`). Storage is a local SQLite file, so there's nothing to set up.

```bash
python3 -m pip install -r requirements.txt
cp .env.example .env                                            # add your keys
python3 run.py init --from config/examples/hvac-contractors.yaml   # creates config/search.yaml
```

### API keys

| Key | Used for | Rough cost |
|---|---|---|
| `SERPER_API_KEY` | Google Maps results, stage 10, **required** ([serper.dev](https://serper.dev)) | 1 credit per page of up to ~20 listings; credit packs work out to roughly $0.30 to $1 per 1,000 |
| `PROSPEO_API_KEY` | owner lookup, stage 50, optional ([prospeo.io](https://prospeo.io)) | 1 credit per company that returns people; repeats within 30 days free |

MX lookups (Google DNS) and the website scan are free. A rough feel for cost: 3 queries × 10
territories × up to 3 pages = 30 to 90 Serper credits; the owner lookup adds at most one Prospeo
credit per kept company. Every paid stage prints its estimate and stops unless you pass
`--spend`, and API responses are cached in `data/cache/` for 30 days, so re-running never pays
twice.

---

## Run it on your market

1. **Describe the search** in `config/search.yaml`: what to search for, where, what to keep.
   Every field is in [docs/CONFIG.md](docs/CONFIG.md). Two worked examples:
   - [hvac-contractors.yaml](config/examples/hvac-contractors.yaml): independent HVAC contractors in five Southwest metros, owner lookup on
   - [dental-clinics.yaml](config/examples/dental-clinics.yaml): dental practices in one metro, searched ZIP code by ZIP code

2. **See the cost, then test small:**
   ```bash
   python3 run.py all                                # shows the cost of each paid stage, spends nothing
   python3 run.py stage s10_search --spend --limit 2 # just the first 2 query x territory pairs
   python3 run.py stage s20_dedupe
   python3 run.py stage s30_filter
   python3 run.py export --all                       # check the results and the filter reasons
   ```

3. **Run the lot:**
   ```bash
   python3 run.py all --spend
   python3 run.py status                             # listings, companies, filter reasons, spend
   python3 run.py export                             # exports/<name>_companies_<date>.csv
   ```

4. **Tune for free.** Filters (stage 30) cost nothing: change `filters:` and re-run
   `python3 run.py stage s30_filter`, then export again. Adding a territory or a query later
   only searches the new pairs; everything already found keeps its id.

---

## What each stage does

| Stage | What it does | Cost |
|---|---|---|
| **10 search** | Every query × territory on Google Maps, page by page up to `max_pages`, stopping early when a page comes back short. Each listing is stored once in `places`, keyed by its Google place id, with the query, territory and page that found it. Searched pairs are remembered and skipped next time. | 1 Serper credit per page |
| **20 dedupe** | Groups listings into companies: same website root domain or same phone number = same company (transitively). Each company gets a permanent id (`B000001`…), an HQ address, a location count, the cities it's in, summed reviews and a review-weighted rating. | free |
| **30 filter** | Marks each company `kept` or `filtered:<reason>`: no real website, no phone, too few or too many reviews, low rating, too many locations, wrong category, excluded name or domain. Nothing is deleted. | free |
| **40 enrich** | For kept companies with a website: MX records → inbox provider (`esp`: google, microsoft, godaddy, other, none), and emails on the company's own domain found on its homepage and contact pages. | free |
| **50 owner** | Optional. Looks up people at the company's website whose title contains one of `owner.titles`, and keeps the best match (earliest title in your list). | 1 Prospeo credit per company with results |
| **90 export** | CSV, one row per company, most-reviewed first. `--all` includes filtered companies and their reasons. | free |

Each stage documents itself at the top of its file in [stages/](stages/), and every run's
counts and spend go to the `stage_runs` table (`python3 run.py status` shows totals).

## How dedupe and chains work

Maps returns one listing per *location*, and the same location again for every query that
matches it. Counting listings overstates a market and sends five emails to the same company.

- **Same company** = same **website root domain** (`acme.com/locations/mesa` and
  `www.acme.com` are both `acme.com`) or same **phone number** (digits only). Links are
  transitive: if branch A shares a website with B, and B shares a phone with a listing that has
  no website, all three are one company.
- **Social and directory links never merge.** Two shops whose only "website" is a Facebook
  page or a Yelp listing are different companies, so only real websites count as a domain.
- **One HQ record.** A chain becomes one row with `locations` (how many listings were merged)
  and `location_cities`. The HQ address is the location with the most reviews, usually the
  flagship. It's a heuristic, so check it for accounts that matter.
- **Chains are a filter, not a mistake.** `max_locations` drops national brands you can't sell
  to locally, while 2 to 10 locations often marks a regional operator worth more than a
  single shop.
- **Ids are permanent.** Re-running after adding territories keeps every existing id. If new
  listings reveal that two companies are really one, the absorbed record is marked
  `status = merged` and drops out of exports.

## Outputs

| Where | What |
|---|---|
| `places` table | every listing as found: name, category, address (city/state/postal split out), phone, website, website type, rating, reviews, coordinates, which query/territory/page found it, its company id |
| `businesses` table | one row per company: id, name, category, website, domain, phone, HQ address, locations, location cities, rating, reviews, status, mx, esp, site emails, owner name/title/LinkedIn |
| `searches` table | which query × territory pairs were searched, pages and results |
| `stage_runs` table | every run: counts and provider spend |
| `exports/<name>_companies_<date>.csv` | `id, name, category, website, domain, phone, hq_address, hq_city, hq_state, hq_postal_code, locations, location_cities, rating, reviews, esp, site_emails, owner_name, owner_title, owner_linkedin, status, territories, queries` (UTF-8 with BOM, opens cleanly in Excel) |

## Swapping a provider

Stages never call a vendor directly. They import from
[mls/providers/\_\_init\_\_.py](mls/providers/__init__.py), which defines the interface:
`places`, `mx_hosts`, `site_emails`, `people_at`. To use the Google Places API, SerpApi or
Outscraper for Maps data, or Apollo for owners, write a module with the same function and
return shape (documented in that file) and point the name at it.
[mls/providers/demo.py](mls/providers/demo.py) is a complete second implementation to copy from.

## Using it with Claude Code

[CLAUDE.md](CLAUDE.md) tells Claude Code how to drive the repo safely: always through `run.py`,
show the cost and ask before `--spend`, test with `--limit` first, tune filters for free. So you
can say "find independent dental practices in these ZIP codes with 20+ reviews and give me the
ones on Google Workspace" and approve the spend when it asks.

## Design choices

- **An API, not a headless browser.** Maps data comes from a search API, so there are no
  browser profiles, CAPTCHAs or breakage when Google changes its page, and the cost is known
  in advance.
- **Companies, not pins.** Dedupe on website and phone with chain collapsing, because that's
  the unit you sell to and the only honest TAM count.
- **Keep everything, filter with reasons.** Raw listings are never thrown away and every
  dropped company says why, so a wrong filter is a free re-run, not a re-scrape.
- **Free before paid.** Filters, MX and the website scan run before the paid owner lookup,
  so you only pay for companies you'd actually contact.
- **Config, not code.** A new market is a new YAML file and its own database.
- **Idempotent everything.** Every stage can be re-run safely; searched pairs are skipped and
  ids never change.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No config at config/search.yaml` | `python3 run.py init --from config/examples/<one>.yaml` |
| `Missing keys: SERPER_API_KEY` | add it to `.env` (or `DEMO_MODE=1` to try things offline) |
| a territory finds 0 listings | the location string isn't one Google recognises: use "City, State, Country" or a ZIP code |
| the same few businesses in every page | Google's radius around a big city is limited. Split the metro into suburbs or ZIP codes instead of raising `max_pages` |
| two different companies merged | they share a phone number (an answering service, a franchise call centre). Look at `places` for that `business_id`; add one to `exclude_domains` or `exclude_names` if needed |
| a chain shows up as several companies | its branches use different domains and phones. Rare; merge them in your CRM, or exclude the extras |
| most companies are `filtered:no_website` | normal for trades; switch off `require_website` if you'll reach them by phone |
| `site_emails` empty for a company | the site hides emails behind a form or script. Use the owner lookup or an email finder |

## Repo map

```
run.py                     the one command (python3 run.py -h)
mls/
  common.py                settings (.env), root domain, phone normaliser, website type
  config.py                loads + validates the search config, expands ZIP codes
  db.py                    SQLite schema and helpers
  runlog.py                per-stage counts + spend → stage_runs
  providers/               interface (__init__), serper, web (MX + site emails), prospeo, demo
stages/                    s10_search … s90_export, one file per stage
config/examples/           two worked configs
docs/CONFIG.md             every config field explained
tests/                     unit tests + demo end-to-end (python3 -m unittest discover tests)
data/, exports/            your data (git-ignored)
```

## License

MIT. See [LICENSE](LICENSE). Respect each provider's terms of service, each website's terms
and robots.txt when scanning, and the anti-spam and privacy rules where you operate
(CAN-SPAM, GDPR, CASL...) when you contact the businesses you find.
