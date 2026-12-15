# MSN source catalogue

## Listing and history start

| Event | Date | Evidence |
|---|---|---|
| MSN first trading day on HOSE | 2009-11-05 | Masan Group company history / HOSE listing information |

Sources:
- Masan Group company history: https://www.masangroup.com/about-us/masan-history/
- HOSE / VSDC issuer and security records: https://www.hsx.vn/

## Primary tick source

DNSE OpenAPI:
- Historical matched trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- Authentication/signing: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Official Python SDK: https://github.com/dnse-tech/openapi-sdk
- Endpoint: `GET /price/MSN/trades`
- The API supports `boardId`, `from`, `to`, `limit`, and `nextPageToken`. Requests are made one Vietnam calendar day at a time and every pagination page is followed.
- A maximum one-day request interval is a query constraint, not a promise that years of history remain available. Coverage must be measured from actual provider responses.

## Public GitHub, Hugging Face, and alternative sources checked

The searches did not identify a provenance-verifiable, free multi-year raw MSN matched-trade archive. The following results are useful but are **not** raw historical tick archives:

- `ternlabs/vn-market-data` on GitHub describes a current-session trade tape, not years of historical executions: https://github.com/ternlabs/vn-market-data
- `datnkhptit/vn-stock-ohlcv` on Hugging Face is a gated Vietnam **OHLCV** dataset, not a matched-trade tick dataset: https://huggingface.co/datasets/datnkhptit/vn-stock-ohlcv
- DataCedar's MSN page describes daily bars and minute bars from its own collection start, with full history requiring a paid tier. These are bars, not individual exchange executions: https://datacedar.com/vi/markets/hose/msn

A public research note mentions a Simplize tick-history endpoint, but also reports restrictive provider terms for dataset creation / reuse. It was not added to the collector, and no Simplize records are copied into this repository:
- Research note: https://github.com/hungson175/vnfin/blob/main/docs/research/2026-06-18-vn-historical-price-scraping-sources.md

Daily OHLCV, minute bars, quotes, and order-book snapshots are distinct from individual matched executions. They must not be substituted for tick records or mixed into the raw DNSE trade partitions.

## Provenance and licensing

The repository collector stores only raw records actually returned by DNSE, with a per-date coverage manifest. The repository being private does not establish redistribution rights. Confirm DNSE's and the exchanges' applicable terms before sharing or republishing raw market data.
