# MSN — Masan Group tick/trade data

This directory is for raw execution/tick records for HOSE symbol MSN (Masan Group).

## Important status

The repository was empty when this directory was initialized. No historical trade rows have been downloaded or included yet. metadata/coverage.json starts with an explicit not_downloaded status and is updated only after successful API requests. Do not treat this setup commit as a populated historical dataset.

## Data layout

After backfill, records are stored chronologically by year and month:

    MSN/
      README.md
      download_dnse_trades.py
      metadata/
        coverage.json
      data/
        trades/
          G1/
            2009/
              2009-11.csv.gz
            2010/
              2010-01.csv.gz

- G1 is the regular-lot board. Other DNSE board IDs can be selected explicitly.
- Each compressed CSV contains individual matched-trade records returned by DNSE.
- Times in DNSE trade responses are documented as Vietnam local time (GMT+7).
- Files are raw/unadjusted execution data. Do not apply corporate-action adjustments to individual trade prices.
- metadata/coverage.json records queried date ranges, rows, and months. A month with zero returned records is not evidence that the endpoint has complete historical retention for that month.

## Backfill using DNSE

The official DNSE historical-trades endpoint is:

    GET https://openapi.dnse.com.vn/price/{symbol}/trades

The API requires a signed request. DNSE documents a maximum interval of one day per request and pagination via nextPageToken; the downloader therefore requests weekdays one day at a time and follows every page.

Set the following environment variables locally (never commit them):

- DNSE_API_KEY
- DNSE_API_SECRET
- Optional: DNSE_API_VERSION (defaults to the version used by the official Python SDK, 2026-07-23)

Example:

    python MSN/download_dnse_trades.py --start-date 2009-11-05 --end-date 2026-12-15 --board G1

The script uses only the Python standard library. It merges any existing month partition, removes exact duplicate rows from overlapping reruns, sorts by trade time, and writes a coverage manifest. It does not print credentials or signatures.

## GitHub Actions

1. In the repository, add Actions secrets named DNSE_API_KEY and DNSE_API_SECRET.
2. Open Actions → Backfill MSN DNSE trades → Run workflow.
3. Choose the date range and board. For a very large first backfill, run it in year-sized ranges to keep execution time and commits manageable.

The workflow commits the resulting data and coverage manifest to the repository.

## Data quality and provenance

- Source: DNSE OpenAPI historical matched-trades endpoint.
- Symbol: MSN; board defaults to G1.
- The API's historical retention, account permissions, quotas, and result completeness are controlled by DNSE. The downloader cannot manufacture missing history.
- A successful HTTP response with no trades is recorded as a zero-row result, not silently filled with bars or quotes.
- OHLCV, minute bars, quotes, and trade executions are different data types. Only the trades partitions in this directory are tick/trade records.
- Keep provenance and coverage metadata with every downloaded partition.

## References

- DNSE historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Official DNSE Python SDK: https://github.com/dnse-tech/openapi-sdk
- MSN listing date (5 November 2009): https://www.masangroup.com/about-us/masan-history/
