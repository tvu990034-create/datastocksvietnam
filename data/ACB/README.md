# ACB market data

This directory stores ACB (Asia Commercial Bank, HOSE) market data, partitioned by year.

## Data policy

- `trades/`: exchange trade prints returned by DNSE Historical Trades API. These are tick-level executions, not reconstructed bars.
- `ohlc/`: DNSE historical OHLC candles. These are aggregated bars and must never be labelled as tick data.
- `quotes/`: historical bid/ask snapshots, only when the provider endpoint and account entitlement return them.
- Files are partitioned as `data/ACB/<dataset>/<YYYY>/...` and sorted by exchange timestamp (Asia/Ho_Chi_Minh).
- Keep source payloads/raw extracts separate from normalized files. Never synthesize missing ticks or fill gaps with OHLC data.

## Current acquisition status

No historical ACB tick file is included yet. DNSE's public documentation describes a historical-trades endpoint with a maximum one-day query window, pagination via `nextPageToken`, and timestamps with millisecond precision. The documentation does not promise multi-year retention. The credentials supplied in the conversation were redacted/partial, so authenticated downloads cannot be run from this repository action.

Use the downloader below on a machine with valid DNSE credentials. It starts at 2006-01-01 as a broad discovery window; the provider will determine actual available history. It records each day independently and writes only returned trades.

## Run

```bash
python -m pip install -r data/ACB/requirements.txt
export DNSE_API_KEY='...'
export DNSE_API_SECRET='...'
python data/ACB/scripts/download_dnse_trades.py --start 2006-01-01 --end 2026-12-15
```

Optional: set `DNSE_DATE_HEADER=X-Aux-Date` if required by the API version/account configuration. The default is `Date`.

## Output

```
data/ACB/
  README.md
  requirements.txt
  scripts/
    download_dnse_trades.py
  trades/
    2006/
      ACB_trades_2006-01.csv.gz
    ...
  logs/
    download_manifest.csv
```

Each monthly gzip CSV is sorted by `time`, de-duplicated on the provider trade fields, and includes the original provider columns. The manifest records queried date, row count, status, and error. Re-running is safe: completed month files are merged/deduplicated rather than blindly appended.

## Sources

- [DNSE Historical Trades API](https://developers.dnse.com.vn/docs/dnse/get-history-trades/)
- [DNSE authentication and HMAC signature](https://developers.dnse.com.vn/docs/guide/intro/authentication/)
- [DNSE Historical OHLC API](https://developers.dnse.com.vn/docs/dnse/get-ohlc-history/)
- [DNSE Market Data WebSocket](https://developers.dnse.com.vn/docs/guide/market-data/connect/)

## Important limitations

1. A trade print contains executions, not the full order book.
2. Trade side may be `UNSPECIFIED`; do not infer aggressor side in that case.
3. A successful API response for one date does not establish complete historical coverage.
4. Validate earliest/latest timestamps, trading-session gaps, duplicate rate, and daily volume against an independent source before using the data for research.
