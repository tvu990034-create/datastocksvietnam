# MCH — Masan Consumer historical matched-trade data

## Collection status

This folder is the MCH tick-data collection workspace. **No raw MCH tick records have been downloaded or committed yet.** This update adds the importer, source notes, output layout, and an empty coverage manifest; it does not fabricate or claim market observations.

MCH has traded for several years:
- First trading day on UPCoM: **2017-01-05**.
- Transfer from UPCoM to HOSE: effective **2025-12-22**.
- First HOSE trading day: **2025-12-25**.

A multi-year MCH tape is historically possible from the UPCoM period onward, but only if DNSE still serves those records to this API account. The importer preserves DNSE's `marketId` field so the market transition remains visible.

## Primary source: DNSE OpenAPI

- Endpoint: `GET https://openapi.dnse.com.vn/price/MCH/trades`
- Query parameters: `boardId`, `from`, `to`, `limit`, `nextPageToken`.
- The documented query interval must not exceed one day.
- Pagination uses `nextPageToken`; the importer follows every page and detects repeated tokens.
- Records include `time`, `symbol`, `marketId`, `boardId`, `matchPrice`, `matchQtty`, and `side` among other fields.

Official documentation:
- Historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- Authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Market data overview: https://developers.dnse.com.vn/docs/dnse/market-data/
- Official SDK: https://github.com/dnse-tech/openapi-sdk

The importer downloads one Vietnam calendar day at a time and partitions files by year, month, and board. It uses the DNSE SDK for request signing and reads credentials only from environment variables.

## Run locally

Python 3.10+:

```bash
python -m pip install -r MCH/requirements.txt

# Set newly rotated credentials in your shell; never paste them into source files.
export DNSE_API_KEY="YOUR_ROTATED_KEY"
export DNSE_API_SECRET="YOUR_ROTATED_SECRET"

# First validate a recent date.
python MCH/download_ticks.py --start 2026-12-14 --end 2026-12-14 --boards G1

# Test historical availability during the UPCoM period.
python MCH/download_ticks.py --start 2020-01-02 --end 2020-01-02 --boards G1
python MCH/download_ticks.py --start 2017-01-05 --end 2017-01-05 --boards G1

# Only after those tests succeed, run the full available history.
python MCH/download_ticks.py --start 2017-01-05 --end 2026-12-15 --boards G1
```

PowerShell:

```powershell
py -m pip install -r .\MCH\requirements.txt
$env:DNSE_API_KEY = "YOUR_ROTATED_KEY"
$env:DNSE_API_SECRET = "YOUR_ROTATED_SECRET"
py .\MCH\download_ticks.py --start 2017-01-05 --end 2026-12-15 --boards G1
```

To include all documented DNSE boards, pass `--boards G1,G4,T1,T3,T4,T6`. Keep boards separate in analysis; negotiated trades and odd-lot prints are not interchangeable with regular-lot executions.

The documented API range is a maximum of one day per request, not a guarantee of historical retention. The oldest usable MCH tick date must be established from successful provider responses. An `EMPTY` result means DNSE responded successfully without rows for that date/board; an `ERROR` result means the date remains unverified and should be retried.

## Output layout

```text
MCH/
  README.md
  download_ticks.py
  requirements.txt
  sources/catalog.md
  metadata/coverage.csv
  data/
    YYYY/
      MCH_G1_YYYY-MM.jsonl.gz
```

Each JSONL record is a raw matched trade returned by DNSE. The script appends one gzip member per successfully fetched date. The coverage manifest records date, symbol, board, status, row count, page count, output path, retrieval timestamp, and errors.

## Run from GitHub Actions

The manual workflow is `.github/workflows/mch-dnse-download.yml`:
1. Add newly rotated `DNSE_API_KEY` and `DNSE_API_SECRET` under repository Settings → Secrets and variables → Actions.
2. Open Actions → **Download MCH DNSE historical ticks** → Run workflow.
3. Use start date `2017-01-05`, end date blank for today, and board `G1` for the main regular-lot trade tape.
4. The workflow commits returned compressed records and updates `MCH/metadata/coverage.csv`. Inspect the manifest for the oldest successful date and any API errors.

This workflow is manual to avoid starting a large multi-year backfill unexpectedly. The workflow cannot download anything unless the two repository Actions secrets are configured.

## Data quality and interpretation

- Preserve raw records and provider `marketId`; do not relabel UPCoM data as HOSE.
- Keep G1 regular-lot, G4 odd-lot, and T1/T3/T4/T6 negotiated boards separate.
- Preserve `side=UNSPECIFIED` as unknown; do not infer buy/sell direction.
- These are matched trades, not historical bid/ask depth or full order-book snapshots.
- Do not fill API gaps with OHLCV bars, synthetic trades, or interpolated prices.
- Sort by provider timestamp when building a consolidated research dataset; reruns can append another gzip member for a date, so deduplicate exact raw records before analysis.

## Public sources searched

GitHub and Hugging Face searches for downloadable MCH transaction/tick datasets did not surface a provenance-verifiable multi-year raw execution archive. Public quote/history pages are daily OHLCV or instrument metadata, not matched-trade ticks, and are not substituted here.

## Security and redistribution

The API key and secret were exposed in the chat. Revoke that key pair and create a new one before running this collector. DNSE treats the API key and secret as sensitive credentials. Store replacements only in environment variables or private GitHub Actions secrets; never commit them.

The repository is private, but data-use/redistribution terms still apply. Confirm DNSE's applicable terms before distributing raw provider responses or moving the repository to public visibility.
