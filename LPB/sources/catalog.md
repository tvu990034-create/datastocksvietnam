# LPB data-source catalogue

Research checked: 2026-12-15.

## Instrument and expected history

- Symbol: `LPB` (LPBank).
- Earliest requested date: **2017-10-05**, the first trading day stated in the LPB listing reference.
- The downloader preserves DNSE's returned `marketId` and `boardId`; it does not relabel records or assume the same market across the entire history.
- The requested date range is not a claim of actual provider coverage. The verified range must come from `data/coverage.csv` after a successful backfill.

## Sources checked

| Source | Data type | What is available / documented | Decision |
|---|---|---|---|
| DNSE OpenAPI | Historical matched executions | `GET /price/LPB/trades`; supports `boardId`, `from`, `to`, `limit`, and `nextPageToken`. The maximum query interval is one day. Response fields include `time`, `matchPrice`, `matchQtty`, `side`, `marketId`, and `boardId`. | Primary source. DNSE's public endpoint documentation does not state a guaranteed retention horizon. Query old dates and record the result; do not assume history exists back to 2017. |
| DNSE official Python SDK | API client | Implements authenticated requests and the `get_trades` method; it is code for retrieving data, not a bundled historical archive. | Used by the LPB collector. |
| FinLens | Intraday matched ticks | Documentation describes `client.intraday.stock.ticks(symbol, date=...)`, with tick data available from 2022. Each call is for one symbol and one session. Requires a separate FinLens API key. | Possible independent fallback from 2022 onward, but not downloaded because no FinLens entitlement/key was provided. |
| GitHub public repositories | Code / sample data | The official DNSE SDK is public. The `ternlabs/vn-market-data` package documents a current-session trade-tape method, not a multi-year LPB archive. Searches did not identify a verifiable public LPB matched-execution archive. | No third-party rows imported. |
| Hugging Face | Historical stock data | The located `datnkhptit/vn-stock-ohlcv` dataset describes daily OHLCV and related financial data; it is gated and has an `other` license. It is not an LPB transaction-level tape. No public LPB tick dataset was identified in the searches performed. | Not tick data; do not mix it into the raw trade files. |
| CafeF | Historical daily prices / daily trading statistics | LPB history pages show daily price and volume information; exports are limited to a one-year interval. No individual execution timestamps are provided in that history view. | Useful only as a daily cross-check, not a tick source. |
| SSI FastConnect | Intraday OHLC | The documented IntradayOhlc interface returns aggregated OHLCV observations at a configured resolution; current FAQ describes intraday candle history as a recent window. This is not an individual matched-trade stream. | Not used as a substitute for ticks. |

## Data contract and collection policy

- Treat one DNSE trade object as one provider-reported matched execution.
- Keep each board separate: `G1` (regular lot), `G4` (odd lot), `T1`, `T3`, `T4`, and `T6` (negotiated/odd-lot negotiated boards).
- Preserve provider values, including `side=UNSPECIFIED`; do not infer an aggressor direction.
- The endpoint's one-day interval limit is a query constraint, not a historical-retention promise. Follow every `nextPageToken`.
- The manifest differentiates `ok`, `empty`, and `error`. A failed request must never be counted as a day with zero trades.
- Do not fill gaps with daily OHLCV, minute bars, interpolated records, or synthetic ticks.
- Raw DNSE data is ignored by Git and exported through a workflow artifact. Confirm DNSE's data-use and redistribution terms before placing raw trade records into a distributable repository.

## References

- DNSE historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Official DNSE SDK: https://github.com/dnse-tech/openapi-sdk
- FinLens intraday ticks: https://docs.finlens.vn/python-sdk
- GitHub Vietnam market-data package: https://github.com/ternlabs/vn-market-data
- Hugging Face Vietnam stock OHLCV: https://huggingface.co/datasets/datnkhptit/vn-stock-ohlcv
- CafeF LPB daily history: https://cafef.vn/du-lieu/lich-su-giao-dich-lpb-1.chn
- SSI FastConnect API: https://guide.ssi.com.vn/ssi-products/tieng-viet/fastconnect-data/danh-sach-cac-api
- LPB first trading day: https://nhandan.vn/co-phieu-lpb-chinh-thuc-len-san-upcom-post305667.html
