# GVR data source catalog

Checked: 2026-12-15

## Primary source — DNSE OpenAPI

- API: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- Endpoint: `GET https://openapi.dnse.com.vn/price/GVR/trades`
- Collection: individual matched-trade records, queried per Vietnam calendar day, with pagination.
- Auth: DNSE API key + API secret; the official DNSE SDK signs requests.
- Boards implemented: G1, G4, T1, T3, T4, T6.
- Expected listing market: HOSE / `STO`; actual `marketId` is retained from every response rather than hard-coded.
- Coverage start: 2020-03-17, GVR's first official HOSE trading day.

The script records data coverage independently of file existence: OK means records were returned and saved, EMPTY means the API returned no records for that date/board, and ERROR means that the request did not complete successfully.

## Other public sources checked

1. https://github.com/Nhaphuong05/vn30 — the repository describes daily-frequency data across 2025-04-29 to 2026-04-29; it is not a multi-year execution-tick source.
2. https://github.com/ternlabs/vn-market-data — documents OHLCV/market-board features and explicitly lists intraday tick/order-book history as a non-goal.
3. https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata — ticker/instrument metadata, not transactions.
4. General GitHub and Hugging Face searches for GVR historical ticks did not surface a verifiable multi-year public tick archive.

These sources are discovery references only. Their daily bars or metadata are not ingested into the raw DNSE tick dataset.
