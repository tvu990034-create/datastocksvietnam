# datastocksvietnam

Vietnamese listed-equity market data and reproducible ingestion tools.

## DNSE matched-trade ticks for repository stocks

The manual workflow [DNSE all-stock tick backfill](.github/workflows/all-stock-tick-backfill.yml)
collects historical matched-trade records for the 30 ticker folders in this
repository: the original 15 (ACB, BID, BSR, CTG, FPT, GAS, GVR, HDB, HPG, LPB,
MBB, MCH, MSN, MWG, SAB) plus the 15 remaining VN30 constituents added
2026-12-16 (SHB, SSB, SSI, STB, TCX, TCB, VCB, VHM, VIB, VIC, VJC, VNM, VPB,
VPL, VRE — current VN30 basket effective 2026-08-03 per HOSE's July 2026
review: MCH/TCX in, TPB/PLX out, BSR in via May 2026 control-area replacement
of DGC).

The dedicated workflow
[DNSE VN30 remainder tick backfill](.github/workflows/vn30-remaining-tick-backfill.yml)
runs only the 15 new tickers with quota-friendly defaults: board `G1` and
`start_date=2026-03-25` (the earliest date DNSE OpenAPI was observed to
retain). Push a commit touching `.github/run-dnse-vn30-remaining` or run the
workflow manually to start/resume it; it is resumable via each ticker's
`metadata/dnse_tick_coverage.csv`.

### One-time setup

1. Revoke/rotate any DNSE API key pair that has been shared in chat, email,
   source code, logs, or another untrusted place.
2. In GitHub, open **Settings → Secrets and variables → Actions** and create
   repository secrets:
   - `DNSE_API_KEY`: the replacement DNSE API key.
   - `DNSE_API_SECRET`: the replacement DNSE API secret.
3. The workflow also accepts the legacy secret name `DNSE_API_SECRET_KEY`
   as a fallback, but `DNSE_API_SECRET` is the recommended name.

Never put credentials in source files, commits, workflow inputs, artifacts, or
a populated `.env` file. The checked-in `.env.example` contains placeholders only.

### Run a backfill

Open **Actions → DNSE all-stock tick backfill → Run workflow**.

- `symbols=REPO` runs all 14 tickers. A comma-separated subset such as
  `MBB,HPG,ACB` runs only those tickers.
- Leave `start_date` blank to use each ticker's first trading date recorded
  in the repository. Set a date to override it for all selected tickers.
- Leave `end_date` blank to use today's date in Vietnam.
- `boards=G1` collects regular-lot matched trades. Set `ALL` to request all
  six DNSE boards (G1, G4, T1, T3, T4, T6). Board data stays partitioned.
- Keep `request_pause` at or above 0.4 seconds unless DNSE confirms a different
  request budget for the key. DNSE also publishes a daily quota of 100,000
  historical-trades requests per key; selecting `ALL` multiplies calls across
  six boards and may require multiple workflow runs to complete.

The workflow runs one ticker at a time, resumes completed dates, retries
transient request failures, and commits successful raw daily files plus the
coverage manifest to the matching ticker directory. Any unresolved date/board
errors make that ticker's job fail visibly while preserving successful files
and the manifest; re-run the workflow to retry those errors. The workflow is
manual-only so editing downloader code cannot unexpectedly start a large
historical backfill.

### Output and coverage

For example, MBB files are written as:

```
MBB/
  data/raw/dnse/trades/board=G1/year=2026/MBB_2026-01-05.jsonl.gz
  metadata/dnse_tick_coverage.csv
```

Each gzip JSONL line is an original DNSE trade record. The coverage manifest
records date, symbol, board, status, record/page counts, file path, SHA-256,
first/last timestamps, retrieval time, and errors. Status values:
- `OK`: DNSE returned trade records and the daily file was saved.
- `EMPTY`: the API request succeeded but returned no trades for that date/board.
- `ERROR`: the date/board could not be verified; a later workflow run retries it.
- `EXISTING`: an existing daily file was validated and adopted into the manifest.

The requested date range is not a promise of available history. DNSE's
historical-trades endpoint accepts at most one calendar day per request and
uses `nextPageToken` for pagination. DNSE publishes limits of 10,000 historical-
trades requests per hour and 100,000 per day per key. Published documentation
also does not promise that every account can retrieve every date since a stock's listing. Use the
manifest to establish the actual oldest/latest returned records and gaps.
Do not interpret EMPTY as proof that DNSE retains all dates, and do not fill
missing ticks with OHLCV bars, interpolated values, or synthetic trades.

This workflow covers the 15 stock symbols in this repository, not every
Vietnam-listed security. Confirm DNSE's data-use and redistribution terms
before making any raw-data repository public.

## HPG tick data

The `HPG/` directory also contains a dedicated HPG ingestion contract and
collector. Its separate workflow is
[`HPG DNSE tick backfill`](.github/workflows/hpg-tick-backfill.yml). It uses
the legacy Actions secret `DNSE_API_SECRET_KEY` and publishes an artifact.

## SAB tick data

The `SAB/` directory contains a DNSE historical matched-trade collector,
source catalogue, and a manual workflow. Its requested date range begins on
SAB's first HOSE trading date (2016-12-06), subject to DNSE retention and
account entitlement. That dedicated workflow publishes an artifact.

## LPB tick data

The `LPB/` directory contains a DNSE matched-trade downloader, source
catalogue, and a manual historical backfill workflow. Its requested history
begins on LPB's first trading day (2017-10-05), subject to actual DNSE
availability. That dedicated workflow publishes raw partitions and a coverage
manifest as an artifact.

## GVR tick data

The `GVR/` directory contains the ticker metadata and uses the shared
multi-stock DNSE downloader. Its requested history begins on GVR's first HOSE
trading day (2020-03-17), subject to actual DNSE retention and account
entitlement.
