# ACB data source audit

Audit date: 2026-12-15

## Findings

| Source | What was verified | Can it supply historical ACB ticks? | Decision |
|---|---|---:|---|
| DNSE Historical Trades REST | Official `GET /price/:symbol/trades`; `boardId=G1`; one-day maximum query window; `nextPageToken` continuation; millisecond timestamps in GMT+7. The endpoint documents `X-Aux-Date`. | Potentially, subject to account entitlement and server-side retention. Multi-year retention is not documented. | Primary source; resumable downloader and manual GitHub Actions workflow are committed. |
| DNSE Historical OHLC | Official historical OHLC endpoint supports stock candles. | No. OHLC is aggregated, not trade-level ticks. | Keep separate from trades. |
| DNSE Historical Quotes | Official historical bid/ask endpoint exists. | Potentially historical quote snapshots; actual depth and retention need account/API verification. | Not downloaded; do not confuse with trades. |
| GitHub: `lehuan5062/HUANREAL-Vietnamese-Stock-Data` | Public code includes a VN stock data fetcher and lists ACB in its ticker universe. No verified ACB tick dump was found in indexed files. | No verified tick archive. | Possible OHLC acquisition tool, not a tick dataset. |
| GitHub: `phuoctrn/Forecasting-Stock-Return-with-ARIMA` | A notebook references a local file named `ACB Historical Data.csv`, but the file itself was not found as a downloadable repository asset. | No. | Not ingested. |
| Hugging Face search | No verifiable public Vietnam/ACB tick dataset surfaced. | No verified archive. | Not ingested. |

## Implementation corrections

- The DNSE trades endpoint documents `X-Aux-Date`; the downloader now uses it by default and signs that exact header value.
- DNSE's official Python SDK passes the pagination cursor as query parameter `nextPageToken`; the downloader now does the same.
- The manifest tracks each date's status. Successful and empty dates are skipped on subsequent runs; failed dates are retried.
- GitHub Actions reads `DNSE_API_KEY` and `DNSE_API_SECRET` from repository secrets and commits only the downloaded files and manifest.

## Important source links

- DNSE trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- DNSE Python SDK: https://github.com/dnse-tech/openapi-sdk
- DNSE OHLC: https://developers.dnse.com.vn/docs/dnse/get-ohlc-history/
- DNSE quotes: https://developers.dnse.com.vn/docs/dnse/get-quotes/
- Candidate VN stock data fetcher: https://github.com/lehuan5062/HUANREAL-Vietnamese-Stock-Data
- Candidate ACB historical-price project: https://github.com/phuoctrn/Forecasting-Stock-Return-with-ARIMA

## Why there are no raw data files yet

The user previously supplied DNSE credentials in chat, but the exact credential values are not available to this execution context as usable secret inputs. Therefore no authenticated trade request has been made and no raw trade rows have been fetched or committed in this run. The GitHub Actions workflow is ready to consume repository secrets named `DNSE_API_KEY` and `DNSE_API_SECRET`. The actual oldest available date can only be established by querying DNSE and checking its returned records; the public documentation does not state a multi-year retention guarantee.

Never put API credentials in source files, commit history, issue comments, or public README files.
