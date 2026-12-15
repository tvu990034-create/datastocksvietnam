# BID data-source catalogue

Research date: 2026-12-15.

| Source | Data type | Finding | Decision |
|---|---|---|---|
| DNSE OpenAPI | Historical matched trades | Official `GET /price/{symbol}/trades`; `boardId` is optional; `from` and `to` are required and the requested interval must not exceed one day; supports `nextPageToken`. Trade records include timestamp, matched price, quantity, board and aggressor side. | Primary acquisition route. Query BID day-by-day, paginate, preserve raw records and maintain a coverage manifest. Historical retention is not publicly guaranteed. |
| Hugging Face: `kotorii1/cinder-wren-ddd329ab` | Processed BID tick artifact | Dataset commit `b4dd89e` includes `processed/ticks/BID.npz` as a Git-LFS object (2,343,229 bytes; SHA-256 `0c6489215ddb336fcc8b922476d3ac9e979f7fb4a7444c56d404c12c091d1b34`). The dataset card attributes its observations to an SSI market-data feed and says the artifacts are processed research data, not an official SSI publication. The manifest reports 515,912 raw / 515,905 kept ticks across the dataset; this is **not a BID-specific count**. The overall daily panel spans 2023-01-03 to 2026-07-31; that range is not proof of exact tick coverage for BID. | **Not ingested**: the NPZ contents/schema and exact BID coverage have not been independently inspected, and no explicit redistribution license was visible on the public dataset card. Keep as an external lead pending validation and rights review. |
| Hugging Face: `datnkhptit/vn-stock-ohlcv` | Daily OHLCV | Includes Vietnamese stock OHLCV history; not individual trade prints. The repository is gated and requires accepting its access conditions. | May be useful for cross-checking daily aggregates, but must never be labeled tick data. |
| GitHub Vietnamese market-data projects | OHLCV / API wrappers / limited intraday examples | Public repos surfaced a VNDirect daily-bar dataset and market-data wrappers, but no clearly licensed, provenance-verified, multi-year BID trade-print archive. | Do not ingest snippets, generated examples, or bar data as ticks. |
| DNSE WebSocket | Realtime market trades | Suitable for capturing future BID trades while connected. It is not a retrospective archive. | Optional forward capture after initial historical backfill. |

## Coverage rules

1. BID's HOSE listing date is 2014-01-24. Do not request or invent earlier BID trades.
2. A DNSE `EMPTY` response means the endpoint returned no rows for that query; it does not prove the provider has no data elsewhere.
3. Keep source, date, board, raw timestamp, matched price, matched quantity and side. Preserve `UNSPECIFIED` as unknown.
4. Do not combine `G1`, `G4`, or negotiated boards without retaining the board identifier.
5. Validate earliest/latest timestamp, duplicates, chronological ordering, day-level volume, and missing sessions before research.
6. Do not treat the HF dataset's aggregate tick count or daily-panel date range as BID-specific tick coverage.

## References

- DNSE historical trades API: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- DNSE official Python OpenAPI SDK: https://github.com/dnse-tech/openapi-sdk
- Hugging Face BID tick artifact commit: https://huggingface.co/datasets/kotorii1/cinder-wren-ddd329ab/commit/b4dd89e9ba489cbcc08759a323a7ccbb19fc5ece
- Hugging Face dataset card: https://huggingface.co/datasets/kotorii1/cinder-wren-ddd329ab
- Hugging Face daily OHLCV dataset: https://huggingface.co/datasets/datnkhptit/vn-stock-ohlcv
- BIDV listing announcement: https://www.bidv.com.vn/vn/quan-he-nha-dau-tu/thong-tin-co-phieu
