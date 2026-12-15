# HDB data-source catalogue

Research checked: 2026-12-15.

## Sources checked

| Source | Data type | What is verified | Limitation / decision |
|---|---|---|---|
| DNSE OpenAPI — historical trades | Matched execution prints | Official `GET /price/{symbol}/trades`; HDB can be requested by symbol; board selection and `nextPageToken` pagination are documented; each from/to interval is at most one day. | Primary acquisition route. Public docs do not state the oldest retained HDB date; test recent and oldest dates and record the actual boundary. |
| DNSE official Python SDK | API client | Official SDK repository provides the client used by this collector. | Software only; not a prebuilt HDB archive. |
| Hugging Face: datnkhptit/vn-stock-ohlcv | Daily OHLCV and financial statements | Dataset card describes HOSE daily price data spanning 2014-01-02 to 2026-11-30 across 473 historical VNAllshare constituents. The dataset is gated and its license is listed as `other`. | **Not tick data.** It may be useful as a separately licensed daily-price source, but gated access and inclusion of the required HDB file must be checked before use. |
| GitHub: Nhaphuong05/vn30 | Daily bars | Repository describes per-symbol CSVs for 31 VN30 constituents over 2025-04-29 to 2026-04-29 (248 trading sessions); HDB is listed among the constituent symbols. | **Daily only**, about one year, not transaction ticks. Not ingested into this folder. |
| GitHub: ternlabs/vn-market-data | Current market data and trade tape | Documentation exposes `get_trade_tape(symbol)` as today's matched prints with initiating side from KBS. | A current-session tape interface, not a multi-year historical tick archive. |
| DataCedar HDB page | Daily and minute bars | HDB (HOSE) page describes daily bars and minute bars captured from a recent collection start; minute bars are not individual matched transactions. | Not tick-by-tick and not a source for a multi-year execution tape. Key/plan limitations apply. |
| CafeF HDB history page | Session-level history/statistics | HDB historical trading and session statistic page exists. | Not verified as a downloadable raw execution-by-execution archive. |
| Other GitHub/Hugging Face search results | Wrappers, ticker metadata, OHLCV | Results include API wrappers and symbol/price datasets. | No verified public multi-year HDB raw matched-trade archive found in this search pass. Do not infer tick coverage from a ticker appearing in a dataset. |

## Official and source references

- DNSE historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Official DNSE Python SDK: https://github.com/dnse-tech/openapi-sdk
- HDB first HOSE trading day (05 January 2018): https://baochinhphu.vn/co-phieu-hdbank-chao-san-hose-voi-gia-33000-dong-102232958.htm
- Hugging Face daily OHLCV dataset: https://huggingface.co/datasets/datnkhptit/vn-stock-ohlcv
- GitHub VN30 daily data: https://github.com/Nhaphuong05/vn30
- GitHub Vietnamese market-data wrapper: https://github.com/ternlabs/vn-market-data
- DataCedar HDB price page: https://datacedar.com/markets/hose/hdb
- CafeF HDB history: https://cafef.vn/du-lieu/lich-su-giao-dich-%24hdb-2.chn

## Interpretation

1. A tick record in this folder means one matched transaction returned by DNSE.
2. Daily OHLCV and minute OHLC bars are separate data products and must not be relabelled as ticks.
3. DNSE's documented one-day request window and pagination are implemented in the collector. Historical retention is not guaranteed by the public docs.
4. The manifest is the authority for retrieved coverage. The requested start date is not evidence that historical rows exist.
5. G1 is the regular-lot tape. Preserve G4 and negotiated boards separately if collected.
