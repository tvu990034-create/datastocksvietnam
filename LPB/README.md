# LPB — historical execution ticks

This directory is the LPB data-ingestion area for `datastocksvietnam`.

## Data source

Primary source: DNSE OpenAPI historical matched-trades endpoint:

- `GET https://openapi.dnse.com.vn/price/LPB/trades`
- Supported boards: `G1`, `G4`, `T1`, `T3`, `T4`, `T6`
- Fields include symbol, board, matched price, quantity, aggressor side (when supplied), and exchange timestamp.
- Each request must cover no more than one day. Responses may be paginated with `nextPageToken`.

The downloader uses DNSE's official Python SDK (`dnse-sdk-openapi`) so request signing is handled by the SDK. The API documentation does **not** promise that tick history is retained back to 2017. The downloader records empty days and API errors separately; an unsuccessful request must never be treated as a day with zero trades.

LPB's first trading day on UPCoM was **2017-10-05**. This is the earliest date requested by default; it is not a guarantee that DNSE still serves tick history from that date.

## Download

Python 3.9+ is recommended.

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

python LPB/scripts/download_dnse_trades.py \
  --start 2017-10-05 \
  --end 2026-12-15
```

By default the downloader fetches all six board types. Use `--boards G1` to fetch only continuous round-lot matching trades. It skips weekends, paginates each day/board request, retries transient HTTP failures, and can resume without overwriting files already downloaded.

## Output layout

Raw data is stored locally as compressed JSON Lines, partitioned by year and month:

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
```

Each JSONL line is the original trade object returned by DNSE. `coverage.csv` records date, board, record count, page count, status, and file path. `empty` means DNSE returned a successful response with no trades; `error` means the day was not verified.

Raw downloads and credentials are excluded from Git by `.gitignore`. This avoids committing potentially large licensed market-data files or secrets. Check the applicable DNSE data-use terms before redistributing downloaded records.

## Important limitations

- This commit creates the LPB directory and a reproducible downloader; it does **not** contain a verified multi-year tick archive yet.
- DNSE's documented one-day request window is a query limit, not a statement about historical retention.
- If DNSE rejects old dates or returns no history, the coverage manifest will show the exact accessible range. Do not fill missing tick history with daily OHLCV and label it as ticks.

## References

- [DNSE historical trades API](https://developers.dnse.com.vn/docs/dnse/get-history-trades/)
- [DNSE authentication](https://developers.dnse.com.vn/docs/guide/intro/authentication/)
- [Official DNSE Python SDK](https://github.com/dnse-tech/openapi-sdk)
- [LPB first trading day (05/10/2017)](https://nhandan.vn/co-phieu-lpb-chinh-thuc-len-san-upcom-post305667.html)
