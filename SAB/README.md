# SAB — SABECO HOSE matched-trade data

## Status

- Raw tick files in this initial commit: **none**.
- Primary provider: DNSE OpenAPI historical matched trades.
- Symbol: `SAB`; market: HOSE.
- First trading date: **2016-12-06**.
- Requested history: 2016-12-06 through 2026-12-15 (inclusive), subject to provider retention and account entitlement.
- Default board: `G1` (regular-lot matching).

This folder deliberately contains the downloader and data contract, not fabricated observations. A successful multi-year backfill has not yet been run.

## What counts as tick data

The collector stores individual matched-trade records returned by DNSE. Each response may include:

`marketId, boardId, isin, symbol, matchPrice, matchQtty, side, avgPrice, totalVolumeTraded, grossTradeAmount, highestPrice, lowestPrice, openPrice, time`

The provider's `time` field is formatted as Vietnam time (GMT+7). The `side` field is preserved as `BUY`, `SELL`, or `UNSPECIFIED`; do not infer a direction for unspecified trades.

This is not OHLCV, minute bars, Level-2 quotes, or order-book depth.

## Primary source: DNSE OpenAPI

- Endpoint: `GET https://openapi.dnse.com.vn/price/SAB/trades`
- Query: `boardId`, `from`, `to`, `limit`, and `nextPageToken`
- The documented maximum request interval is one day. The collector therefore queries one Vietnam calendar date at a time and follows all pages.
- DNSE's public docs do **not** promise the historical retention horizon for every symbol/account. Older dates may return empty data or an API error. Coverage must be measured from the manifest, not assumed from the requested date range.

Official docs:
- Historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- Authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Official SDK: https://github.com/dnse-tech/openapi-sdk

## Credentials

Do not put API keys or secrets into source files, notebooks, README files, commits, or chat. Set these as environment variables locally or as repository Actions secrets:

- `DNSE_API_KEY`
- `DNSE_API_SECRET`

The collector implements the documented HMAC-SHA256 request signature with a fresh UTC Date value and nonce per request. It defaults to `X-Aux-Date`, as shown by the current historical-trades endpoint documentation. API version defaults to `2026-07-23` and can be overridden with `DNSE_API_VERSION`.

The credentials in the request that initiated this setup were presented only as prefixes, so they were not used. Rotate/revoke any key that was exposed in chat, then store the replacement only in GitHub Actions secrets or a local environment.

## Run locally

Python 3.10+:

```powershell
python -m pip install -r SAB/requirements.txt

$env:DNSE_API_KEY = "YOUR_ROTATED_KEY"
$env:DNSE_API_SECRET = "YOUR_ROTATED_SECRET"

# Verify recent access first.
python SAB/collect_dnse_ticks.py --start 2026-12-14 --end 2026-12-15 --board G1

# Check historical retention using a known older session before a large run.
python SAB/collect_dnse_ticks.py --start 2018-01-02 --end 2018-01-02 --board G1

# Then request the listed history.
python SAB/collect_dnse_ticks.py --start 2016-12-06 --end 2026-12-15 --board G1
```

For Linux/macOS, use `export DNSE_API_KEY=...` and `export DNSE_API_SECRET=...` instead of PowerShell environment syntax.

Supported boards: `G1`, `G4`, `T1`, `T3`, `T4`, `T6`. Each board is stored separately; do not mix regular, odd-lot, and negotiated prints without explicitly deciding that this is appropriate for the research task.

Existing daily files are skipped unless `--overwrite` is specified. The manifest records successful non-empty dates, empty responses, per-date row/page counts, retrieval times, and SHA-256 checksums.

## Output layout

```text
SAB/
  collect_dnse_ticks.py
  requirements.txt
  sources/catalog.md
  data/
    README.md
    manifest.csv
    ticks/
      G1/
        2016/
          SAB_2016-12-06.jsonl.gz
        2017/
          ...
```

Files are partitioned by board and year, and each trading day is a separate compressed JSONL file. Weekends are skipped by default; exchange holidays may return no trades.

## GitHub Actions

Run **Actions → SAB tick data download → Run workflow** after adding the rotated credentials under repository Settings → Secrets and variables → Actions:

- `DNSE_API_KEY`
- `DNSE_API_SECRET`

The workflow publishes the downloaded data as a downloadable artifact. It does not commit raw execution data into Git history. Confirm DNSE's applicable data-use/redistribution terms before publishing raw trades to this repository.

## Other sources checked

- FinLens documents tick-by-tick matched-trade data from 2022. It supports one symbol and one session per `ticks()` call and requires separate FinLens API access. See [FinLens SDK docs](https://docs.finlens.vn/python-sdk) and [package notes](https://pypi.org/project/finlens/).
- Hugging Face [Vietnam Stock OHLCV](https://huggingface.co/datasets/datnkhptit/vn-stock-ohlcv) describes daily HOSE prices from 2014 onwards for a large listed-share universe. It is gated and is **OHLCV, not tick data**.
- No verified open multi-year SAB matched-trade archive was located in the GitHub/Hugging Face searches performed for this setup.

See [sources/catalog.md](sources/catalog.md) for the source inventory and limitations.
