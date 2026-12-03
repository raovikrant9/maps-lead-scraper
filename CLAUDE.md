# maps-lead-scraper: notes for Claude Code

Business categories × territories → Google Maps listings → one row per company (chains collapsed
to an HQ record) → filters → MX + website emails → optional owner → CSV. Read README.md first.
`python run.py demo` runs the whole pipeline offline on invented data: use it to show someone the flow.

## How to operate

- Everything goes through `python run.py ...` (`python run.py -h`). Don't edit the database by hand.
- The search lives in `config/search.yaml` (copy from `config/examples/`). Any command validates it.
- **Spending:** stages 10 (Serper) and 50 (Prospeo) stop and print the cost unless `--spend` is passed.
  Ask the user before adding `--spend`, and suggest `--limit 2` on stage 10 for a first test.
- Filters (stage 30) are free: when the user wants a different cut, change `filters:` and re-run
  stage 30 and the export. Don't re-search for that.
- For a big metro, add suburbs or ZIP codes to `territories` / `zip_codes` rather than raising `max_pages`.

## Conventions

- Keys only from `.env` (see `.env.example`); never print or commit them.
- One stage = one file in `stages/`, `run(ctx, opts)`, documented at the top.
- Stages call vendors only through `mls/providers/__init__.py`; `demo.py` implements the same interface.
- `data/`, `exports/` and `config/search.yaml` hold real data and are git-ignored.
- Tests: `python -m unittest discover tests`.
