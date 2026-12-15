# BID historical matched-trade data

This dataset is for **BID (BIDV, HOSE)**. BID began trading on HOSE on **2014-01-24**. The downloader starts on that date by default and queries DNSE's official historical matched-trades endpoint.

## Important status

The repository currently contains the ingestion code and empty directory placeholders, **not a downloaded multi-year BID tape**. The DNSE endpoint's public documentation does not promise a historical retention horizon. The true earliest available date can only be established by running the requests and inspecting the manifest. A requested range is not proof of returned coverage.

## Data files

Successful day queries are written as gzip-compressed JSON Lines, grouped by year:

```text
data/BID/
  README.md
  requirements.txt
  scripts/download_dnse_trades.py
  trades/
    year=2014/
      BID_2014-01-24_ALL.jsonl.gz
    year=2015/
      ...
  logs/download_manifest.csv
```

The default `ALL` board mode omits `boardId` from the query and retains the board identifier returned on each trade. To limit collection to one board, choose `G1`, `G4`, `T1`, `T3`, `T4`, or `T6`. Raw provider fields are preserved. Records are sorted by provider timestamp and exact duplicate JSON records are removed within each day.

The manifest records each calendar date, board, result status, row count, page count, output file and any non-secret error detail. Weekends are marked `NON_TRADING_DAY`; successful zero-row responses are marked `EMPTY`; failed queries are marked `ERROR` and retried on a later run. No synthetic tick records are created.

## Run locally

First rotate/revoke the credential pair that was pasted into the chat. Then set the newly issued credentials locally; do not paste them into source code or commit a `.env` file.

Linux/macOS:
```bash
python -m pip install -r data/BID/requirements.txt
export DNSE_API_KEY='your_rotated_key'
export DNSE_API_SECRET='your_rotated_secret'
python data/BID/scripts/download_dnse_trades.py --start 2014-01-24 --end 2026-12-15 --board ALL
```

PowerShell:
```powershell
$env:DNSE_API_KEY = "your_rotated_key"
$env:DNSE_API_SECRET = "your_rotated_secret"
python -m pip install -r data/BID/requirements.txt
python data/BID/scripts/download_dnse_trades.py --start 2014-01-24 --end 2026-12-15 --board ALL
```

Use `--force` to re-query dates already marked successful. Use `--board G1` to download only regular-lot trades.

## Run from GitHub Actions

1. After rotating the credentials, open repository **Settings → Secrets and variables → Actions**.
2. Add repository secrets named `DNSE_API_KEY` and `DNSE_API_SECRET`. Values are consumed only as runner environment variables; they are not stored in Git files.
3. Open **Actions → Download BID DNSE historical trades → Run workflow**.
4. Use the default start date `2014-01-24` and select an end date. For a long initial backfill, run date ranges in year-sized batches if the workflow approaches its time limit.
5. The workflow commits returned trade files and the manifest to `main`.

The workflow is manual only; it does not submit orders or call account endpoints.

## DNSE request details

- Endpoint: `GET https://openapi.dnse.com.vn/price/BID/trades`
- One calendar day maximum per `from` / `to` interval.
- Pagination: `nextPageToken`.
- Authentication: `X-API-Key`, `X-Aux-Date`, `X-Signature`; signature and nonce are regenerated per request.
- API version defaults to `2026-07-23` and can be overridden with `DNSE_API_VERSION`.

## Quality checks before research

Check the manifest for `ERROR` dates; calculate earliest/latest provider timestamps; verify board mix and side distribution; check exact duplicates and timestamp order; compare daily summed `matchQtty` with an independent daily volume source; and preserve missing-session information. DNSE prints are executions, not quotes or full depth-of-book events.

See [BID/sources/catalog.md](../../BID/sources/catalog.md) for external candidates and provenance limitations.
