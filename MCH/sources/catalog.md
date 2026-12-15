# MCH source catalogue

## Verified trading-history dates

| Event | Date | Evidence |
|---|---|---|
| First UPCoM trading day for MCH | 2017-01-05 | HNX security profile and contemporaneous reports |
| Transfer of registration/custody data from UPCoM to HOSE effective | 2025-12-22 | VSDC announcement |
| First HOSE trading day | 2025-12-25 | HOSE listing announcement / SSC notice |

Sources:
- HNX MCH security profile: https://hnx.vn/en-gb/cophieu-etfs/chi-tiet-chung-khoan-uc-MCH.html
- VnEconomy (2016-12-30): https://vneconomy.vn/masan-consumer-duoc-chap-thuan-niem-yet-tren-upcom.htm
- VnBusiness (2017-01-05): https://vnbusiness.vn/masan-consumer-chinh-thuc-chao-san-upcom.html
- VSDC (2025-12-12): https://vsdc.vn/vi/ad/190042
- HOSE first-trading-date announcement: https://cmsv5.fiingroup.vn/medialib/FG/2025/2025-12/2025-12-19/MCH/20251219--MCH--Announcement-of-the-listing-and-first-trading-date--PV.pdf

## Tick source

DNSE OpenAPI:
- Historical matched trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- Authentication/signing: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- The API documents a maximum one-day request interval and cursor pagination via `nextPageToken`.
- Trade records include `marketId`, `boardId`, `symbol`, `matchPrice`, `matchQtty`, `side`, and formatted `time` fields.

## Other public repositories/datasets checked

GitHub code search and Hugging Face dataset search for MCH/Vietnam stock execution ticks did not identify a provenance-verifiable multi-year MCH tick archive. Public daily-history services and symbol catalogues are not tick-data substitutes.
