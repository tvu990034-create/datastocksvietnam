# MSN — Masan Group historical matched-trade data

## Collection status

This folder is the MSN tick-data collection workspace. **No raw MSN tick records have been downloaded or committed yet.** The initial coverage manifest is empty and explicitly marks the dataset as not downloaded. This setup does not fabricate or claim market observations.

MSN is the HOSE-listed ticker of Masan Group. The stock began trading on HOSE on **2009-11-05**. The intended backfill start is that first trading date, subject to historical availability from DNSE.

## Primary source: DNSE OpenAPI

- Endpoint: `GET https://openapi.dnse.com.vn/price/MSN/trades`
- Query parameters: `boardId`, `from`, `to`, `limit`, `nextPageToken`.
- DNSE documents a maximum one-day query interval.
- Pagination uses `nextPageToken`; the downloader follows every page and detects repeated tokens.
- Raw trade rows include matched execution fields such as `time`, `symbol`, `boardId`, `matchPrice`, `matchQtty`, and `side`.

Official documentation:
- Historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- Authentication/signing: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Official Python SDK: https://github.com/dnse-tech/openapi-sdk

The downloader uses the same DNSE SDK and folder conventions as the MCH collector already in this repository. It requests one Vietnam calendar day at a time, follows all pagination tokens, retries transient errors, and records per-day status in a coverage manifest.

## Run locally

Python 3.10+:

```bash
python -m pip install --upgrade pip -r MSN/requirements.txt

# Set newly rotated credentials in your shell; never paste them into source files.
export DNSE_API_KEY="YOUR_ROTATED_KEY"
export DNSE_API_SECRET="YOUR_ROTATED_SECRET"

# Validate the current/most recent trading date first.
python MSN/download_ticks.py --start 2026-12-14 --end 2026-12-14 --boards G1

# Test earlier history in separate years before starting the full backfill.
python MSN/download_ticks.py --start 2020-01-02 --end 2020-01-02 --boards G1
python MSN/download_ticks.py --start 2010-01-04 --end 2010-01-04 --boards G1
python MSN/download_ticks.py --start 2009-11-05 --end 2009-11-05 --boards G1

# Full requested range, if DNSE confirms historical availability:
python MSN/download_ticks.py --start 2009-11-05 --end 2026-12-15 --boards G1
```

To include all documented DNSE boards, pass `--boards G1,G4,T1,T3,T4,T6`. Keep boards separate in analysis; regular-lot, odd-lot, and negotiated trades are not interchangeable.

The API's one-day request limit is **not** a guarantee of multi-year retention. The oldest available MSN tick date must be established by successful DNSE responses. An `EMPTY` result means DNSE responded successfully without rows for that date/board; an `ERROR` result remains unverified and should be retried.

## Output layout

```text
MSN/
  README.md
  download_ticks.py
  requirements.txt
  sources/
    catalog.md
  metadata/
    coverage.csv
  data/
    YYYY/
      MSN_G1_YYYY-MM.jsonl.gz
```

Each monthly file contains raw JSONL trade records compressed as gzip. The downloader appends one gzip member per successfully fetched date, which allows partial progress to be retained during long backfills. The CSV manifest records date, board, status, record count, page count, output path, retrieval time, and any error.

## Run from GitHub Actions

The manual workflow is `.github/workflows/msn-tick-backfill.yml`:

1. Revoke/rotate any DNSE credentials exposed in chat or logs.
2. In repository Settings → Secrets and variables → Actions, add new secrets named `DNSE_API_KEY` and `DNSE_API_SECRET`.
3. Open Actions → **Download MSN DNSE historical ticks** → Run workflow.
4. Start with one recent day and one older test day. Then backfill in year-sized ranges to keep each run manageable.
5. Inspect `MSN/metadata/coverage.csv` for the oldest successful date, empty dates, and errors.

The workflow is manual and cannot download anything until both repository Actions secrets are configured. It commits successful daily records and the manifest, including partial progress if some dates fail.

## Data quality and interpretation

- Preserve raw DNSE fields and board IDs; do not infer aggressor side when the source reports it as unspecified.
- These are matched trades, not historical bid/ask depth or full order-book snapshots.
- Do not fill API gaps with OHLCV bars, quotes, synthetic trades, or interpolated prices.
- Keep board types separate when building consolidated research data.
- Sort by provider timestamp and deduplicate only exact raw-record duplicates before analysis.
- DNSE's response and account permissions determine the available historical retention. A request returning no data does not prove the market had no trading.

## Security and redistribution

The API key and secret were exposed in the conversation. Revoke that pair and create replacements before running the downloader. Store replacements only in environment variables or private GitHub Actions secrets; never commit credentials to the repository.

This repository is private, but data-use and redistribution terms still apply. Confirm DNSE's applicable terms before distributing raw provider responses or making this repository public.
