# MBB source catalog

## Primary: DNSE OpenAPI historical trades

- Request: `GET https://openapi.dnse.com.vn/price/MBB/trades`
- Query: `boardId`, Unix `from`, Unix `to`; optional `limit` and `nextPageToken`.
- The public documentation specifies a maximum one-calendar-day request window; follow the continuation token until it is absent.
- Returned fields include symbol, board, match price, match quantity, side (when available), and timestamp.
- Authentication uses `DNSE_API_KEY` and `DNSE_API_SECRET`; HMAC signatures are generated at request time.
- DNSE does not publicly promise a multi-year retention window. The earliest actual tick date must be measured from returned records.

## Public references

- [DNSE historical-trades API](https://developers.dnse.com.vn/docs/dnse/get-history-trades/)
- [DNSE market-data API index](https://developers.dnse.com.vn/docs/dnse/market-data/)
- [MBB first trading day, VnExpress](https://vnexpress.net/co-phieu-ngan-hang-quan-doi-chao-san-ngay-1-11-2736901.html)
- [MBB issuer/security record, VSDC](https://vsdc.vn/vi/id/1353)

## Other public datasets checked

Searches of GitHub and Hugging Face did not identify a verifiable multi-year MBB tick-by-tick archive. Results included OHLCV and financial-report datasets; those are not transaction-level ticks and are not substituted.

## Integrity

The downloader retains original DNSE response fields, does not synthesize records, does not infer unknown aggressor sides, and does not backfill missing dates with bars. Every scanned date/board is recorded in the manifest.
