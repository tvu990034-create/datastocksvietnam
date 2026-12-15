# CTG — VietinBank historical tick data

## Collection status

The repository contains the CTG DNSE collector and its coverage manifest template. **No CTG trade records have been downloaded in this commit.** The current execution environment cannot reach the DNSE API, so this commit does not claim that any historical tick data was retrieved.

CTG began trading on HOSE on **16 July 2009**. The collector therefore uses 2009-07-16 as the earliest requested date. DNSE's public API documentation does not promise that every account can access the entire requested historical range. The actual retention boundary must be established from successful API responses and the coverage file.

## Primary source: DNSE OpenAPI

- Endpoint: GET https://openapi.dnse.com.vn/price/CTG/trades
- Query fields: boardId, from, to, limit, nextPageToken.
- Each request is limited to a time window of no more than one day.
- Paginated responses use nextPageToken.
- Matched trade records may contain marketId, boardId, isin, symbol, matchPrice, matchQtty, side, aggregate daily fields, and time.
- The SDK handles the HMAC request-signing flow; the collector does not implement or log credentials itself.

The script queries one Vietnam calendar day at a time, iterates from 2009-07-16 through the selected end date, and writes raw provider objects into compressed JSONL files partitioned by year, month, and board.

## Setup and download

Python 3.9+:

1. Install dependencies: python -m pip install -r CTG/requirements.txt
2. Set rotated DNSE_API_KEY and DNSE_API_SECRET environment variables. Do not put them in a file or source control.
3. For the main regular-lot tape, run:
   python CTG/download_ticks.py --start 2009-07-16 --end 2026-12-15 --boards G1
4. For regular/odd-lot and negotiated boards, run:
   python CTG/download_ticks.py --start 2009-07-16 --end 2026-12-15 --boards G1,G4,T1,T3,T4,T6

The same collector can be run through the GitHub Actions workflow:
1. Add DNSE_API_KEY and DNSE_API_SECRET as repository Actions secrets (the existing ACB workflow uses those exact names).
2. Open Actions → Download CTG DNSE historical ticks → Run workflow.
3. Choose the date range and boards. The defaults request the full listed history and all DNSE board IDs.

The workflow writes only provider-returned data and a coverage manifest. It never embeds the credentials in a commit. If these Actions secrets are not already present, add newly rotated values in the repository's Settings → Secrets and variables → Actions.

## Data layout

CTG/
  README.md
  download_ticks.py
  requirements.txt
  metadata/coverage.csv
  data/
    2009/CTG_G1_2009-07.jsonl.gz
    2009/CTG_G4_2009-07.jsonl.gz
    2010/CTG_G1_2010-01.jsonl.gz
    ...

Each JSONL line is one raw execution record from DNSE. One gzip member is appended per successfully fetched date; standard gzip readers support concatenated members. Records are sorted within each fetched date. For robust analysis, sort the merged records by time after reading, particularly when retrying missing historical days later.

metadata/coverage.csv records one row per attempted date and board:
- OK: records were returned and saved.
- EMPTY: DNSE returned successfully but no records for that date/board.
- ERROR: the request failed; the error is recorded and retried on the next run.
- Weekends are skipped because the exchange is closed.

An empty response is not evidence that DNSE retains data back to the requested date. The oldest successful date per board is the empirical coverage boundary.

## Board handling

DNSE documents these board identifiers:
- G1: regular-lot trading.
- G4: odd-lot trading.
- T1, T3: negotiated trading sessions.
- T4, T6: negotiated odd-lot sessions.

The default script/workflow selection includes all documented boards; each remains in its own file. For the primary continuous order-matching tape, analyse G1 separately. Do not blend negotiated trades into regular-lot tape without a research justification.

This collector retrieves matched trades. It is **not** historical order-book depth. Historical bid/ask is a separate DNSE endpoint and must be stored separately if added later.

## Other sources checked

No publicly downloadable multi-year CTG execution-tick archive with verifiable provenance was identified in the checked GitHub and Hugging Face results.

- Hugging Face haidt/vietnam-stock lists CTG and its company name, but the dataset consists of stock-code/company-name metadata, not transactions.
- Hugging Face kjhq/Vietnam-Stock-Symbols-and-Metadata is a CC0 ticker/market/sector catalogue, not price or tick history.
- GitHub dnse-tech/openapi-sdk is the official DNSE client library and includes historical trade retrieval methods; it is software, not a historical CTG archive.
- Other GitHub wrappers and stock-data projects found in the search provide API examples or daily/intraday interfaces, but did not establish a public multi-year CTG trade-tick archive.

Do not substitute daily OHLCV, minute bars, synthetic data, or chart screenshots for matched trades. Do not treat a dataset that merely mentions ticker CTG as a tick dataset.

## Credential security and redistribution

The API credentials were pasted into this chat. Rotate/revoke that key pair in DNSE before using it again. Store the replacement only in environment variables or GitHub Actions secrets. Never commit API_KEY, API_SECRET, a trading token, or a .env file.

Before making the downloaded trade data public, verify that DNSE's applicable API/data terms allow redistribution. The repository is public; raw provider responses should not be pushed publicly unless permitted. The download workflow is manual so you can verify access and terms before a large backfill.
