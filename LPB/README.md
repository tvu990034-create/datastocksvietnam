# LPB — historical execution ticks

This directory is the LPB data-ingestion area for `datastocksvietnam`.

## Data source

Primary source: DNSE OpenAPI historical matched-trades endpoint:

- `GET https://openapi.dnse.com.vn/price/LPB/trades`
- Supported boards: `G1`, `G4`, `T1`, `T3`, `T4`, `T6`.
- Fields include symbol, market, board, matched price, quantity, aggressor side (when supplied), and exchange timestamp.
- Each request must cover no more than one day. Responses may be paginated with `nextPageToken`.

The downloader uses DNSE's official Python SDK (`dnse-sdk-openapi`) so request signing is handled by the SDK. DNSE's public API documentation does **not** promise that tick history is retained back to 2017. The downloader records empty days and API errors separately; an unsuccessful request must never be treated as a day with zero trades.

LPB's first trading day on UPCoM was **2017-10-05**. This is the earliest date requested by default; it is not a guarantee that DNSE still serves tick history from that date.

## Download locally

Python 3.10+ is required.

```bash
python -m pip install -r LPB/requirements.txt

# Set credentials in your local shell. Never commit them.
# PowerShell:
$env:DNSE_API_KEY="your_api_key"
$env:DNSE_API_SECRET="your_api_secret"
$env:DNSE_API_VERSION="2026-07-23"

# macOS/Linux:
# export DNSE_API_KEY="your_api_key"
# export DNSE_API_SECRET="your_api_secret"
# export DNSE_API_VERSION="2026-07-23"

python LPB/scripts/download_dnse_trades.py --start 2017-10-05
```

By default the downloader fetches all six board types. Use `--boards G1` to fetch only continuous round-lot matching trades. It skips weekends, paginates each day/board request, retries transient HTTP failures, and can resume without overwriting files already downloaded.

## GitHub Actions backfill

The workflow `.github/workflows/lpb-tick-backfill.yml` runs manually:

1. Add repository Actions secrets named exactly `DNSE_API_KEY` and `DNSE_API_SECRET` under **Settings → Secrets and variables → Actions**.
2. Open **Actions → LPB DNSE historical tick backfill → Run workflow**.
3. Default start date is `2017-10-05`; blank end date means today in Vietnam time; the default board selection covers all six DNSE boards.
4. Download the generated `LPB-ticks-...` artifact and extract it into `LPB/data/`.

The workflow uploads partial output even if some dates fail. Inspect `coverage.csv`: `ok` means records were returned, `empty` means a successful response contained no trades, and `error` means the date was not verified. The requested range must not be described as the achieved data range until this manifest is checked.

The raw archive is deliberately excluded from Git history because it can be large and may be subject to DNSE redistribution terms. The artifact contains both the compressed raw records and coverage manifest. Do not place API credentials in source files, README files, commits, or workflow artifacts.

## Output layout

Raw data is stored as compressed JSON Lines, partitioned by year and month:

```text
LPB/
  data/
    raw/
      year=2026/
        month=12/
          LPB_2026-12-15_G1.jsonl.gz
    coverage.csv
  scripts/
    download_dnse_trades.py
  sources/
    catalog.md
```

Each JSONL line is the original trade object returned by DNSE. `coverage.csv` records date, board, record count, page count, status, and file path. The original `marketId` and board values are preserved.

## Important limitations

- The committed directory contains an ingestion tool, not a verified multi-year tick archive, until a backfill artifact has been generated and its manifest inspected.
- DNSE's one-day request window is a query limit, not a statement about historical retention.
- Public web/GitHub/Hugging Face research did not identify a verifiable, downloadable multi-year LPB matched-trade archive. Other sources located provide OHLCV or intraday aggregates rather than individual executions.
- Do not fill missing tick history with daily OHLCV, minute bars, interpolated values, or fabricated trades.

See [sources/catalog.md](sources/catalog.md) for the source inventory and data-type limitations.

## References

- [DNSE historical trades API](https://developers.dnse.com.vn/docs/dnse/get-history-trades/)
- [DNSE authentication](https://developers.dnse.com.vn/docs/guide/intro/authentication/)
- [Official DNSE Python SDK](https://github.com/dnse-tech/openapi-sdk)
- [LPB first trading day (05/10/2017)](https://nhandan.vn/co-phieu-lpb-chinh-thuc-len-san-upcom-post305667.html)
