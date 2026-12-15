#!/usr/bin/env python3
"""Download GVR execution ticks from the DNSE OpenAPI.

Credentials are read only from DNSE_API_KEY and DNSE_API_SECRET.
Raw responses are kept as daily compressed JSONL partitions, one board per file.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import sys
import time
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dnse import DNSEClient

SYMBOL = "GVR"
LISTING_DATE = date(2020, 3, 17)
SUPPORTED_BOARDS = ("G1", "G4", "T1", "T3", "T4", "T6")
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent
DEFAULT_OUTPUT = BASE_DIR / "data" / "raw" / "dnse" / "trades"
MANIFEST = BASE_DIR / "metadata" / "coverage.csv"
MANIFEST_FIELDS = [
    "date", "symbol", "board", "market_ids", "status", "records", "pages",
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


def day_epoch_bounds(trade_date: date) -> tuple[int, int]:
    start = datetime.combine(trade_date, dt_time.min, tzinfo=VN_TZ)
    end = datetime.combine(
        trade_date + timedelta(days=1), dt_time.min, tzinfo=VN_TZ
    ) - timedelta(seconds=1)
    return int(start.timestamp()), int(end.timestamp())


def response_dict(status: int, body: Any) -> dict[str, Any]:
    if status != 200:
        detail = "DNSE request rejected"
        if isinstance(body, dict):
            detail = str(body.get("message") or body.get("code") or detail)
        raise DNSERequestError(status, f"HTTP {status}: {detail[:300]}")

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
) -> tuple[list[dict[str, Any]], int, list[str]]:
    """Fetch one Vietnam calendar day and follow every pagination token."""
    start_ts, end_ts = day_epoch_bounds(trade_date)
    rows: list[dict[str, Any]] = []
    pages = 0
    page_token: str | None = None
    seen_tokens: set[str] = set()

    while True:
        payload: dict[str, Any] | None = None
        last_error: Exception | None = None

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
                )
                payload = response_dict(status, body)
                break
            except DNSERequestError as exc:
                last_error = exc
                if exc.status in (401, 403):
                    raise
                if exc.status not in (408, 425, 429, 500, 502, 503, 504):
                    raise
                if attempt >= retries:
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
            raise RuntimeError(
                f"DNSE returned an invalid trades list for {trade_date} {board}"
            )

        for row in batch:
            if not isinstance(row, dict):
                continue
            returned_symbol = row.get("symbol")
            returned_board = row.get("boardId")
            if returned_symbol not in (None, SYMBOL):
                raise RuntimeError(f"Unexpected symbol in response: {returned_symbol!r}")
            if returned_board not in (None, board):
                raise RuntimeError(f"Unexpected board in response: {returned_board!r}")
            rows.append(row)

        pages += 1
        token = payload.get("nextPageToken")
        if not token:
            break
        token = str(token)
        if token in seen_tokens:
            raise RuntimeError(
                f"DNSE repeated nextPageToken for {trade_date} {board}"
            )
        seen_tokens.add(token)
        page_token = token
        if pause:
            time.sleep(pause)

    # Remove only byte-for-byte equivalent provider records; do not collapse
    # distinct prints that happen to share timestamp, price, and quantity.
    rows.sort(key=lambda item: str(item.get("time", "")))
    unique_rows: list[dict[str, Any]] = []
    fingerprints: set[str] = set()
    for row in rows:
        fingerprint = json.dumps(
            row, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        if fingerprint not in fingerprints:
            fingerprints.add(fingerprint)
            unique_rows.append(row)

    market_ids = sorted({
        str(row["marketId"]) for row in unique_rows if row.get("marketId")
    })
    return unique_rows, pages, market_ids


def output_path(board: str, trade_date: date, output_root: Path) -> Path:
    return (
        output_root
        / f"year={trade_date.year}"
        / f"GVR_{trade_date.isoformat()}_{board}.jsonl.gz"
    )


def write_gzip_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(temp_path, "wt", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(
                json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
            )
    temp_path.replace(path)


def manifest_file_value(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def append_manifest(entry: dict[str, str]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    exists = MANIFEST.exists() and MANIFEST.stat().st_size > 0
    with MANIFEST.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(entry)


def load_completed() -> set[tuple[str, str]]:
    """Skip successful/empty dates, but retry dates marked ERROR."""
    latest: dict[tuple[str, str], dict[str, str]] = {}
    if not MANIFEST.exists():
        return set()

    with MANIFEST.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row.get("date", ""), row.get("board", ""))
            latest[key] = row

    completed: set[tuple[str, str]] = set()
    for key, row in latest.items():
        if row.get("status") == "EMPTY":
            completed.add(key)
        elif row.get("status") == "OK" and row.get("file"):
            file_path = Path(row["file"])
            if not file_path.is_absolute():
                file_path = REPO_ROOT / file_path
            if file_path.exists() and file_path.stat().st_size > 0:
                completed.add(key)
    return completed


def weekdays(start: date, end: date):
    current = start
    while current <= end:
        if current.weekday() < 5:
            yield current
        current += timedelta(days=1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download GVR historical DNSE execution ticks."
    )
    parser.add_argument("--start", type=parse_date, default=LISTING_DATE)
    parser.add_argument("--end", type=parse_date, default=current_vietnam_date())
    parser.add_argument(
        "--boards",
        default=",".join(SUPPORTED_BOARDS),
        help="Comma-separated DNSE boards; default: G1,G4,T1,T3,T4,T6",
    )
    parser.add_argument("--limit", type=int, default=1000, help="Rows per API page")
    parser.add_argument("--pause", type=float, default=0.15, help="Pause between requests/pages")
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download dates already marked OK/EMPTY in the coverage manifest",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.start < LISTING_DATE:
        print(
            f"ERROR: GVR began trading on {LISTING_DATE}; "
            f"--start cannot be earlier.",
            file=sys.stderr,
        )
        return 2
    if args.start > args.end:
        print("ERROR: --start must be on or before --end.", file=sys.stderr)
        return 2
    if args.limit < 1 or args.pause < 0 or args.retries < 0:
        print(
            "ERROR: --limit must be positive; --pause and --retries cannot be negative.",
            file=sys.stderr,
        )
        return 2

    api_key = os.getenv("DNSE_API_KEY", "").strip()
    api_secret = os.getenv("DNSE_API_SECRET", "").strip()
    if not api_key or not api_secret:
        print(
            "ERROR: Set DNSE_API_KEY and DNSE_API_SECRET as environment variables "
            "or GitHub Actions secrets. Do not hard-code credentials.",
            file=sys.stderr,
        )
        return 2

    boards = list(dict.fromkeys(
        item.strip().upper() for item in args.boards.split(",") if item.strip()
    ))
    invalid = sorted(set(boards) - set(SUPPORTED_BOARDS))
    if not boards or invalid:
        print(
            f"ERROR: Unsupported or missing boards: {invalid or 'none'}; "
            f"supported: {','.join(SUPPORTED_BOARDS)}",
            file=sys.stderr,
        )
        return 2

    client = DNSEClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url="https://openapi.dnse.com.vn",
        api_version=os.getenv("DNSE_API_VERSION", "2026-07-23"),
    )

    completed = load_completed()
    total_records = total_pages = total_errors = total_skipped = total_queried = 0

    try:
        for trade_date in weekdays(args.start, args.end):
            for board in boards:
                key = (trade_date.isoformat(), board)
                if not args.force and key in completed:
                    total_skipped += 1
                    continue

                try:
                    rows, pages, market_ids = fetch_day(
                        client, trade_date, board, args.limit, args.pause, args.retries
                    )
                    path = output_path(board, trade_date, args.output)
                    file_value = ""
                    status_value = "EMPTY"
                    if rows:
                        write_gzip_jsonl(path, rows)
                        file_value = manifest_file_value(path)
                        status_value = "OK"

                    append_manifest({
                        "date": trade_date.isoformat(),
                        "symbol": SYMBOL,
                        "board": board,
                        "market_ids": ",".join(market_ids),
                        "status": status_value,
                        "records": str(len(rows)),
                        "pages": str(pages),
                        "file": file_value,
                        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                        "error": "",
                    })
                    total_records += len(rows)
                    total_pages += pages
                    total_queried += 1
                    print(
                        f"{trade_date} {board}: {len(rows)} trades / "
                        f"{pages} page(s) [{status_value}]",
                        flush=True,
                    )
                except DNSERequestError as exc:
                    total_errors += 1
                    append_manifest({
                        "date": trade_date.isoformat(),
                        "symbol": SYMBOL,
                        "board": board,
                        "market_ids": "",
                        "status": "ERROR",
                        "records": "0",
                        "pages": "0",
                        "file": "",
                        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                        "error": str(exc)[:500],
                    })
                    print(
                        f"ERROR {trade_date} {board}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    if exc.status in (401, 403):
                        print(
                            "Stopping: DNSE authentication/permission failed.",
                            file=sys.stderr,
                        )
                        return 1
                except Exception as exc:
                    total_errors += 1
                    append_manifest({
                        "date": trade_date.isoformat(),
                        "symbol": SYMBOL,
                        "board": board,
                        "market_ids": "",
                        "status": "ERROR",
                        "records": "0",
                        "pages": "0",
                        "file": "",
                        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                        "error": f"{type(exc).__name__}: request failed",
                    })
                    print(
                        f"ERROR {trade_date} {board}: request failed ({type(exc).__name__})",
                        file=sys.stderr,
                        flush=True,
                    )

                if args.pause:
                    time.sleep(args.pause)

    except KeyboardInterrupt:
        print(
            "Interrupted. Completed daily files and coverage rows are retained; "
            "rerun the same command to resume.",
            file=sys.stderr,
        )
        return 130

    print(
        f"Finished GVR: queried={total_queried}, skipped_completed={total_skipped}, "
        f"records={total_records}, pages={total_pages}, errors={total_errors}. "
        f"Manifest: {MANIFEST}",
        flush=True,
    )
    return 1 if total_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
