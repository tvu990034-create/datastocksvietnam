# GAS source catalog

Audit date: 2026-12-15

| Source | Verified information | Tick-history decision |
|---|---|---|
| DNSE Historical Trades REST | Official `GET /price/{symbol}/trades`; board filter; maximum one-day time window; `nextPageToken` pagination; signed requests. | Primary source. Multi-year retention is not promised in public docs; actual coverage must be measured. |
| DNSE historical OHLC | Official historical stock candles. | Aggregated bars, not tick trades. Keep separate. |
| DNSE historical bid/ask | Separate quote-history endpoint listed in DNSE market-data docs. | Quotes are not executed trades. Keep separate. |
| Hugging Face | Search surfaced a CC0 dataset of Vietnam stock symbols and metadata, not a matched-trade archive. | Metadata only; no ticks imported. |
| GitHub | Searches for GAS/HOSE trade-tick dumps and DNSE history code found no verifiable multi-year GAS tick archive. | No unverified files imported. |
| Commercial source | Datapro advertises historical tick data as a paid initial-data product with a six-month tick period. | Not open multi-year data; not accessed or imported. |

## References

- [DNSE historical trades API](https://developers.dnse.com.vn/docs/dnse/get-history-trades/)
- [DNSE market-data catalog](https://developers.dnse.com.vn/docs/dnse/market-data/)
- [DNSE authentication](https://developers.dnse.com.vn/docs/guide/intro/authentication/)
- [DNSE official Python SDK](https://github.com/dnse-tech/openapi-sdk)
- [PV GAS first-trading-day notice](https://www.pvgas.com.vn/bai-viet/le-trao-quyet-%C4%91inh-ni234m-yet-v224-ch224o-mung-ng224y-ch237nh-th%E1%BB%A9c-giao-d%E1%BB%8Bch-c%E1%BB%95-phi%E1%BA%BFu-t%E1%BB%95ng-c244ng-ty-kh237-vi%E1%BB%87t-nam)
- [Hugging Face Vietnam Stock Symbols and Metadata](https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata)
- [Datapro SmartAPI](https://datapro.vn/smartAPI.html)

A scan from 2012-05-21 is a discovery attempt, not a promise of full coverage. G1 is the regular-lot board; G4, T1, T3, T4 and T6 are separate board datasets. Use `--boards ALL` to query all board IDs supported by the downloader.
