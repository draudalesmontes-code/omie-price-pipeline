# omie-price-pipeline

A small daily ETL pipeline for Iberian day-ahead electricity prices. It downloads the marginal price files that [OMIE](https://www.omie.es) publishes, validates and timestamps them, and lands them in Azure Blob Storage for analysis in Databricks.

```
OMIE (marginalpdbc_YYYYMMDD.1)
   │  extract.py   download, skip days already on disk
   ▼
data/raw/*.csv
   │  transform.py parse, add timestamps, validate
   ▼
data/clean/prices.csv  +  data/rejects/rejects.csv
   │  load.py      upload to Azure Blob (container: landing)
   ▼
landing/raw/…  landing/clean/prices.csv   →   Databricks
```

## Data

Each OMIE file holds one delivery day of 15-minute periods (96 on a normal day, 92 or 100 on clock-change days) with the marginal price in €/MWh for Portugal and Spain.

`data/clean/prices.csv` columns:

| column | meaning |
| --- | --- |
| `year`, `month`, `day`, `period` | as published by OMIE; period 1 starts at 00:00 local time |
| `price_pt`, `price_es` | marginal price, €/MWh |
| `delivery_start` | start of the period, `Europe/Madrid` with UTC offset |
| `delivery_date` | delivery day |

Rows go to `data/rejects/rejects.csv` with a `reason` when a price is missing, a price is outside the market limits (−600 to 4000 €/MWh since 2026-05-29), the same day and period appear twice, or the period number doesn't exist on that day (for example period 97 on a 96-period day).

After writing its outputs, `transform.py` runs a quality gate. It exits with an error, so nothing is uploaded, if any day between the first and last is missing, any day has the wrong number of periods, or any row was rejected.

## Run locally

Requires Python 3.12 or newer.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python src/extract.py 2026-12-01 2026-12-15   # inclusive range; one date for a single day
python src/extract.py --refresh 2026-12-01 2026-12-15   # also replace days OMIE has corrected
python src/transform.py
python src/load.py                             # needs .env, see below
python -m pytest -q
```

`load.py` reads the Azure connection string from a `.env` file in the project root (it is git-ignored):

```
AZURE_STORAGE_CONNECTION_STRING="DefaultEndpointsProtocol=https;AccountName=...;AccountKey=...;EndpointSuffix=core.windows.net"
```

Uploads overwrite existing blobs, so reruns are safe.

## GitHub Actions

[`.github/workflows/etl.yml`](.github/workflows/etl.yml) has two jobs:

- **test** runs `pytest` on every push.
- **etl** runs daily at 13:15 UTC (after OMIE publishes the next day's prices) and on manual dispatch. It re-checks every day from 7 days ago through tomorrow, so a missed day is filled and a corrected file is picked up on the next run, then transforms, uploads to Azure and commits any new data back to `main`. If one day fails to download, the other days are still processed and the run is marked failed at the end. If the quality gate fails, the job stops before anything is uploaded or committed.

The `etl` job reads `AZURE_STORAGE_CONNECTION_STRING` from the `OMEI-ENV` environment secrets.

## Layout

```
src/
  extract.py      download from OMIE
  transform.py    parse, timestamp, validate
  load.py         upload to Azure Blob
  Tests/          pytest suite
data/
  raw/            one CSV per delivery day
  clean/          combined, validated prices
  rejects/        rows that failed validation
notebooks/        Databricks notebooks
```
