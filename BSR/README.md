# BSR — Bình Sơn Refining and Petrochemical

This directory is the BSR tick-data collection workspace.

## Data status

**Raw tick files have not been downloaded yet.** The DNSE API credentials supplied in the chat were shown only as prefixes, not as complete values, so they cannot authenticate a request. No synthetic ticks or minute-bar substitutes are included.

The intended collection start is **2018-03-01**, BSR's first trading day on UPCoM. The importer queries one trading date at a time because DNSE documents a maximum one-day interval for the historical trades endpoint.

## Primary source: DNSE OpenAPI

- Endpoint: `GET https://openapi.dnse.com.vn/price/BSR/trades`
- Fields include `time`, `matchPrice`, `matchQtty`, `side`, `boardId`, `marketId`, and daily trade statistics.
- Pagination uses `nextPageToken`.
- DNSE's official Python SDK handles request signing.

References:
- [DNSE historical trades API](https://developers.dnse.com.vn/docs/dnse/get-history-trades/)
- [DNSE authentication](https://developers.dnse.com.vn/docs/guide/intro/authentication/)
- [Official DNSE OpenAPI Python SDK](https://github.com/dnse-tech/openapi-sdk)

## Download

Python 3.9+ is required.

**Windows PowerShell**

```powershell
py -m pip install -r .\BSR\requirements.txt

# Set these in the current PowerShell session; never paste secrets into source files.
$env:DNSE_API_KEY = "your_full_api_key"
$env:DNSE_API_SECRET = "your_full_api_secret"

py .\BSR\download_ticks.py --start 2018-03-01 --end 2026-12-15 --boards G1
```

**Linux/macOS**

```bash
python -m pip install -r BSR/requirements.txt
export DNSE_API_KEY="your_full_api_key"
export DNSE_API_SECRET="your_full_api_secret"
python BSR/download_ticks.py --start 2018-03-01 --end 2026-12-15 --boards G1
```

To include other trading boards separately:

```bash
python BSR/download_ticks.py --start 2018-03-01 --end 2026-12-15 --boards G1,G4,T1,T3,T4,T6
```

The importer:

1. Splits each request into a single Vietnam calendar day.
2. Follows every `nextPageToken` page.
3. Iterates dates and months in chronological order.
4. Retains the exchange-provided `marketId` (so the UPCoM/HOSE history is not relabelled).
5. Writes compressed CSV partitions by year, month, and board.
6. Skips an already completed monthly partition; use `--overwrite` to rebuild it.

Output layout:

```text
BSR/
  data/
    2018/
      BSR_G1_2018-03.csv.gz
      BSR_G1_2018-03_coverage.csv
      BSR_G1_2018-04.csv.gz
    2019/
      BSR_G1_2019-01.csv.gz
    ...
```

Each row is an execution/tick record. It is not an OHLC candle. `side` is preserved as reported by DNSE (`BUY`, `SELL`, or `UNSPECIFIED`); do not infer a direction when it is unspecified.

## Boards

- `G1`: regular-lot trades (default and recommended for the main tape).
- `G4`: odd-lot trades.
- `T1`, `T3`, `T4`, `T6`: negotiated/odd-lot negotiated boards as defined by DNSE.

Keep boards separate in analysis; negotiated prints are not interchangeable with continuous order-book executions.

## Other sources checked

Public pages located during source discovery provide daily/history charts or symbol metadata, not a downloadable multi-year BSR execution tape:

- [Upside BSR history](https://upside.pandobit.com/en/vietnam-stocks/bsr/) — reports historical performance since 2018, but not raw ticks.
- [Investing.com BSR historical data](https://vn.investing.com/equities/binh-son-refining-historical-data) — daily/weekly/monthly history.
- [StockAnalysis BSR history](https://stockanalysis.com/quote/hose/BSR/history/) — daily history.
- [Hugging Face Vietnam stock symbols metadata](https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata) — instrument metadata, not transaction-level data.

These are not merged into the tick files. Daily bars must not be relabelled as tick data.

## Credentials and data handling

Use `DNSE_API_KEY` and `DNSE_API_SECRET` environment variables or repository secrets in a private automation environment. Never commit secrets. Confirm DNSE's applicable data-use terms before publicly redistributing raw trade records.


## Public daily OHLCV backup (separate from ticks)

A second importer uses DNSE's public Entrade chart endpoint:

`https://services.entrade.com.vn/chart-api/v2/ohlcs/stock`

This source does not require DNSE API credentials and returns **daily OHLCV candles only**. It is not tick-by-tick data and is never stored under the tick partitions.

Install/run:

```bash
python BSR/download_eod.py --start-year 2018
```

Files are stored as `BSR/data/eod/YYYY/BSR_daily_YYYY.csv.gz`, with price values converted from thousand VND to VND. The GitHub Actions workflow attempts to populate/update this daily history automatically. It also runs the tick importer only when repository Actions secrets `DNSE_API_KEY` and `DNSE_API_SECRET` are configured.

Source implementation reference: [ternlabs/vn-market-data DNSE source](https://github.com/ternlabs/vn-market-data/blob/main/sources/dnse.py).

**Coverage and semantics:** daily candles do not preserve individual trade timestamps, individual match quantities, or aggressor side. Do not use them as a substitute for tick data.
