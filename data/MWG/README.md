# MWG historical matched-trade data

This directory is prepared for raw MWG executions from DNSE. The initial scan date is **2014-07-14**, the first trading day of MWG on HOSE. DNSE's actual historical retention must be measured; this repository does not claim that all dates since 2014 are available.

## Layout

```
data/MWG/
  README.md
  SOURCES.md
  requirements.txt
  scripts/download_dnse_trades.py
  trades/
    board=G1/year=YYYY/MWG_YYYY-MM-DD.jsonl.gz
    board=G4/year=YYYY/MWG_YYYY-MM-DD.jsonl.gz
    board=T1/year=YYYY/MWG_YYYY-MM-DD.jsonl.gz
    ...
  logs/download_manifest.csv
```

Each gzip JSONL file contains the provider's original trade objects for one Vietnam calendar date and one board, sorted by event time. Identical-looking prints are preserved; the collector does not deduplicate trades by price/quantity. The manifest records date, board, status, row/page counts, file path and SHA-256.

## DNSE boards

- `G1`: regular-lot matching (main continuous market tape).
- `G4`: odd-lot executions.
- `T1`, `T3`: negotiated regular-lot transactions (during/after regular hours).
- `T4`, `T6`: negotiated odd-lot transactions (during/after regular hours).

Use `--boards ALL` to request all six boards. Use `--boards G1` for the standard regular-lot tape only.

## Credentials — never commit them

The downloader reads only these environment variables:

- `DNSE_API_KEY`
- `DNSE_API_SECRET`

Do not paste credentials into source files, workflow YAML, manifests, logs or commits. Add rotated credentials in **GitHub → Settings → Secrets and variables → Actions** as repository secrets with the exact names above. If a complete credential was previously pasted into a public location, revoke/rotate it before use.

## Run locally

Python 3.10+:

```bash
python -m pip install -r data/MWG/requirements.txt
export DNSE_API_KEY='your-api-key'
export DNSE_API_SECRET='your-api-secret'
python data/MWG/scripts/download_dnse_trades.py \
  --start 2014-07-14 --end 2026-12-15 --boards ALL
```

The downloader is resumable: successful and valid-empty date/board pairs are skipped on later runs. Failed pairs remain eligible for retry. Use `--overwrite` to deliberately fetch a date/board again. Weekends are recorded as `non_trading_day`; exchange holidays are queried and generally recorded as `empty` if DNSE returns no trades.

## GitHub Actions

After adding the two repository secrets:

1. Open **Actions → Download MWG DNSE historical trades → Run workflow**.
2. Keep the date range `2014-07-14` to the required end date, or choose a smaller chunk.
3. Choose `ALL` for all boards or `G1` for the main regular-lot tape.
4. The workflow commits the compressed daily files and manifest.

The workflow is manual-only. Large date ranges may be split into several runs; already-completed date/board pairs are skipped.

## Important data-quality rule

A successful API response is not proof of full historical coverage. Inspect `logs/download_manifest.csv`, earliest/latest event timestamps, missing trading dates, returned market IDs and page counts. Never fill missing ticks using OHLC candles or synthetic rows. See [SOURCES.md](SOURCES.md) for the source audit.
