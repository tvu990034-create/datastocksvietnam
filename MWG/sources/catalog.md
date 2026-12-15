# MWG source catalog

Audit date: 2026-12-15

| Source | What was verified | Use |
|---|---|---|
| DNSE OpenAPI — historical trades | Official endpoint `GET /price/{symbol}/trades`; HOSE board `G1`, odd-lot board `G4`, negotiated boards `T1/T3/T4/T6`; maximum one-day request window; paginated with `nextPageToken`. | Primary source. Historical retention and complete backfill availability remain unverified until authenticated queries succeed. |
| DNSE authentication guide | HMAC-SHA256 HTTP Signature using API key, secret, timestamp header and a fresh nonce for each request. | Downloader reads credentials from runtime environment only. |
| GitHub search | Searches for MWG tick/trade history surfaced source code and generic market-data tooling, but no verifiable multi-year raw MWG execution-tick archive. | No unverified dumps imported. |
| Hugging Face | `kjhq/Vietnam-Stock-Symbols-and-Metadata` contains ticker/company metadata, not historical executions. | Metadata discovery only. |
| CafeF | Provides daily historical trading information and limited export windows; this is not a complete time-and-sales tick tape. | Not imported as ticks. |
| `ternlabs/vn-market-data` | Describes OHLCV/board data and explicitly excludes historical intraday/tick data. | Not a tick source. |

## Exchange start date

HOSE's annual report lists MWG among new 2014 listings with first trading date 2014-07-14. VietnamPlus also reports that MWG began trading on HOSE on 2014-07-14.

## Search outcome and limitations

No open, independently verifiable, multi-year MWG tick dataset was identified in the GitHub/Hugging Face/web searches performed for this update. This is not proof that none exists. Do not substitute daily OHLCV, intraday candles, volume-profile summaries or current-session websocket captures for historical trade prints.

DNSE documentation defines the request shape and pagination but does not state the earliest retained date. An authenticated backfill must record successful, empty and failed date/board pairs before anyone can claim multi-year completeness.

## References

- https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- https://developers.dnse.com.vn/docs/guide/intro/authentication/
- https://developers.dnse.com.vn/docs/dnse/market-data/
- https://github.com/ternlabs/vn-market-data
- https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata
- https://cafef.vn/du-lieu/lich-su-giao-dich/hose/mwg-1.chn
- https://www.vietnamplus.vn/cong-ty-the-gioi-di-dong-chinh-thuc-niem-yet-tren-san-hose-post270811.vnp
- https://static2.vietstock.vn/data/KHAC/2014/BCTN/VN/HOSE_Baocaothuongnien_2014.pdf
