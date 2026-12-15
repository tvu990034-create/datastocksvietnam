# GAS data-source audit

Audit date: 2026-12-15

| Source | Verification | Assessment |
|---|---|---|
| DNSE historical trades | Official `GET /price/:symbol/trades`, one-day maximum request window, board filter, `nextPageToken` pagination and HMAC authentication. | Primary route; earliest retained date and multi-year completeness are undocumented. |
| DNSE OHLC | Historical candles are available separately. | Not tick data; not imported. |
| DNSE quote history | Separate bid/ask history endpoint is listed. | Quote snapshots, not trades; not imported. |
| Hugging Face | `kjhq/Vietnam-Stock-Symbols-and-Metadata` is a public CC0 ticker/metadata dataset. | No trade prices or timestamps. |
| GitHub | No verifiable multi-year GAS matched-trade dump surfaced in searches. DNSE SDK/client code is available. | No tick files imported. |
| Datapro | Public product page advertises an initial historical data product with tick data for six months. | Commercial alternative, not an open multi-year archive; not imported. |
| PV GAS | Official notice confirms first HOSE trading day: 2012-05-21. | Establishes earliest listing date, not DNSE retention. |

## Execution status

No authenticated DNSE request has been executed as part of this repo update. Therefore no tick rows or date coverage are claimed. The downloader uses `DNSE_API_KEY` and `DNSE_API_SECRET` only from runtime environment variables / Actions secrets. After a workflow run, use `logs/download_manifest.csv` to measure success, empty responses and failures. Do not fabricate rows or fill missing dates with OHLC.

## References

- https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- https://developers.dnse.com.vn/docs/dnse/market-data/
- https://developers.dnse.com.vn/docs/guide/intro/authentication/
- https://github.com/dnse-tech/openapi-sdk
- https://www.pvgas.com.vn/bai-viet/le-trao-quyet-%C4%91inh-ni234m-yet-v224-ch224o-mung-ng224y-ch237nh-th%E1%BB%A9c-giao-d%E1%BB%8Bch-c%E1%BB%95-phi%E1%BA%BFu-t%E1%BB%95ng-c244ng-ty-kh237-vi%E1%BB%87t-nam
- https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata
- https://datapro.vn/smartAPI.html
