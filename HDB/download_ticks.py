#!/usr/bin/env python3
"""Download HDB matched-trade records from DNSE OpenAPI.

Credentials are read from DNSE_API_KEY and DNSE_API_SECRET environment
variables only. Raw provider records are stored as monthly compressed JSONL.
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
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dnse import DNSEClient

SYMBOL = "HDB"
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT = BASE_DIR / "data"
MANIFEST = BASE_DIR / "metadata" / "coverage.csv"
DEFAULT_START = date(2018, 1, 5)
DEFAULT_API_VERSION = "2026-07-23"
SUPPORTED_BOARDS = ("G1", "G4", "T1", "T3", "T4", "T6")
MANIFEST_FIELDS = [
    "date", "symbol", "board", "status", "records", "pages",
    "file", "downloaded_at_utc", "error",
]


class DNSERequestError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date {value!r}; expected YYYY-MM-DD"
        ) from exc


def current_vietnam_date() -> date:
    return datetime.now(VN_TZ).date()


def day_epoch_bounds(day: date) -> tuple[int, int]:
    start = datetime.combine(day, dt_time.min, tzinfo=VN_TZ)
    end = datetime.combine(day + timedelta(days=1), dt_time.min, tzinfo=VN_TZ) - timedelta(seconds=1)
    return int(start.timestamp()), int(end.timestamp())


def response_dict(status: int, body: Any) -> dict[str, Any]:
    if status != 200:
        if isinstance(body, dict):
            detail = body.get("message") or body.get("code") or "DNSE request rejected"
        else:
            detail = "DNSE request rejected"
        raise DNSERequestError(status, f"HTTP {status}: {str(detail)[:300]}")

    if isinstance(body, bytes):
        body = body.decode("utf-8")
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError("DNSE returned a non-JSON response") from exc
    if not isinstance(body, dict):
        raise RuntimeError(f"Unexpected DNSE response type: {type(body).__name__}")
    return body


def fetch_day(
    client: DNSEClient,
    trade_date: date,
    board: str,
    limit: int,
    pause: float,
    retries: int,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch one Vietnam calendar day and follow every DNSE page token."""
    start_ts, end_ts = day_epoch_bounds(trade_date)
    rows: list[dict[str, Any]] = []
    pages = 0
    page_token: str | None = None
    seen_tokens: set[str] = set()

    while True:
        last_error: Exception | None = None
        payload: dict[str, Any] | None = None
        for attempt in range(retries + 1):
            try:
                status, body = client.get_trades(
                    symbol=SYMBOL,
                    board_id=board,
                    from_date=start_ts,
                    to_date=end_ts,
                    limit=limit,
                    order="ASC",
                    next_page_token=page_token,
                    dry_run=False,
                )
                payload = response_dict(status, body)
                break
            except DNSERequestError as exc:
                last_error = exc
                if exc.status in (401, 403):
                    raise
                if exc.status not in (408, 425, 429, 500, 502, 503, 504) or attempt >= retries:
                    raise
            except Exception as exc:
                last_error = exc
                if attempt >= retries:
                    raise

            delay = min(60.0, max(1.0, 2.0 ** attempt))
            print(
                f"Retry {attempt + 1}/{retries} for {trade_date} {board}; "
                f"sleeping {delay:.0f}s",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)

        if payload is None:
            raise RuntimeError(f"DNSE request failed: {last_error}")

        batch = payload.get("trades", [])
        if not isinstance(batch, list):
            raise RuntimeError(f"DNSE returned an invalid trades list for {trade_date} {board}")

        for row in batch:
            if not isinstance(row, dict):
                continue
            returned_symbol = row.get("symbol")
            returned_board = row.get("boardId")
            if returned_symbol != SYMBOL:
                raise RuntimeError(f"Unexpected symbol in response: {returned_symbol!r}")
            if returned_board != board:
                raise RuntimeError(f"Unexpected board in response: {returned_board!r}")
            raw_time = row.get("time")
            if not isinstance(raw_time, str):
                raise RuntimeError("DNSE trade record is missing its time field")
            try:
                parsed_time = datetime.strptime(raw_time, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError as exc:
                raise RuntimeError(f"Unparseable DNSE trade time: {raw_time!r}") from exc
            if parsed_time.date() != trade_date:
                raise RuntimeError(
                    f"Trade time {raw_time!r} falls outside requested date {trade_date.isoformat()}"
                )
            rows.append(row)

        pages += 1
        token = payload.get("nextPageToken")
        if not token:
            break
        token = str(token)
        if token in seen_tokens:
            raise RuntimeError(f"DNSE repeated nextPageToken for {trade_date} {board}")
        seen_tokens.add(token)
        page_token = token
        if pause:
            time.sleep(pause)

    rows.sort(key=lambda item: str(item.get("time", "")))
    unique_rows: list[dict[str, Any]] = []
    fingerprints: set[str] = set()
    for row in rows:
        fingerprint = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        if fingerprint not in fingerprints:
            fingerprints.add(fingerprint)
            unique_rows.append(row)
    return unique_rows, pages


def output_path(board: str, day: date, output_root: Path) -> Path:
    return output_root / str(day.year) / f"HDB_{board}_{day.year}-{day.month:02d}.jsonl.gz"


def append_monthly_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    """Append one gzip member per date; concatenated gzip members are valid gzip."""
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "at", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def load_completed() -> set[tuple[str, str]]:
    """Skip only provider-confirmed successful/empty dates; errors are retried."""
    completed: set[tuple[str, str]] = set()
    if not MANIFEST.exists():
        return completed
    with MANIFEST.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row.get("date", ""), row.get("board", ""))
            if row.get("status") in ("OK", "EMPTY"):
                completed.add(key)
            elif row.get("status") == "ERROR":
                completed.discard(key)
    return completed


def append_manifest(entry: dict[str, str]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    exists = MANIFEST.exists() and MANIFEST.stat().st_size > 0
    with MANIFEST.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(entry)


def each_month(start: date, end: date):
    cursor = date(start.year, start.month, 1)
    final = date(end.year, end.month, 1)
    while cursor <= final:
        yield cursor.year, cursor.month
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)


def weekdays_in_month(year: int, month: int, start: date, end: date):
    first = max(date(year, month, 1), start)
    last = min(date(year, month, monthrange(year, month)[1]), end)
    current = first
    while current <= last:
        if current.weekday() < 5:
            yield current
        current += timedelta(days=1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download HDB historical DNSE execution ticks as monthly compressed JSONL."
    )
    parser.add_argument("--start", type=parse_date, default=DEFAULT_START)
    parser.add_argument("--end", type=parse_date, default=current_vietnam_date())
    parser.add_argument(
        "--boards",
        default=",".join(SUPPORTED_BOARDS),
        help="Comma-separated DNSE boards; default: all documented HDB boards",
    )
    parser.add_argument("--limit", type=int, default=100, help="Rows per API page")
    parser.add_argument("--pause", type=float, default=0.2, help="Pause between pages/requests in seconds")
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.start > args.end:
        print("ERROR: --start must be on or before --end.", file=sys.stderr)
        return 2
    if args.limit < 1 or args.pause < 0 or args.retries < 0:
        print("ERROR: --limit must be positive; --pause and --retries cannot be negative.", file=sys.stderr)
        return 2

    api_key = os.getenv("DNSE_API_KEY", "").strip()
    api_secret = os.getenv("DNSE_API_SECRET", "").strip()
    if not api_key or not api_secret:
        print(
            "ERROR: Set DNSE_API_KEY and DNSE_API_SECRET as environment variables "
            "or GitHub Actions secrets. Never hard-code them.",
            file=sys.stderr,
        )
        return 2

    boards = [item.strip().upper() for item in args.boards.split(",") if item.strip()]
    invalid = sorted(set(boards) - set(SUPPORTED_BOARDS))
    if invalid or not boards:
        print(f"ERROR: Unsupported or missing board IDs: {invalid or 'none'}", file=sys.stderr)
        return 2
    boards = list(dict.fromkeys(boards))

    client = DNSEClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url="https://openapi.dnse.com.vn",
        api_version=os.getenv("DNSE_API_VERSION", DEFAULT_API_VERSION),
    )

    completed = load_completed()
    total_rows = total_errors = total_skipped = queried = 0

    for year, month in each_month(args.start, args.end):
        for board in boards:
            for day in weekdays_in_month(year, month, args.start, args.end):
                key = (day.isoformat(), board)
                if key in completed:
                    total_skipped += 1
                    continue
                try:
                    rows, pages = fetch_day(
                        client, day, board, args.limit, args.pause, args.retries
                    )
                    destination = output_path(board, day, args.output)
                    append_monthly_jsonl(destination, rows)
                    status = "OK" if rows else "EMPTY"
                    file_value = str(destination)
                    try:
                        file_value = destination.relative_to(BASE_DIR).as_posix()
                    except ValueError:
                        pass
                    append_manifest({
                        "date": day.isoformat(),
                        "symbol": SYMBOL,
                        "board": board,
                        "status": status,
                        "records": str(len(rows)),
                        "pages": str(pages),
                        "file": file_value,
                        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                        "error": "",
                    })
                    completed.add(key)
                    total_rows += len(rows)
                    queried += 1
                    print(
                        f"{day} {board}: {len(rows)} trades / {pages} page(s) [{status}]",
                        flush=True,
                    )
                except DNSERequestError as exc:
                    total_errors += 1
                    append_manifest({
                        "date": day.isoformat(), "symbol": SYMBOL, "board": board,
                        "status": "ERROR", "records": "0", "pages": "0", "file": "",
                        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                        "error": str(exc)[:500],
                    })
                    print(f"ERROR {day} {board}: {exc}", file=sys.stderr, flush=True)
                    if exc.status in (401, 403):
                        print("Stopping: DNSE authentication/permission failed.", file=sys.stderr)
                        return 1
                except Exception as exc:
                    total_errors += 1
                    append_manifest({
                        "date": day.isoformat(), "symbol": SYMBOL, "board": board,
                        "status": "ERROR", "records": "0", "pages": "0", "file": "",
                        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                        "error": f"{type(exc).__name__}: {exc}"[:500],
                    })
                    print(f"ERROR {day} {board}: {type(exc).__name__}", file=sys.stderr, flush=True)
                if args.pause:
                    time.sleep(args.pause)

    print(
        f"Finished HDB: queried={queried}, skipped_completed={total_skipped}, "
        f"records={total_rows}, errors={total_errors}. Manifest: {MANIFEST}",
        flush=True,
    )
    return 1 if total_errors else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted. Completed monthly partitions and coverage rows are retained.", file=sys.stderr)
        raise SystemExit(130)
