# MWG data-source audit

Audit date: 2026-12-15

| Source | Verification | Assessment |
|---|---|---|
| DNSE historical trades | Official `GET /price/:symbol/trades`; one-day maximum request interval; board filter and `nextPageToken` pagination; HMAC signature required. | Primary source. Retention since 2014 is not documented and must be tested with credentials. |
| DNSE OHLC history | Separate historical candle endpoint. | Not tick data; do not mix into trade tape. |
| DNSE market-data WebSocket | Realtime executions/quotes and candle channels. | Useful for collecting new ticks going forward, not a substitute for historical backfill. |
| GitHub | Targeted searches found client code and market-data tooling but no verified multi-year raw MWG tick archive. | No data imported. |
| Hugging Face | Public Vietnam ticker metadata dataset found; it contains company/ticker metadata, not execution records. | No tick data available there from the located dataset. |
| CafeF | Daily historical trading data for MWG. | Daily data, not tick-by-tick historical prints. |
| ternlabs/vn-market-data | Vietnamese stock market OHLCV / board utility; project states that historical intraday/tick data is out of scope. | Not a tick source. |

## No-data status at repository initialization

No authenticated request was run while creating this directory because no complete DNSE credentials were supplied to the runtime. Accordingly, no raw ticks or date coverage are claimed. `trades/` contains only a placeholder until an authenticated run succeeds.

## API contract

- Endpoint: `GET https://openapi.dnse.com.vn/price/MWG/trades`
- Query: `boardId`, `from`, `to`, `limit`, optional `nextPageToken`.
- A query interval must not exceed one day.
- The response contains `trades` and optionally `nextPageToken`.
- Execution fields include `time`, `symbol`, `marketId`, `boardId`, `matchPrice`, `matchQtty` and `side`.
- API authentication uses HMAC-SHA256. The endpoint page specifies `X-Aux-Date`; the date-header name is configurable via `DNSE_DATE_HEADER` if DNSE changes the configuration.

## References

- https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- https://developers.dnse.com.vn/docs/guide/intro/authentication/
- https://developers.dnse.com.vn/docs/guide/market-data/connect/
- https://developers.dnse.com.vn/docs/dnse/get-ohlc-history/
- https://github.com/ternlabs/vn-market-data
- https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata
- https://cafef.vn/du-lieu/lich-su-giao-dich/hose/mwg-1.chn
