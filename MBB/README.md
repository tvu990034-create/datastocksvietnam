# MBB tick data (HOSE)

This folder stores actual matched-trade prints for MBB (Military Commercial Joint Stock Bank), retrieved from the DNSE OpenAPI historical-trades endpoint.

MBB's first trading day was **2011-11-01**. This is the earliest date scanned by default, not a guarantee that DNSE retains every trade since listing.

## Current archive status

**The tick archive has not been populated yet.** The repository currently contains the downloader and empty data directory only. Do not treat the manifest template or coverage template as downloaded market records. The initial GitHub Actions runs failed before producing data; configure the two DNSE repository secrets and run the workflow after verifying they are present.

## Layout
```
MBB/
  README.md
  requirements.txt
  scripts/download_dnse_trades.py
  data/raw/dnse/trades/board=G1/year=YYYY/MBB_YYYY-MM-DD.jsonl.gz
  metadata/download_manifest.csv
  metadata/coverage.csv
  sources/catalog.md
```

Each non-empty daily gzip JSONL contains original provider records for one date and board, sorted by timestamp. Identical-looking prints are preserved. The downloader never substitutes OHLC bars or synthetic records for missing ticks.

## Credentials
Use repository Actions secrets or local environment variables named `DNSE_API_KEY` and `DNSE_API_SECRET`. Do not put credentials in source code, workflow YAML, committed `.env` files or logs. Rotate credentials already shared in chat or another exposed location.

## Run locally
```bash
python -m pip install -r MBB/requirements.txt
export DNSE_API_KEY='your-rotated-key'
export DNSE_API_SECRET='your-rotated-secret'
python MBB/scripts/download_dnse_trades.py --start 2011-11-01 --end 2026-12-15 --boards G1
```
Use `--boards ALL` for G1, G4, T1, T3, T4 and T6.

## GitHub Actions
`.github/workflows/mbb-dnse-download.yml` runs after the downloader is added or changed and can also be started manually. It uses the two repository secrets above, then commits downloaded ticks and coverage metadata. The full scan can take a long time because DNSE requires one-day query windows and paginated retrieval. Reruns resume from successful/empty dates and retry failed pairs.

## Coverage semantics
- `ok`: one or more DNSE trade records were saved.
- `empty`: DNSE returned a valid response with no records.
- `non_trading_day`: Saturday/Sunday skipped locally.
- `error`: request failed after retries; rerun to retry.

An empty API response does not prove there were no trades when provider retention is undocumented. Validate actual earliest/latest timestamps and gaps before claiming a complete archive.
