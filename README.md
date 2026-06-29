# Local Business Scraper

A small, self-hosted data pipeline that collects German local-business listings, enriches them with AI, geocodes their addresses, and loads the result into MongoDB. It was built to bootstrap the dataset for a B2B service-provider directory.

The pipeline is split into independent worker processes that communicate through SQLite queues, so it can run unattended (e.g. 24/7 on a Raspberry Pi via Docker) and scale horizontally.

---

## How it works

```
 de_cities.csv ──► generator.py ──► tasks.db (queue: city × industry)
                                        │
                                        ▼
                                  harvester.py ──► results.db (RAW listings)
                                  (scrapes listing pages via proxy)
                                        │
                                        ▼
                                  analyzer.py ──► MongoDB  (enriched companies)
                                  - Nominatim geocoding      └► final-data.db (backup)
                                  - OpenAI category mapping
                                  - OpenAI website extraction
                                  - data-quality scoring
                                  - de-duplication
```

1. **`generator.py`** — Reads a list of German cities (`de_cities.csv`), builds a search task for every *city × industry* combination, weights them by population, and writes them into a `tasks.db` queue.
2. **`harvester.py`** — Pulls tasks from the queue and scrapes paginated business-listing pages (parsing `JSON-LD` structured data), routed through an HTTP proxy. Raw results land in `results.db`.
3. **`analyzer.py`** — Takes each raw entry and:
   - geocodes the address via **OpenStreetMap Nominatim**,
   - skips it if the company already exists in MongoDB (de-duplication),
   - maps the listing's industry to an internal category (exact match, with an **OpenAI** fallback),
   - fetches the company website and extracts a description, email, social links, opening hours and tags via **OpenAI**,
   - computes a 0–100 data-quality score,
   - writes the final document to **MongoDB** (plus a local SQLite backup).

`export_to_json.py` and `test_proxy.py` are small utilities for dumping the results DB to JSON and verifying the proxy connection.

## Tech stack

- **Python 3.9+** — `requests`, `BeautifulSoup`, `openai`, `pymongo`
- **SQLite** as a lightweight job queue between workers (WAL mode for safe concurrency)
- **MongoDB** as the destination store
- **OpenAI** (`gpt-4o-mini`) for category mapping and website content extraction
- **OpenStreetMap Nominatim** for geocoding
- **Docker / Docker Compose** for deployment

## Project layout

| File | Purpose |
|------|---------|
| `generator.py` | Builds the scraping task queue from `de_cities.csv` |
| `harvester.py` | Scrapes listing pages → `results.db` |
| `analyzer.py` | Enriches + scores entries → MongoDB |
| `export_to_json.py` | Exports `results.db` to JSON |
| `test_proxy.py` | Verifies the proxy config |
| `de_cities.csv` | Input: German cities with population |
| `categories.json` | Reference: category & tag taxonomy (sample data) |
| `schemas/` | Mongoose schemas describing the target MongoDB documents (reference) |
| `Dockerfile`, `docker-compose.yml` | Deployment |
| `deployment_plan.md` | Raspberry Pi / Docker deployment guide |

## Getting started

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure credentials
cp .env.example .env
#   then edit .env and fill in your own keys

# 3. Build the task queue
python generator.py

# 4. Start scraping (writes to results.db)
python harvester.py

# 5. Enrich + upload (reads results.db, writes to MongoDB)
python analyzer.py
```

Configuration is read from a git-ignored `.env` file — see `.env.example` for all available variables. The proxy is optional: leave `PROXY_USER`/`PROXY_PASS` empty to run without one.

### Docker

```bash
docker compose up -d --build
# scale the (CPU/IO-bound) analyzer:
docker compose up -d --scale analyzer=3
```

See [`deployment_plan.md`](./deployment_plan.md) for the full deployment guide.

## Notes

- This is an early personal project. The code is intentionally pragmatic (single-file workers, inline SQL) rather than over-engineered.
- **Web scraping responsibly:** only scrape sites you are allowed to, respect each site's Terms of Service and `robots.txt`, and rate-limit your requests. This repository is shared for educational and portfolio purposes.

## License

Released under the [MIT License](./LICENSE) © 2026 Baran Sanli.
