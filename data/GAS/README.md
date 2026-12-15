# GAS market data

Stores actual GAS (PV GAS, HOSE) matched-trade prints returned by DNSE. GAS's first trading date was **2012-05-21**. This is the earliest scan date, not a guarantee that DNSE retains every trade since listing.

## Layout

```
data/GAS/
  README.md
  SOURCES.md
  requirements.txt
  scripts/download_dnse_trades.py
  trades/board=G1/year=YYYY/GAS_YYYY-MM-DD.jsonl.gz
  logs/download_manifest.csv
```

Each gzip JSONL file contains the original provider records for one date and board. Rows are timestamp-sorted; identical-looking prints are preserved and not deduplicated by price/quantity.

## Credentials

Never put credentials in source code, workflow YAML, public files or commit history. Use environment variables locally or repository Actions secrets:

- `DNSE_API_KEY`
- `DNSE_API_SECRET`

Rotate any credential already pasted into a chat, issue, or public location before use.

## Run locally

Python 3.10+:

```bash
python -m pip install -r data/GAS/requirements.txt
export DNSE_API_KEY='your-new-key'
export DNSE_API_SECRET='your-new-secret'
python data/GAS/scripts/download_dnse_trades.py --start 2012-05-21 --end 2026-12-15 --boards G1
```

Use `--boards ALL` to query G1 (regular lots), G4 (odd lots), T1/T3 (negotiated trades) and T4/T6 (odd-lot negotiated trades).

## GitHub Actions

1. Open **Settings → Secrets and variables → Actions**.
2. Add rotated `DNSE_API_KEY` and `DNSE_API_SECRET` repository secrets.
3. Open **Actions → Download GAS DNSE historical trades → Run workflow**.
4. Enter the date range and board selection. Defaults: 2012-05-21 to 2026-12-15, board G1.
5. The workflow commits downloaded files and the per-date/board manifest.

The workflow is manual only (`workflow_dispatch`).

## Manifest statuses

- `ok`: one or more trades were returned and stored.
- `empty`: DNSE returned a valid response with no trades.
- `non_trading_day`: Saturday or Sunday skipped locally.
- `error`: request failed after retries; the next run retries that date/board.

No OHLC bars are used to fill missing ticks. Public DNSE docs specify a maximum one-day request window and pagination but do not promise multi-year retention. Validate earliest/latest timestamps, market holidays, duplicates and session gaps before claiming complete coverage.

See [SOURCES.md](SOURCES.md) and [the source catalog](../../GAS/sources/catalog.md).
