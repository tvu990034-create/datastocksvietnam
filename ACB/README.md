# ACB historical market data

This folder is organized by data year. **No historical tick files are included until a provider has actually returned them**; do not treat an empty directory or a generated file as market observations.

## Data layout

```
ACB/
  README.md
  sources/
    catalog.md
  scripts/
    download_dnse_ticks.py
  data/
    raw/dnse/trades/year=YYYY/ACB_YYYY-MM-DD.jsonl
    raw/dnse/ohlc/year=YYYY/ACB_YYYY-MM-DD.json
    processed/
  metadata/
    coverage.csv
```

## Download DNSE trade ticks

DNSE documents `GET /price/{symbol}/trades`. The query window must not exceed one day; responses can contain `nextPageToken`. Each record may include timestamp (milliseconds in the documented formatted `time` field), matched price, quantity and aggressor side. This is actual matched-trade data, not quote/order-book depth.

1. Install Python 3.10+ and the official SDK: `pip install dnse-sdk-openapi`.
2. Set credentials locally (never commit them):
   - `DNSE_API_KEY`
   - `DNSE_API_SECRET`
3. Run:
   `python ACB/scripts/download_dnse_ticks.py --start 2006-11-21 --end 2026-12-15`

The script checks each calendar day independently, records unavailable/error days in a manifest, paginates, deduplicates, and writes year-partitioned JSONL files. A provider may reject old dates or have limited retention. **The requested date range is an attempt range, not a claim that data exists for every year.** Review `metadata/coverage.csv` after running.

## Data quality rules

- Keep provider payloads raw; never synthesize trades to fill gaps.
- Keep trade prints separate from OHLC bars, quotes and order-book snapshots.
- Preserve source, symbol, board, retrieval date and original provider fields.
- Treat `UNSPECIFIED` side as unknown, not as buy or sell.
- Check duplicates, timestamp ordering, empty sessions and coverage before research.
- Adjusted and unadjusted prices must not be mixed silently.

See [sources/catalog.md](sources/catalog.md) for known sources and limitations.
