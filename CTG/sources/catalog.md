# CTG data-source catalogue

Research checked: 2026-12-15.

## Sources with verified relevance

| Source | Content | Relevance to CTG ticks | Status |
|---|---|---|---|
| DNSE OpenAPI — historical trades | GET /price/{symbol}/trades; timestamp range, board selection, pagination, match price/quantity/side/time | Official direct matched-trade endpoint. CTG is a HOSE stock symbol and can be passed as CTG. | Best acquisition path. Retention for old dates is not specified in the public documentation; confirm empirically. |
| DNSE OpenAPI Python SDK | Official API client; authentication/signing and market-data methods including get_trades | Enables authenticated read-only collection without hard-coding the signing procedure. | Used by CTG/download_ticks.py. |
| Hugging Face: haidt/vietnam-stock | 1,568 rows, stock_code and company_name | CTG appears as VietinBank. | Symbol metadata only; not ticks, OHLCV or historical prices. |
| Hugging Face: kjhq/Vietnam-Stock-Symbols-and-Metadata | CSV with name, ticker, market and sector; CC0 | A ticker metadata reference. | Not transaction-level data. |
| GitHub: DNSE-Auto-Bot and other DNSE wrappers | SDK examples, websocket samples and API integration code | Useful for cross-checking request shapes and fields. | Software/examples, not a public multi-year CTG tick archive. |
| GitHub: vnstock-java-kbs | KBS wrapper documentation with an intraday trade-history endpoint example for VNM | Alternate broker/API lead. | Does not prove that CTG history is available over many years; do not ingest as CTG data without testing access, date range and terms. |

## Official references

- DNSE historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE market-data index: https://developers.dnse.com.vn/docs/dnse/market-data/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- DNSE official Python SDK: https://github.com/dnse-tech/openapi-sdk
- Hugging Face metadata dataset: https://huggingface.co/datasets/haidt/vietnam-stock
- Hugging Face ticker catalogue: https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata
- GitHub KBS API wrapper: https://github.com/anhtri04/vnstock-java-kbs

## Interpretation and limitations

1. The DNSE trade endpoint returns matched transactions. It is not a complete event-by-event order-book feed.
2. The DNSE documentation limits each from/to request to a maximum one-day window and exposes nextPageToken; the collector enforces both.
3. Public documentation does not state a full-history retention guarantee. A 200 response with zero rows is recorded as EMPTY; an API error is recorded as ERROR. Neither is silently converted into fabricated data.
4. A full tick history means actual per-trade records with timestamps. Daily OHLCV, minute candles, aggregate volume profiles, symbol metadata, and generated sample records must remain separate.
5. Trade boards are kept separate. G1 is the regular-lot tape; G4 and T1/T3/T4/T6 are not silently merged with it.
6. The actual CTG archive coverage is defined by successful rows and the earliest successful date in metadata/coverage.csv, not by the requested start/end parameters.
