# HDB — HDBank historical matched-trade ticks

## Collection status

This folder contains a DNSE collector, a manual GitHub Actions workflow, and a coverage-manifest template. **No HDB tick records have been downloaded in this commit.** The collector requires valid DNSE credentials; a requested date range is not proof that DNSE retains records for every year.

HDB (Ho Chi Minh City Development Joint Stock Commercial Bank) began trading on HOSE on **05 January 2018**. The collector therefore starts at 2018-01-05 and does not request dates before the stock was listed.

## Primary source: DNSE OpenAPI

- Endpoint: `GET https://openapi.dnse.com.vn/price/HDB/trades`
- Query fields: `boardId`, `from`, `to`, `limit`, `nextPageToken`.
- DNSE documents a maximum `from`–`to` interval of one day. The collector queries one Vietnam calendar day at a time and follows every pagination token.
- Matched-trade records can include `marketId`, `boardId`, `isin`, `symbol`, `matchPrice`, `matchQtty`, `side`, aggregate daily values and `time`.
- The public documentation does **not** guarantee a multi-year historical retention period for every account. The oldest accessible HDB trade date must be established empirically from successful responses.

Official references:
- Historical matched trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE authentication: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- Official Python SDK: https://github.com/dnse-tech/openapi-sdk

## Setup and run locally

Python 3.10+:

```bash
python -m pip install -r HDB/requirements.txt
```

Set credentials as environment variables. Never paste them into source code or commit them.

PowerShell:
```powershell
$env:DNSE_API_KEY = "YOUR_ROTATED_KEY"
$env:DNSE_API_SECRET = "YOUR_ROTATED_SECRET"

# Smoke test: a recent trading date
python HDB/download_ticks.py --start 2026-12-14 --end 2026-12-14 --boards G1

# Probe the first listed date to establish actual historical retention
python HDB/download_ticks.py --start 2018-01-05 --end 2018-01-05 --boards G1

# Backfill in manageable chunks after both probes succeed
python HDB/download_ticks.py --start 2018-01-05 --end 2018-06-30 --boards G1
```

Linux/macOS:
```bash
export DNSE_API_KEY="YOUR_ROTATED_KEY"
export DNSE_API_SECRET="YOUR_ROTATED_SECRET"
python HDB/download_ticks.py --start 2018-01-05 --end 2018-06-30 --boards G1
```

Supported boards:
- `G1`: regular-lot matched trades; recommended primary tape for most order-flow research.
- `G4`: odd-lot trades.
- `T1`, `T3`, `T4`, `T6`: negotiated and negotiated odd-lot sessions.

The default requests all documented boards. Each board is stored separately; do not combine negotiated prints into the regular-lot tape without a specific research reason. Start with G1 and a recent date, then test an old date before attempting a large backfill.

The collector skips weekends, retries transient failures, follows pagination, validates returned symbol/board/timestamps, deduplicates exact provider records, retains raw fields, resumes previously successful/empty dates, and records per-date errors. Exchange holidays can still return an empty result. Check `HDB/metadata/coverage.csv` to find the actual coverage boundary.

## GitHub Actions

1. Rotate the credentials previously shared in chat.
2. In the repository, open **Settings → Secrets and variables → Actions**.
3. Add `DNSE_API_KEY` and `DNSE_API_SECRET` as repository secrets.
4. Open **Actions → Download HDB DNSE historical ticks → Run workflow**.
5. Run the backfill in chunks (for example, six months per run) to stay within the job timeout. Start with G1; add other boards in separate runs if needed.

The workflow stores credentials only in the Actions secret context. It does not place credentials in the repository. It commits returned data and the coverage manifest; failed dates remain visible in the manifest so they can be retried.

## Data layout

```text
HDB/
  README.md
  download_ticks.py
  requirements.txt
  sources/
    catalog.md
  metadata/
    coverage.csv
  data/
    2018/HDB_G1_2018-01.jsonl.gz
    2018/HDB_G4_2018-01.jsonl.gz
    ...
```

Each monthly gzip file contains concatenated gzip members, one member per fetched date, with one raw DNSE trade object per JSONL line. Standard gzip readers support concatenated members. The coverage manifest records date, symbol, board, status, record count, page count, output file, retrieval timestamp and error detail.

Coverage statuses:
- `OK`: DNSE returned trade records and they were saved.
- `EMPTY`: DNSE returned successfully but had no trades for that date/board.
- `ERROR`: the request failed; the error is recorded and the date will be retried on a later run.
- Weekends are skipped.

**An EMPTY response is not evidence that DNSE retains history back to that date.** The earliest successful date with records is the empirical start of the archive.

## Data integrity and limitations

- These files contain matched executions, not full order-book events or historical bid/ask depth.
- Preserve board IDs and `UNSPECIFIED` aggressor side. Do not infer missing aggressor direction.
- Do not fabricate rows to fill gaps; do not substitute daily OHLCV, 1-minute candles, quote snapshots or synthetic samples for trade ticks.
- Keep raw provider values unchanged. Record provenance and retrieval coverage.
- The public sources checked did not establish a freely downloadable, multi-year HDB transaction-tick archive.
- The repository currently contains no actual downloaded HDB tick rows. Do not describe it as a completed multi-year dataset until the manifest and files prove that.

## Credential and data-use security

The DNSE credentials were included in this conversation. Treat them as exposed: revoke/rotate the key pair before use, then store the replacement only in local environment variables or GitHub Actions secrets. Do not commit credentials, bearer tokens, signatures, or `.env` files.

Before redistributing raw DNSE records, confirm the applicable DNSE API/data terms. This collector is read-only and does not call trading or order-placement endpoints.
