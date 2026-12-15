# FPT — HOSE matched-trade data

## Current status

This folder contains a DNSE historical-trades collector and its data contract. **No FPT tick records have been downloaded or committed yet.** The DNSE credentials previously pasted into chat must be revoked and replaced before running the collector.

A tick here means an individual matched-trade record returned by DNSE, not a 1-minute candle or daily OHLCV bar.

## Primary source: DNSE OpenAPI

Endpoint:

- GET https://openapi.dnse.com.vn/price/FPT/trades
- Board: G1 by default (regular lot matching)
- Query: `from`, `to` Unix timestamps, `limit`, and `nextPageToken`
- The documented maximum time span per request is one day. The collector therefore requests one Vietnam calendar day at a time and follows every page token.
- Response records include symbol, board, matched price, matched quantity, aggressor side, and trade time.

Official documentation:

- Historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- Authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Official SDK: https://github.com/dnse-tech/openapi-sdk

The API documentation does **not** establish how many years of historical ticks are retained for every account. Do not assume that a multi-year backfill is available until a recent date and an old date have both been tested successfully.

## Credentials

Never put credentials in this repository, source files, notebooks, issue comments, or commit history. Set them as local environment variables:

- `DNSE_API_KEY`
- `DNSE_API_SECRET`

The collector uses the documented HMAC-SHA256 signing scheme. It creates a fresh UTC Date header and nonce for every request. The current DNSE historical-trades documentation requires `X-Aux-Date`, which the collector uses by default. Override with `DATE_HEADER=Date` only if DNSE confirms your environment uses the alternate header. API version defaults to `2026-07-23` and can be overridden with `DNSE_API_VERSION`.

## Run

Python 3.10+ is recommended.

```powershell
python -m pip install -r FPT/requirements.txt

$env:DNSE_API_KEY = "YOUR_ROTATED_KEY"
$env:DNSE_API_SECRET = "YOUR_ROTATED_SECRET"

# First test one recent trading day.
python FPT/collect_dnse_ticks.py --start 2026-12-14 --end 2026-12-14 --board G1

# Then test one older date before attempting a large backfill.
python FPT/collect_dnse_ticks.py --start 2020-01-02 --end 2020-01-02 --board G1

# Only after verifying historical access, run the desired range.
python FPT/collect_dnse_ticks.py --start 2010-01-01 --end 2026-12-15 --board G1
```

The date range is inclusive. Weekends are skipped unless `--include-weekends` is supplied. Exchange holidays may still return no trades. Existing daily files are skipped; use `--overwrite` to retrieve them again.

Supported board IDs: G1, G4, T1, T3, T4, T6. Each board is stored separately; do not merge negotiated and regular-board prints without explicitly deciding that this is appropriate for the research task.

## Output layout

```text
FPT/
  data/
    manifest.csv
    ticks/
      G1/
        2026/
          FPT_2026-12-14.jsonl.gz
```

Each compressed JSONL file contains the raw trade objects in API response order. The manifest records the date, board, row/page counts, relative file path, retrieval time, status, and SHA-256 checksum. The API's `time` field is Vietnam time (GMT+7).

## GitHub Actions download (no credentials in chat)

The manual workflow `.github/workflows/fpt-tick-download.yml` can download a date range and attach the resulting compressed daily files as a short-lived workflow artifact. Before running it, add two repository Actions secrets under Settings → Secrets and variables → Actions:

- `DNSE_API_KEY`
- `DNSE_API_SECRET`

Use newly rotated credentials. The workflow does not print them or commit the downloaded records to the public repository. Download the artifact from the completed workflow run. Only commit raw tick files after confirming DNSE redistribution rights.

## Public datasets found during source search

- Hugging Face `datnkhptit/vn-stock-ohlcv`: FPT is included in a historical HOSE OHLCV collection starting in 2014, but it is **daily price data, not ticks**. The dataset is gated and lists its license as `other`; access conditions must be reviewed before use or redistribution: https://huggingface.co/datasets/datnkhptit/vn-stock-ohlcv
- F-Fin Data Portal: publishes FPT company data and EOD/H4/D1/W1 candles, not historical matched-trade ticks: https://data.thebulltrust.com/

These sources are not substituted for tick records.

## Redistribution and large files

The repository is public. Before committing DNSE downloads, confirm that the applicable DNSE service terms permit public redistribution of the returned market data. Keep files local until that is verified. Multi-year tick data can be large; use Git LFS or an approved data store rather than ordinary Git blobs if redistribution is permitted.

## Quality checks

For each retrieval, verify:

1. HTTP success and complete pagination (the collector stops on an API error or repeated page token).
2. Symbol is FPT and board ID matches the requested board.
3. Trade timestamps are parseable and fall on the requested Vietnam date.
4. No pages are silently truncated; compare row/page counts and retain the manifest.
5. The earliest available date is established empirically, not inferred from daily OHLCV coverage.


## Alternate provider found

FinLens documents FPT tick-by-tick data from 2022 and exposes `client.intraday.stock.ticks("FPT", date="YYYY-MM-DD")` (one symbol and one session per call). It requires a separate FinLens API key; the repository does not contain one. Provider documentation: https://pypi.org/project/finlens/ and https://docs.finlens.vn/python-sdk/cai-dat. Do not confuse this with daily OHLCV.