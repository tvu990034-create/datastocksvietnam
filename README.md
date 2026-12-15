# datastocksvietnam

Vietnamese listed-equity market data and reproducible ingestion tools.

## HPG tick data

The `HPG/` directory contains the HPG ingestion contract and is the target for
raw DNSE trade-print files. Historical trade availability depends on DNSE's
server-side retention and the credentials' entitlements; the repository does
not claim a date range until a successful backfill has been measured.

Run the manually triggered workflow
[`HPG DNSE tick backfill`](.github/workflows/hpg-tick-backfill.yml) after adding
the repository Actions secrets `DNSE_API_KEY` and `DNSE_API_SECRET_KEY`.
The workflow publishes its output as a downloadable Actions artifact; it does
not commit potentially large market-data files into Git history. DNSE's public
documentation specifies one-day query windows and paginated results, but does
not state historical retention for HPG. Actual coverage must be verified by
running the collector.

## SAB tick data

The `SAB/` directory contains a DNSE historical matched-trade collector, source catalogue, and a manual GitHub Actions workflow. The requested date range begins on SAB's first HOSE trading date (2016-12-06), but actual historical coverage depends on DNSE retention and account entitlement. Downloads are published as workflow artifacts rather than committed raw into Git history until redistribution terms are confirmed.

## LPB tick data

The `LPB/` directory contains the DNSE matched-trade downloader, source catalogue, and manual historical backfill workflow. The requested history begins on LPB's first trading day (2017-10-05); actual availability is determined from the generated coverage manifest. The workflow publishes raw daily/board partitions and `coverage.csv` as an artifact rather than committing potentially large provider data into Git history.
