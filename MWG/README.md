# MWG — Mobile World Investment Corporation

MWG is listed on HOSE. Its first trading day was **2014-07-14**. This is the earliest sensible historical tick scan date for the listed security.

This directory stores ticker metadata and the source audit. Actual matched-trade data and its downloader live under [data/MWG](../data/MWG/README.md).

- Symbol: `MWG`
- Exchange: HOSE
- Market ID: `STO`
- ISIN: `VN000000MWG0`
- First trading day: `2014-07-14`

DNSE documents historical matched trades at `GET /price/{symbol}/trades`. Requests must cover no more than one calendar day and use `nextPageToken` to retrieve later pages. The documentation does not promise that every historical date since listing is retained. Therefore, date coverage must be measured from successful downloads; the listing date is not a completeness guarantee.

See [data-source audit](../data/MWG/SOURCES.md) and [download instructions](../data/MWG/README.md).
