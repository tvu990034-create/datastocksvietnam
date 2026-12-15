#!/usr/bin/env python3
"""Download BSR daily OHLCV from DNSE's public chart endpoint.

Important: these are daily candles, not execution-level tick records.
The endpoint reports stock prices in thousands of VND; output prices are scaled
to VND. No synthetic intraday trades are produced.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import time
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://services.entrade.com.vn/chart-api/v2/ohlcs/stock"
ROOT = Path(__file__).resolve().parent
FIELDS = ["date", "open", "high", "low", "close", "volume", "source", "resolution", "price_unit"]
SOURCE = "DNSE Entrade public chart API"
SCALE = 1000.0  # stock prices are returned in thousand VND
VN_TZ = timezone(timedelta(hours=7))


def epoch_utc(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def fetch_year(year: int, timeout: int = 30) -> list[dict]:
    start = date(year, 1, 1)
    end = date(year + 1, 1, 1)
    params = {
        "from": epoch_utc(start),
        "to": epoch_utc(end),
        "symbol": "BSR",
        "resolution": "1D",
    }
    url = BASE_URL + "?" + urlencode(params)
    request = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; datastocksvietnam/1.0)",
        "Accept": "application/json",
    })
    with urlopen(request, timeout=timeout) as response:
        if response.status != 200:
            raise RuntimeError(f"DNSE chart API returned HTTP {response.status} for {year}")
        payload = json.loads(response.read().decode("utf-8"))

    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected response shape for {year}")
    arrays = {key: payload.get(key, []) for key in ("t", "o", "h", "l", "c", "v")}
    if not isinstance(arrays["t"], list) or not isinstance(arrays["c"], list):
        raise RuntimeError(f"Missing timestamp/close arrays for {year}")
    n = len(arrays["t"])
    if n == 0:
        return []

    rows = []
    for i in range(n):
        try:
            stamp = int(arrays["t"][i])
            row_date = datetime.fromtimestamp(stamp, tz=VN_TZ).date()
            if row_date.year != year:
                continue
            values = {}
            for field, key in (("open", "o"), ("high", "h"), ("low", "l"), ("close", "c")):
                values[field] = float(arrays[key][i]) * SCALE
            volume = float(arrays["v"][i]) if i < len(arrays["v"]) and arrays["v"][i] is not None else 0.0
        except (IndexError, TypeError, ValueError, OverflowError, OSError):
            continue
        rows.append({
            "date": row_date.isoformat(),
            **values,
            "volume": int(volume),
            "source": SOURCE,
            "resolution": "1D",
            "price_unit": "VND",
        })
    rows.sort(key=lambda row: row["date"])
    deduped = {row["date"]: row for row in rows}
    return list(deduped.values())


def write_year(year: int, rows: list[dict], output: Path) -> Path:
    folder = output / str(year)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"BSR_daily_{year}.csv.gz"
    temp = target.with_suffix(target.suffix + ".tmp")
    with gzip.open(temp, "wt", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(target)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch BSR daily OHLCV from DNSE public chart API.")
    parser.add_argument("--start-year", type=int, default=2018)
    parser.add_argument("--end-year", type=int, default=datetime.now(timezone.utc).year)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "eod")
    parser.add_argument("--sleep", type=float, default=0.5)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    if args.start_year < 2018 or args.end_year < args.start_year or args.sleep < 0:
        parser.error("Use start-year >= 2018, end-year >= start-year, and sleep >= 0.")

    for year in range(args.start_year, args.end_year + 1):
        target = args.output / str(year) / f"BSR_daily_{year}.csv.gz"
        if target.exists() and not args.overwrite:
            print(f"SKIP {target} (exists)")
            continue
        rows = fetch_year(year)
        if not rows:
            raise RuntimeError(
                f"DNSE returned no daily bars for {year}; refusing to write an empty partition."
            )
        path = write_year(year, rows, args.output)
        print(f"DONE {path}: {len(rows)} daily bars")
        if args.sleep:
            time.sleep(args.sleep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
