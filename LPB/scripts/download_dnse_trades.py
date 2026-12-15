#!/usr/bin/env python3
"""Download LPB historical matched trades from DNSE into daily gzip JSONL files.

Credentials are read only from environment variables:
  DNSE_API_KEY
  DNSE_API_SECRET
  DNSE_API_VERSION (optional; defaults to 2026-07-23)

The official DNSE Python SDK signs each request. Each API query is restricted
to one Vietnam-local calendar day, and all continuation pages are fetched.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import logging
import os
import sys
import time
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dnse import DNSEClient

SYMBOL = "LPB"
EARLIEST_LISTING_DATE = date(2017, 10, 5)
VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PROJECT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_DIR / "data"
MANIFEST_PATH = DATA_DIR / "coverage.csv"
MANIFEST_FIELDS = [
    "date",
    "symbol",
    "board_id",
    "status",
    "trade_count",
    "page_count",
    "file",
    "fetched_at_utc",
    "error",
]


def parse_iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date {value!r}; expected YYYY-MM-DD"
        ) from exc


def day_epoch_bounds(day: date) -> tuple[int, int]:
    """Return the full local calendar day as Unix timestamps.

    DNSE documents a maximum one-day interval per history-trades request.
    Using local midnight through 23:59:59 stays within that limit.
    """
    start = datetime.combine(day, dt_time.min, tzinfo=VIETNAM_TZ)
    end = datetime.combine(day, dt_time(23, 59, 59), tzinfo=VIETNAM_TZ)
    return int(start.timestamp()), int(end.timestamp())


def load_manifest() -> dict[tuple[str, str], dict[str, str]]:
    if not MANIFEST_PATH.exists():
        return {}
    rows: dict[tuple[str, str], dict[str, str]] = {}
    with MANIFEST_PATH.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            rows[(row.get("date", ""), row.get("board_id", ""))] = row
    return rows


def save_manifest(rows: dict[tuple[str, str], dict[str, str]]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = MANIFEST_PATH.with_suffix(".csv.tmp")
    ordered = sorted(rows.values(), key=lambda r: (r["date"], r["board_id"]))
    with temp_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(ordered)
    temp_path.replace(MANIFEST_PATH)


def output_path(day: date, board_id: str) -> Path:
    return (
        DATA_DIR
        / "raw"
        / f"year={day.year:04d}"
        / f"month={day.month:02d}"
        / f"{SYMBOL}_{day.isoformat()}_{board_id}.jsonl.gz"
    )


def parse_response_body(body: Any) -> dict[str, Any]:
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"DNSE returned non-JSON response: {body[:300]}") from exc
    if not isinstance(body, dict):
        raise RuntimeError(f"Unexpected DNSE response type: {type(body).__name__}")
    return body


def request_page(
    client: DNSEClient,
    board_id: str,
    from_ts: int,
    to_ts: int,
    limit: int,
    order: str,
    page_token: str | None,
    max_retries: int,
) -> tuple[int, Any]:
    transient_statuses = {429, 500, 502, 503, 504}
    for attempt in range(max_retries + 1):
        try:
            status, body = client.get_trades(
                symbol=SYMBOL,
                board_id=board_id,
                from_date=from_ts,
                to_date=to_ts,
                limit=limit,
                order=order,
                next_page_token=page_token,
                dry_run=False,
            )
        except Exception:
            if attempt >= max_retries:
                raise
            delay = min(30.0, 1.5 ** (attempt + 1))
            logging.warning("Request exception; retrying in %.1fs", delay)
            time.sleep(delay)
            continue

        if status not in transient_statuses or attempt >= max_retries:
            return status, body

        delay = min(30.0, 1.5 ** (attempt + 1))
        logging.warning("DNSE HTTP %s; retrying in %.1fs", status, delay)
        time.sleep(delay)

    raise RuntimeError("Retry loop ended unexpectedly")


def fetch_day_board(
    client: DNSEClient,
    day: date,
    board_id: str,
    limit: int,
    order: str,
    sleep_seconds: float,
    max_retries: int,
) -> tuple[list[dict[str, Any]], int]:
    from_ts, to_ts = day_epoch_bounds(day)
    page_token: str | None = None
    seen_tokens: set[str] = set()
    records: list[dict[str, Any]] = []
    page_count = 0

    while True:
        status, raw_body = request_page(
            client=client,
            board_id=board_id,
            from_ts=from_ts,
            to_ts=to_ts,
            limit=limit,
            order=order,
            page_token=page_token,
            max_retries=max_retries,
        )
        if status != 200:
            detail = str(raw_body)
            raise RuntimeError(f"DNSE HTTP {status}: {detail[:500]}")

        body = parse_response_body(raw_body)
        trades = body.get("trades", [])
        if not isinstance(trades, list):
            raise RuntimeError("DNSE response field 'trades' is not a list")

        for trade in trades:
            if not isinstance(trade, dict):
                raise RuntimeError("DNSE returned a non-object trade row")
            records.append(trade)

        page_count += 1
        next_token = body.get("nextPageToken")
        if not next_token:
            break

        next_token = str(next_token)
        if next_token in seen_tokens:
            raise RuntimeError("DNSE repeated a nextPageToken; stopping to avoid an infinite loop")
        seen_tokens.add(next_token)
        page_token = next_token
        if page_count >= 10000:
            raise RuntimeError("Exceeded 10,000 pages for one day/board")
        if sleep_seconds:
            time.sleep(sleep_seconds)

    return records, page_count


def write_jsonl_gzip(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as compressed:
            for record in records:
                line = json.dumps(
                    record,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    sort_keys=True,
                ).encode("utf-8")
                compressed.write(line + b"\n")
    temp_path.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Download DNSE historical LPB trades.")
    parser.add_argument("--start", type=parse_iso_date, default=EARLIEST_LISTING_DATE)
    parser.add_argument("--end", type=parse_iso_date, default=datetime.now(VIETNAM_TZ).date())
    parser.add_argument(
        "--boards",
        default="G1,G4,T1,T3,T4,T6",
        help="Comma-separated DNSE board IDs (default: all documented boards).",
    )
    parser.add_argument("--limit", type=int, default=100, help="Page size (default: 100).")
    parser.add_argument("--order", choices=("ASC", "DESC"), default="ASC")
    parser.add_argument("--sleep", type=float, default=0.25, help="Delay between pages.")
    parser.add_argument("--max-retries", type=int, default=5)
    parser.add_argument("--overwrite", action="store_true", help="Re-fetch existing day/board files.")
    parser.add_argument("--log-level", default="INFO", choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )

    if args.start < EARLIEST_LISTING_DATE:
        parser.error(f"LPB did not begin trading before {EARLIEST_LISTING_DATE.isoformat()}.")
    if args.end < args.start:
        parser.error("--end must be on or after --start")
    if args.limit < 1 or args.limit > 1000:
        parser.error("--limit must be between 1 and 1000")
    if args.sleep < 0 or args.max_retries < 0:
        parser.error("--sleep and --max-retries cannot be negative")

    api_key = os.getenv("DNSE_API_KEY", "").strip()
    api_secret = os.getenv("DNSE_API_SECRET", "").strip()
    if not api_key or not api_secret:
        parser.error("Set DNSE_API_KEY and DNSE_API_SECRET in your local environment.")

    boards = [item.strip().upper() for item in args.boards.split(",") if item.strip()]
    if not boards:
        parser.error("Provide at least one board ID with --boards.")

    client = DNSEClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url=os.getenv("DNSE_BASE_URL", "https://openapi.dnse.com.vn").rstrip("/"),
        api_version=os.getenv("DNSE_API_VERSION", "2026-07-23"),
    )

    manifest = load_manifest()
    day = args.start
    processed = 0
    saved_trades = 0
    errors = 0

    while day <= args.end:
        # Weekends have no exchange session. Public holidays are still queried;
        # a successful empty response is recorded as "empty" in coverage.csv.
        if day.weekday() < 5:
            for board_id in boards:
                path = output_path(day, board_id)
                key = (day.isoformat(), board_id)
                previous = manifest.get(key)

                if (
                    path.exists()
                    and not args.overwrite
                    and previous
                    and previous.get("status") in {"ok", "empty"}
                ):
                    logging.info("SKIP %s %s (already downloaded)", day, board_id)
                    continue

                fetched_at = datetime.now(timezone.utc).isoformat()
                try:
                    records, pages = fetch_day_board(
                        client=client,
                        day=day,
                        board_id=board_id,
                        limit=args.limit,
                        order=args.order,
                        sleep_seconds=args.sleep,
                        max_retries=args.max_retries,
                    )
                    write_jsonl_gzip(path, records)
                    status = "ok" if records else "empty"
                    row = {
                        "date": day.isoformat(),
                        "symbol": SYMBOL,
                        "board_id": board_id,
                        "status": status,
                        "trade_count": str(len(records)),
                        "page_count": str(pages),
                        "file": path.relative_to(PROJECT_DIR).as_posix(),
                        "fetched_at_utc": fetched_at,
                        "error": "",
                    }
                    saved_trades += len(records)
                    logging.info(
                        "%s %s: %s trades across %s page(s)",
                        day,
                        board_id,
                        len(records),
                        pages,
                    )
                except Exception as exc:
                    errors += 1
                    row = {
                        "date": day.isoformat(),
                        "symbol": SYMBOL,
                        "board_id": board_id,
                        "status": "error",
                        "trade_count": "0",
                        "page_count": "0",
                        "file": "",
                        "fetched_at_utc": fetched_at,
                        "error": str(exc)[:500],
                    }
                    logging.error("%s %s failed: %s", day, board_id, exc)

                manifest[key] = row
                save_manifest(manifest)
                processed += 1
                if args.sleep:
                    time.sleep(args.sleep)
        day += timedelta(days=1)

    logging.info(
        "Finished: %s day/board checks, %s trades fetched in this run, %s errors. Coverage: %s",
        processed,
        saved_trades,
        errors,
        MANIFEST_PATH,
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
