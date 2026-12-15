# ACB market data

This directory stores ACB (Asia Commercial Bank, HOSE) market data, partitioned by year.

## Data policy

- `trades/`: DNSE trade prints (individual executions), not reconstructed bars.
- `ohlc/`: DNSE historical OHLC candles. These are aggregated bars and must never be labelled as tick data.
- `quotes/`: historical bid/ask snapshots, only when the provider endpoint and account entitlement return them.
- Files are partitioned as `data/ACB/<dataset>/<YYYY>/...` and sorted by exchange timestamp (Asia/Ho_Chi_Minh).
- Keep source payloads/raw extracts separate from normalized files. Never synthesize missing ticks or fill gaps with OHLC data.

## Acquisition status

The downloader and GitHub Actions workflow are configured. No historical ACB trade rows are committed yet; the repository must only contain records returned by DNSE.

DNSE's historical-trades endpoint accepts at most a one-day time range per request and supports continuation through `nextPageToken`. The downloader currently queries the regular-lot board `G1`. DNSE does not publicly promise multi-year retention, so the earliest date actually returned by the API will determine the available history.

## Download from GitHub Actions

1. In the repository, open **Settings → Secrets and variables → Actions**.
2. Add repository secrets named `DNSE_API_KEY` and `DNSE_API_SECRET` using the credentials from DNSE. They are passed to the runner as environment variables and are never written into the repository.
3. Open **Actions → Download ACB DNSE historical trades → Run workflow**.
4. Choose the date range. The default discovery range is `2006-01-01` through `2026-12-15`.
5. When the run completes, the workflow commits returned monthly gzip CSVs and the per-day manifest to `main`.

The workflow uses `workflow_dispatch`; it does not run automatically on every push.

## Run locally

```bash
python -m pip install -r data/ACB/requirements.txt
export DNSE_API_KEY='...'
export DNSE_API_SECRET='...'
python data/ACB/scripts/download_dnse_trades.py --start 2006-01-01 --end 2026-12-15
```

The trades endpoint documents `X-Aux-Date`; this is the downloader's default. Override only when DNSE confirms a different configured header:

```bash
export DNSE_DATE_HEADER='X-Aux-Date'
```

## Output

```
data/ACB/
  README.md
  requirements.txt
  scripts/
    download_dnse_trades.py
  trades/
    2006/
      ACB_trades_2006-01_G1.csv.gz
    ...
  logs/
    download_manifest.csv
```

Each monthly gzip CSV is sorted by provider timestamp and de-duplicated on the available trade identity fields. The manifest records date, symbol, board, row count, status, and errors. Completed dates are skipped on later runs; dates marked `error` are retried. Weekend dates are recorded as `non_trading_day`.

## Validation requirements

Before using the files for research, validate earliest/latest timestamps, trading-session gaps, duplicates, daily volume against an independent source, and whether each requested day was returned successfully. An `empty` day means the API returned no trades; it is not proof that the provider has no archive for other years.

## Sources

- [DNSE Historical Trades API](https://developers.dnse.com.vn/docs/dnse/get-history-trades/)
- [DNSE authentication and HMAC signature](https://developers.dnse.com.vn/docs/guide/intro/authentication/)
- [DNSE Python OpenAPI SDK](https://github.com/dnse-tech/openapi-sdk)

## Important limitations

1. A trade print contains executions, not the full order book.
2. Trade side may be `UNSPECIFIED`; do not infer aggressor side in that case.
3. This downloader currently requests board `G1` (regular lots). Odd-lot and negotiated boards are separate DNSE board IDs and are not included in these files.
4. A successful API response for one date does not establish complete historical coverage.
5. Historical depth and retention depend on DNSE API access and server-side availability.