# BID data-source catalogue

Research date: 2026-12-15.

| Source | Data type | Finding | Decision |
|---|---|---|---|
| DNSE OpenAPI | Historical matched trades | Official `GET /price/{symbol}/trades`; `boardId` is optional; `from` and `to` are required and the requested interval must not exceed one day; supports `nextPageToken`. Trade records include timestamp, matched price, quantity, board and aggressor side. | Primary acquisition route. Query BID day-by-day, paginate, preserve raw records and maintain a coverage manifest. Historical retention is not publicly guaranteed. |
| Hugging Face: `kotorii1/cinder-wren-ddd329ab` | Candidate tick archive | Dataset report references `processed/ticks/BID.npz`; report states 370,557 BID ticks over the reported 2023-01-03 to 2026-06-30 calendar. | **Not ingested**: source lineage, schema, and license/redistribution rights were not sufficiently verified. Treat as a lead for manual review, not ground-truth data. |
| Hugging Face: `datnkhptit/vn-stock-ohlcv` | Daily OHLCV | Includes Vietnamese stock OHLCV history; not individual trade prints. | May be useful for cross-checking daily aggregates, but must never be labeled tick data. |
| GitHub Vietnamese market-data projects | OHLCV / API wrappers / limited intraday examples | Public repos surfaced data wrappers and examples, but no clearly licensed, provenance-verified, multi-year BID trade-print archive. | Do not ingest snippets, generated examples, or bar data as ticks. |
| DNSE WebSocket | Realtime market trades | Suitable for capturing future BID trades while connected. It is not a retrospective archive. | Optional forward capture after initial historical backfill. |

## Coverage rules

1. BID's HOSE listing date is 2014-01-24. Do not request or invent earlier BID trades.
2. A DNSE `EMPTY` response means the endpoint returned no rows for that query; it does not prove the provider has no data elsewhere.
3. Keep source, date, board, raw timestamp, matched price, matched quantity and side. Preserve `UNSPECIFIED` as unknown.
4. Do not combine `G1`, `G4`, or negotiated boards without retaining the board identifier.
5. Validate earliest/latest timestamp, duplicates, chronological ordering, day-level volume, and missing sessions before research.

## References

- DNSE historical trades API: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- DNSE official Python OpenAPI SDK: https://github.com/dnse-tech/openapi-sdk
- Hugging Face candidate BID ticks: https://huggingface.co/datasets/kotorii1/cinder-wren-ddd329ab
- Hugging Face daily OHLCV dataset: https://huggingface.co/datasets/datnkhptit/vn-stock-ohlcv
- BIDV listing announcement: https://www.bidv.com.vn/vn/quan-he-nha-dau-tu/thong-tin-co-phieu
