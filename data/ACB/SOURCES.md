# ACB data source audit

Audit date: 2026-12-15

## Findings

| Source | What was verified | Can it supply historical ACB ticks? | Decision |
|---|---|---:|---|
| DNSE Historical Trades REST | Official endpoint `GET /price/ACB/trades`; `boardId=G1`; each request spans at most one day; response includes trade time to milliseconds and `nextPageToken`. | Potentially, subject to account entitlement and server-side retention. Multi-year retention is not documented. | Primary source; downloader included. |
| DNSE Historical OHLC | Official endpoint supports ACB stock candles at resolutions 1, 3, 5, 15, 30, 1H, 1D, 1W. | No. OHLC is aggregated, not trade-level ticks. | Future fallback dataset, stored separately. |
| DNSE Historical Quotes | Official historical bid/ask endpoint exists. | Potentially historical order-book snapshots; actual depth and retention need account/API verification. | Not downloaded; do not confuse with trades. |
| GitHub: `lehuan5062/HUANREAL-Vietnamese-Stock-Data` | Public code repository includes a VN stock data fetcher and lists ACB in its ticker universe. No verified ACB tick dump was found in the indexed files. | No verified tick archive. | Treat as a possible OHLC acquisition tool, not a tick dataset. |
| GitHub: `phuoctrn/Forecasting-Stock-Return-with-ARIMA` | A notebook references a local file named `ACB Historical Data.csv`, but the file itself was not found as a downloadable repository asset. | No. | Not ingested. |
| Hugging Face search | No verifiable public Vietnam/ACB tick dataset surfaced in the search results. | No verified archive. | Not ingested. |

## Important source links

- DNSE trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE OHLC: https://developers.dnse.com.vn/docs/dnse/get-ohlc-history/
- DNSE quotes: https://developers.dnse.com.vn/docs/dnse/get-quotes/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- DNSE SDK signing implementation: https://github.com/dnse-tech/openapi-sdk/blob/main/python/dnse/api/common.py
- Candidate VN stock data fetcher: https://github.com/lehuan5062/HUANREAL-Vietnamese-Stock-Data
- Candidate ACB historical-price project (referenced local CSV not present): https://github.com/phuoctrn/Forecasting-Stock-Return-with-ARIMA

## Why there are no raw data files yet

The API credentials provided in the chat were redacted (prefixes/placeholders only), not usable full credentials. The public docs also do not state the oldest retained tick date. Therefore no historical trade rows have been fetched or committed, and no missing years have been fabricated. Run the included downloader with valid credentials to discover the actual available date range. Keep the manifest so empty dates and API failures are auditable.
