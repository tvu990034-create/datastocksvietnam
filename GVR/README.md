# GVR — Vietnam Rubber Group

DNSE historical execution-tick collection for **GVR** (HOSE).

## Historical coverage

GVR's first official trading day on HOSE was **2020-03-17**. The downloader therefore rejects any start date earlier than that date. It does not fabricate earlier observations.

The primary source is the DNSE historical trades endpoint:

- Endpoint: `GET https://openapi.dnse.com.vn/price/GVR/trades`
- API documentation: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- Pagination: follows every `nextPageToken`.
- DNSE documents a maximum request interval of one calendar day, so the importer requests Vietnam dates in chronological order.

Each record is retained as returned by DNSE, including `time`, `symbol`, `marketId`, `boardId`, `matchPrice`, `matchQtty`, `side`, and the daily trade statistics.

## Setup and download

Python 3.9+:

~~~bash
python -m pip install -r GVR/requirements.txt
export DNSE_API_KEY="your_rotated_full_api_key"
export DNSE_API_SECRET="your_rotated_full_api_secret"
python GVR/download_ticks.py --start 2020-03-17 --boards G1,G4,T1,T3,T4,T6
~~~

Windows PowerShell:

~~~powershell
py -m pip install -r .\GVR\requirements.txt
$env:DNSE_API_KEY = "your_rotated_full_api_key"
$env:DNSE_API_SECRET = "your_rotated_full_api_secret"
py .\GVR\download_ticks.py --start 2020-03-17 --boards G1,G4,T1,T3,T4,T6
~~~

Omit `--end` to download through today's date in the Vietnam timezone. Omit `--boards` to query all six documented trade boards. For the regular-lot execution tape only, use `--boards G1`.

The downloader:
1. Queries one calendar day at a time in Asia/Ho_Chi_Minh.
2. Follows all API pages and guards against repeated pagination tokens.
3. Retries transient HTTP errors with exponential backoff.
4. Retains raw provider fields and sorts records by provider timestamp.
5. Removes only exact duplicate provider records.
6. Writes one gzip-compressed JSONL file per date and board.
7. Records OK, EMPTY, and ERROR outcomes in a coverage manifest.
8. Resumes by skipping completed dates; use `--force` to re-query them.

Output layout:

~~~text
GVR/
  data/raw/dnse/trades/year=2020/
    GVR_2020-03-17_G1.jsonl.gz
    GVR_2020-03-17_G4.jsonl.gz
    ...
  metadata/coverage.csv
~~~

Empty trading dates are recorded in the manifest but do not create empty tick files. Weekends are not queried. Exchange holidays on weekdays may return EMPTY.

## GitHub Actions

Workflow: `.github/workflows/gvr-dnse-download.yml`.

Before running it, add repository Actions secrets:
- `DNSE_API_KEY`
- `DNSE_API_SECRET`

Then open **Actions → GVR DNSE historical ticks → Run workflow**. Defaults backfill from 2020-03-17 through the current Vietnam date, across G1/G4/T1/T3/T4/T6. The workflow commits downloaded files and the coverage manifest. It also has a weekday schedule for incremental updates.

Never put credentials in this folder, a workflow file, a commit, or a log. Rotate credentials that have been pasted into chat or otherwise exposed.

## Data interpretation

- G1: regular-lot board.
- G4: odd-lot board.
- T1/T3/T4/T6: negotiated boards as described in the DNSE API documentation.

Boards are saved separately. Do not combine negotiated prints with ordinary order-book executions without an explicit research decision. Preserve `side=UNSPECIFIED` as unspecified; do not infer aggressor direction.

## Other public sources checked

No independently downloadable, multi-year GVR tick tape was identified in the public GitHub/Hugging Face/web results checked for this update. Located alternatives are not tick substitutes:

- https://github.com/Nhaphuong05/vn30 — daily data for a one-year interval, including GVR, not transaction-level ticks.
- https://github.com/ternlabs/vn-market-data — Vietnamese market-data client; its documented non-goals exclude historical intraday tick/order-book archives.
- https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata — symbol metadata, not execution history.

Do not merge daily OHLCV candles into the tick partitions or label them as ticks.

## Data rights

The downloader retrieves data through the authenticated DNSE API. Check DNSE's current plan, retention, and redistribution terms before publishing raw tick records outside a private research repository.
