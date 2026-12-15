# HPG tick data

## Status

- Raw tick files: **not yet downloaded**.
- Primary source: DNSE OpenAPI historical matched trades.
- Symbol: `HPG`; market: `STO` (HOSE); board: `G1` (round lot).
- Requested granularity: individual matched-trade records, not OHLCV candles.
- Historical coverage: **not yet established**. DNSE documents a maximum one-day time window per request and pagination via
  `nextPageToken`, but its public endpoint documentation does not promise how
  many past years are retained for each account. See the [official trade-history
  endpoint](https://developers.dnse.com.vn/docs/dnse/get-history-trades/).

## Layout after a successful backfill

```text
HPG/
  README.md
  manifest.json
  2007/
    HPG_2007-11-15.csv.gz
    ...
  2008/
    ...
  ...
```

A file is written only when DNSE returns matched trades for that date. The
manifest records dates with data, dates with an empty response, row counts,
pagination counts, and the observed first/last trade times. Weekends and market
holidays can therefore legitimately have no CSV file.

## Fields

The collector preserves the DNSE trade response fields:

`marketId, boardId, isin, symbol, matchPrice, matchQtty, side, avgPrice,
totalVolumeTraded, grossTradeAmount, highestPrice, lowestPrice, openPrice, time`

Each output row also includes `trade_date` and `source`. Time values are
preserved in the format returned by DNSE (Vietnam time, GMT+7). The collector does not deduplicate on timestamp/price/quantity/side, because two distinct prints can legitimately share those values. The collector
does not deduplicate on timestamp/price/quantity/side, because two distinct
prints can legitimately share those values.

## Run locally

Install dependencies and set credentials in environment variables (never
commit them):

```bash
python -m pip install -r requirements.txt
export DNSE_API_KEY="..."
export DNSE_API_SECRET_KEY="..."
python scripts/download_hpg_ticks.py --start-date 2007-11-15 --end-date 2026-12-15
```

HPG first began trading on HOSE on 2007-11-15 ([company source](https://www.hoaphat.com.vn/tin-tuc/hoa-phat-nhan-bang-khen-cua-bo-tai-chinh.html)); the default backfill begins on that date. The collector stops after 20 failed dates by default to avoid traversing an unsupported historical range.

The collector resumes from existing daily files and completed dates recorded
in `manifest.json`. It requests each date separately and follows
`nextPageToken` until the server reports no next page. Authentication follows
DNSE's HMAC-SHA256 signing scheme using a fresh nonce and the `X-Aux-Date`
header required by the trade endpoint. See the [authentication guide](https://developers.dnse.com.vn/docs/guide/intro/authentication/)
and [API version policy](https://developers.dnse.com.vn/docs/guide/versioning/api/).

## GitHub Actions

Use Actions → HPG DNSE tick backfill → Run workflow. Add
`DNSE_API_KEY` and `DNSE_API_SECRET_KEY` under repository Settings → Secrets
and variables → Actions. Results are published as a downloadable workflow
artifact (90-day retention), not pushed into Git history, because multi-year
tick data can exceed practical Git repository size limits.

## Important limitations

A requested date range is not proof of data availability. The collector
records actual returned coverage; it does not synthesize missing trades or
replace tick data with candles. A successful empty response is recorded
separately from a failed request.
