# GVR — Vietnam Rubber Group

DNSE historical matched-trade ticks are stored under:

```
GVR/
  data/raw/dnse/trades/board=G1/year=YYYY/GVR_YYYY-MM-DD.jsonl.gz
  metadata/dnse_tick_coverage.csv
```

The requested start date is 2020-03-17, the first day GVR shares traded on HOSE.
This is only a request boundary; actual DNSE retention and account entitlement
determine which historical records can be retrieved.

Use the repository workflow **DNSE all-stock tick backfill** with
`symbols=GVR` or `symbols=REPO` to collect GVR alongside the other repository
tickers. The downloader resumes from the coverage manifest and preserves raw
DNSE trade records without synthesizing missing data.
