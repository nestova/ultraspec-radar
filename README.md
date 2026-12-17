# UltraSpec Radar

Finds geographic clusters of new-construction luxury homes and surfaces nearby older, individually-owned
parcels with low relative value — teardown, assemblage, and value-gap targets — then estimates what a builder
would likely pay for each one.

## Teardown field method (v0.2)

The defaults follow the teardown-hunting method used on real PropStream pulls:

| Step | Default | Where |
|---|---|---|
| Anchors | Built 2022+, worth $8M+ (best of estimate, a 2021+ sale, a real list price) | `config.py` |
| Too few anchors | Fewer than 20 → bar steps down to $5M, $3M, $2M, and the run says so | `pipeline.py` |
| Anchor cleanup | Townhome units on one site merge into one anchor; lone high-rise condo units are left out | `pipeline.py` |
| Candidates | Built 1985 or earlier, within 500 ft, valued below the anchor bar | `config.py` |
| Bad values | Estimates under the market's floor are replaced by the last sale and flagged | `scoring.py` |
| Groups | Miami Beach: Waterfront / Inland with High / Medium / Low confidence; elsewhere by zip | `grouping.py` |
| Score 0-100 | Price spread 35, lot 20, age past 40 yrs 15, distance 15, years owned 10, absentee 5; minus 15 for an entity buyer in the last 3 yrs, 10 for a pending sale, 10 for bad value data | `scoring.py` |
| Builder offer | Lot comps per lot sf in the zip (25th-75th pct band) blended with the nearby new-build price x the lot share builders paid; labeled pitch / close / value above | `builder_offers.py` |
| Export | Excel with Prime Teardowns, Round 1, Round 2, Clusters, Builder Offers tabs | `export.py` |

Every number in the table is a request parameter.

### Real data: Miami Beach

`backend/data/miami-beach-fl.json` is the Dec 15 2026 PropStream pull for Miami Beach (57 anchors, 460 older
homes within 500 ft, 55 entity lot purchases used as builder comps). Import another pull with:

```bash
cd backend
.venv/bin/python scripts/import_propstream.py --anchors anchors.txt --hits hits.txt \
  --market raleigh-nc --label "Raleigh, NC (PropStream)" --city Raleigh --state NC --retrieved 2026-12-15
```

Owner names in the dataset are public property records. Skip-trace results (phones, emails) are never stored
in this repository.

Implements the MVP scope of `PRD — UltraSpec Radar`: single pilot market, batch run, cluster detection →
500 ft parcel search → value/age filter → ownership filter → ranked output with CSV export.

## Pipeline

| Step | Module | Notes |
|---|---|---|
| 1. Discover $15M+ new construction | `app/providers` | Pluggable; ships with an offline pilot dataset |
| 2. Cluster detection | `app/clustering.py` | DBSCAN on haversine distance, default 0.5 mi / ≥2 anchors |
| 3. Adjacent parcel search | `app/pipeline.py` | 500 ft radius per anchor, deduped to the nearest anchor |
| 4. Value & age filter | `app/pipeline.py` | ≤$2.5M estimated value, built 1970 or earlier |
| 5. Ownership filter | `app/ownership.py` | Excludes LLC/corporate; trusts count as individual |
| 6. Rank & output | `app/pipeline.py`, `app/export.py` | Weighted proximity / value gap / lot size, ≤10 per cluster |

Every threshold in the table is a request parameter (`app/config.py`), not a constant. Each record keeps its
source and retrieval timestamp, and the run summary flags sources older than the freshness limit.

## Data sources

The PRD rules out scraping Zillow, and no licensed feed credentials are wired up yet, so the default
providers read an **offline synthetic pilot dataset** for Miami-Dade (`backend/data/miami-dade-fl.json`,
regenerate with `python scripts/generate_fixture.py`). It is structurally identical to what a licensed feed
returns, so swapping in a real source is a provider change only.

`app/providers/attom.py` is the placeholder for the licensed production path; it raises a clear error until
`ATTOM_API_KEY` is provisioned. Add new sources by implementing `ListingProvider` / `ParcelProvider` and
registering them in `app/providers/__init__.py`.

## Running locally

Backend (Python 3.10+):

```bash
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

Frontend (Node 20.19+):

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, proxies /api to port 8000
```

## Checks

```bash
cd backend && .venv/bin/python -m pytest -q && .venv/bin/ruff check app tests scripts
cd frontend && npm run lint && npm run build
```

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness |
| GET | `/api/markets` | Markets with a loaded dataset |
| GET | `/api/config/defaults` | Default thresholds and ranking weights |
| POST | `/api/run` | Run the pipeline, returns clusters + candidates + run summary |
| POST | `/api/run/export.csv` | Same run, as a CSV export |
| POST | `/api/run/export.xlsx` | Same run, as the field-layout Excel workbook |

## Out of scope

Owner outreach (explicitly excluded by the PRD), multi-market expansion, saved searches and new-cluster
alerts, and Secretary-of-State entity-registry cross-checks — the ownership classifier is name-pattern based
and routes ambiguous names to a review queue exposed in the run summary.
