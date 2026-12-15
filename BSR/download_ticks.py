#!/usr/bin/env python3
"""Download BSR execution ticks from the official DNSE OpenAPI.

Credentials are read only from DNSE_API_KEY and DNSE_API_SECRET.
The importer stores one compressed CSV per month and board under BSR/data/YYYY/.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import sys
import time
from calendar import monthrange
from datetime import date, datetime, time as dt_time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dnse import DNSEClient

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_START = date(2018, 3, 1)
COVERAGE_FIELDS = ["date", "boardId", "http_status", "tick_count", "page_count", "market_ids"]
DATA_FIELDS = [
    "time",
    "symbol",
    "marketId",
    "boardId",
    "isin",
    "matchPrice",
    "matchQtty",
    "side",
    "avgPrice",
    "totalVolumeTraded",
    "grossTradeAmount",
    "highestPrice",
    "lowestPrice",
    "openPrice",
]
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT = BASE_DIR / "data"


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid date {value!r}; expected YYYY-MM-DD") from exc


def month_dates(year: int, month: int, start: date, end: date):
    first = max(date(year, month, 1), start)
    last = min(date(year, month, monthrange(year, month)[1]), end)
    current = first
    while current <= last:
        # Vietnam's stock exchanges are closed on Saturday and Sunday.
        if current.weekday() < 5:
            yield current
        current += timedelta(days=1)


def day_epoch_bounds(day: date) -> tuple[int, int]:
    start = datetime.combine(day, dt_time.min, tzinfo=VN_TZ)
    finish = datetime.combine(day, dt_time(23, 59, 59), tzinfo=VN_TZ)
    return int(start.timestamp()), int(finish.timestamp())


def parse_response(status: int, body: Any) -> dict[str, Any]:
    if status != 200:
        # Keep error details, but never print request headers or credentials.
        raise RuntimeError(f"DNSE returned HTTP {status}: {str(body)[:1000]}")
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"DNSE returned non-JSON response: {body[:500]}") from exc
    if not isinstance(body, dict):
        raise RuntimeError(f"Unexpected DNSE response type: {type(body).__name__}")
    return body


def fetch_day(
    client: DNSEClient,
    day: date,
    board: str,
    limit: int,
    pause: float,
) -> tuple[list[dict[str, Any]], int]:
    start_ts, end_ts = day_epoch_bounds(day)
    next_token: str | None = None
    seen_tokens: set[str] = set()
    trades: list[dict[str, Any]] = []
    pages = 0

    while True:
        for attempt in range(6):
            status, body = client.get_trades(
                symbol="BSR",
                board_id=board,
                from_date=start_ts,
                to_date=end_ts,
                limit=limit,
                order="ASC",
                next_page_token=next_token,
                dry_run=False,
            )
            if status == 200:
                break
            if status not in (429, 500, 502, 503, 504) or attempt == 5:
                parse_response(status, body)
            delay = min(60.0, 1.0 * (2 ** attempt))
            print(f"HTTP {status} for {day} / {board}; retrying in {delay:.0f}s", file=sys.stderr)
            time.sleep(delay)
        payload = parse_response(status, body)
        page_trades = payload.get("trades", [])
        if not isinstance(page_trades, list):
            raise RuntimeError(f"Unexpected trades payload for {day} / {board}")
        for trade in page_trades:
            if not isinstance(trade, dict):
                continue
            if trade.get("symbol") not in (None, "BSR"):
                continue
            trades.append({field: trade.get(field, "") for field in DATA_FIELDS})
        pages += 1

        token = payload.get("nextPageToken")
        if not token:
            break
        token = str(token)
        if token in seen_tokens:
            raise RuntimeError(f"DNSE repeated nextPageToken for {day} / {board}")
        seen_tokens.add(token)
        next_token = token
        if pause:
            time.sleep(pause)

    return trades, pages


def write_month(
    path: Path,
    rows: list[dict[str, Any]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    rows.sort(key=lambda row: str(row.get("time", "")))
    with gzip.open(tmp_path, "wt", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=DATA_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp_path.replace(path)


def write_coverage(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COVERAGE_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp_path.replace(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Download BSR historical DNSE trade ticks.")
    parser.add_argument("--start", type=parse_date, default=DEFAULT_START)
    parser.add_argument("--end", type=parse_date, default=datetime.now(VN_TZ).date())
    parser.add_argument("--boards", default="G1", help="Comma-separated DNSE boards; default: G1")
    parser.add_argument("--limit", type=int, default=100, help="Page size passed to DNSE (default: 100)")
    parser.add_argument("--sleep", type=float, default=0.25, help="Pause between pages, in seconds")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--overwrite", action="store_true", help="Re-download existing monthly partitions")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.start > args.end:
        print("ERROR: --start must be on or before --end.", file=sys.stderr)
        return 2
    if args.limit < 1 or args.sleep < 0:
        print("ERROR: --limit must be positive and --sleep cannot be negative.", file=sys.stderr)
        return 2

    api_key = os.getenv("DNSE_API_KEY")
    api_secret = os.getenv("DNSE_API_SECRET")
    if not api_key or not api_secret:
        print(
            "ERROR: Set DNSE_API_KEY and DNSE_API_SECRET in the environment. "
            "Do not paste credentials into this script or commit them.",
            file=sys.stderr,
        )
        return 2

    boards = [item.strip().upper() for item in args.boards.split(",") if item.strip()]
    if not boards:
        print("ERROR: At least one board is required.", file=sys.stderr)
        return 2

    client = DNSEClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url="https://openapi.dnse.com.vn",
    )

    try:
        year_months: list[tuple[int, int]] = []
        cursor = date(args.start.year, args.start.month, 1)
        last_month = date(args.end.year, args.end.month, 1)
        while cursor <= last_month:
            year_months.append((cursor.year, cursor.month))
            cursor = date(cursor.year + (cursor.month == 12), 1 if cursor.month == 12 else cursor.month + 1, 1)

        for year, month in year_months:
            for board in boards:
                partition = args.output / str(year) / f"BSR_{board}_{year}-{month:02d}.csv.gz"
                coverage_path = args.output / str(year) / f"BSR_{board}_{year}-{month:02d}_coverage.csv"
                if partition.exists() and coverage_path.exists() and not args.overwrite:
                    print(f"SKIP {partition} (partition and coverage report already exist)")
                    continue

                monthly_rows: list[dict[str, Any]] = []
                monthly_coverage: list[dict[str, Any]] = []
                total_pages = 0
                queried_days = 0
                for day in month_dates(year, month, args.start, args.end):
                    day_rows, pages = fetch_day(client, day, board, args.limit, args.sleep)
                    monthly_rows.extend(day_rows)
                    total_pages += pages
                    queried_days += 1
                    market_ids = sorted({str(row.get("marketId")) for row in day_rows if row.get("marketId")})
                    monthly_coverage.append({
                        "date": day.isoformat(),
                        "boardId": board,
                        "http_status": 200,
                        "tick_count": len(day_rows),
                        "page_count": pages,
                        "market_ids": ",".join(market_ids),
                    })
                    print(f"{day} {board}: {len(day_rows)} ticks across {pages} page(s)")
                    if args.sleep:
                        time.sleep(args.sleep)

                write_month(partition, monthly_rows)
                write_coverage(coverage_path, monthly_coverage)
                print(
                    f"DONE {partition}: {len(monthly_rows)} ticks; "
                    f"{queried_days} weekdays queried; {total_pages} page(s). "
                    f"Coverage: {coverage_path}"
                )
    except KeyboardInterrupt:
        print("Interrupted. Completed monthly partitions are safe to resume.", file=sys.stderr)
        return 130
    except Exception as exc:  # Stop rather than silently producing incomplete partitions.
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
