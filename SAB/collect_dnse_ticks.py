#!/usr/bin/env python3
"""Download raw SAB matched-trade records from DNSE, one Vietnam date at a time."""

from __future__ import annotations

import argparse
import base64
import csv
import gzip
import hashlib
import hmac
import json
import os
import sys
import time
import uuid
from datetime import date, datetime, time as time_of_day, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests

BASE_URL = "https://openapi.dnse.com.vn"
API_PATH = "/price/SAB/trades"
DEFAULT_API_VERSION = "2026-07-23"
DEFAULT_LIMIT = 100
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "data" / "manifest.csv"
MANIFEST_FIELDS = [
    "trade_date",
    "board_id",
    "row_count",
    "page_count",
    "relative_file",
    "retrieved_at_utc",
    "status",
    "sha256",
]


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def make_headers(method: str, path: str, api_key: str, api_secret: str) -> dict[str, str]:
    """Build DNSE HTTP Signature headers using the official documented format."""
    date_header_name = os.getenv("DATE_HEADER", "X-Aux-Date").strip()
    if not date_header_name:
        raise RuntimeError("DATE_HEADER cannot be empty")

    date_value = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S %z")
    nonce = uuid.uuid4().hex
    header_key = date_header_name.lower()

    signing_string = (
        f"(request-target): {method.lower()} {path}\n"
        f"{header_key}: {date_value}\n"
        f"nonce: {nonce}"
    )
    digest = hmac.new(
        api_secret.encode("utf-8"),
        signing_string.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    encoded_signature = quote(base64.b64encode(digest).decode("ascii"), safe="")

    signed_headers = f"(request-target) {header_key}"
    signature_header = (
        f'Signature keyId="{api_key}",algorithm="hmac-sha256",'
        f'headers="{signed_headers}",signature="{encoded_signature}",nonce="{nonce}"'
    )

    return {
        "x-api-key": api_key,
        "X-Signature": signature_header,
        date_header_name: date_value,
        "version": os.getenv("DNSE_API_VERSION", DEFAULT_API_VERSION),
        "Accept": "application/json",
        "User-Agent": "datastocksvietnam-SAB-tick-collector/1.0",
    }


def request_page(
    session: requests.Session,
    params: dict[str, object],
    api_key: str,
    api_secret: str,
    retries: int,
    timeout: float,
) -> dict:
    for attempt in range(retries + 1):
        headers = make_headers("GET", API_PATH, api_key, api_secret)
        try:
            response = session.get(
                BASE_URL + API_PATH,
                params=params,
                headers=headers,
                timeout=timeout,
            )
        except requests.RequestException:
            if attempt >= retries:
                raise
            time.sleep(min(2 ** attempt, 20))
            continue

        if response.status_code == 429 or 500 <= response.status_code < 600:
            if attempt >= retries:
                response.raise_for_status()
            retry_after = response.headers.get("Retry-After", "")
            try:
                delay = float(retry_after)
            except ValueError:
                delay = min(2 ** attempt, 20)
            time.sleep(max(0.5, min(delay, 60)))
            continue

        if not response.ok:
            detail = response.text[:1000]
            raise RuntimeError(
                f"DNSE returned HTTP {response.status_code}: {detail}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError("DNSE returned a non-JSON response") from exc

        if not isinstance(payload, dict):
            raise RuntimeError("Unexpected DNSE response: expected a JSON object")
        return payload

    raise RuntimeError("Request retry loop ended unexpectedly")


def fetch_day(
    session: requests.Session,
    trade_date: date,
    board_id: str,
    api_key: str,
    api_secret: str,
    limit: int,
    retries: int,
    timeout: float,
    delay: float,
) -> tuple[list[dict], int]:
    day_start = datetime(
        trade_date.year, trade_date.month, trade_date.day, 0, 0, 0, tzinfo=VN_TZ
    )
    next_day = trade_date + timedelta(days=1)
    day_end = datetime(
        next_day.year, next_day.month, next_day.day, 0, 0, 0, tzinfo=VN_TZ
    ) - timedelta(seconds=1)

    start_ts = int(day_start.timestamp())
    end_ts = int(day_end.timestamp())
    if end_ts - start_ts >= 86400:
        raise RuntimeError("Internal error: request interval must be under one day")

    rows: list[dict] = []
    page_count = 0
    page_token: str | None = None
    seen_tokens: set[str] = set()

    while True:
        params: dict[str, object] = {
            "boardId": board_id,
            "from": start_ts,
            "to": end_ts,
            "limit": limit,
        }
        if page_token:
            params["nextPageToken"] = page_token

        payload = request_page(
            session, params, api_key, api_secret, retries, timeout
        )
        page_rows = payload.get("trades", [])
        if not isinstance(page_rows, list):
            raise RuntimeError("Unexpected DNSE response: 'trades' is not a list")

        for row in page_rows:
            if not isinstance(row, dict):
                raise RuntimeError("Unexpected DNSE trade record: expected an object")
            rows.append(row)

        page_count += 1
        next_token = payload.get("nextPageToken")
        if not next_token:
            break

        next_token = str(next_token)
        if next_token in seen_tokens:
            raise RuntimeError("DNSE repeated a pagination token; stopping to avoid a loop")
        seen_tokens.add(next_token)
        page_token = next_token
        if delay > 0:
            time.sleep(delay)

    return rows, page_count


def write_daily_file(rows: list[dict], board_id: str, trade_date: date) -> Path:
    output = (
        ROOT
        / "data"
        / "ticks"
        / board_id
        / str(trade_date.year)
        / f"SAB_{trade_date.isoformat()}.jsonl.gz"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")

    try:
        with gzip.open(temporary, "wt", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                if row.get("symbol") != "SAB":
                    raise RuntimeError(
                        f"Unexpected or missing symbol in DNSE response: {row.get('symbol')!r}"
                    )
                if row.get("boardId") != board_id:
                    raise RuntimeError(
                        f"Unexpected or missing board in DNSE response: {row.get('boardId')!r}"
                    )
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
                handle.write(
                    json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
                )
        temporary.replace(output)
    finally:
        if temporary.exists():
            temporary.unlink()

    return output


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def update_manifest(entry: dict[str, str]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    entries: dict[tuple[str, str], dict[str, str]] = {}

    if MANIFEST.exists():
        with MANIFEST.open("r", encoding="utf-8", newline="") as handle:
            for old in csv.DictReader(handle):
                entries[(old["board_id"], old["trade_date"])] = old

    entries[(entry["board_id"], entry["trade_date"])] = entry
    temporary = MANIFEST.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        for key in sorted(entries):
            writer.writerow(entries[key])
    temporary.replace(MANIFEST)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download SAB matched trades from DNSE into compressed daily JSONL files."
    )
    parser.add_argument("--start", required=True, type=date.fromisoformat, help="First date, YYYY-MM-DD")
    parser.add_argument("--end", required=True, type=date.fromisoformat, help="Last date, YYYY-MM-DD (inclusive)")
    parser.add_argument(
        "--board",
        default="G1",
        choices=["G1", "G4", "T1", "T3", "T4", "T6"],
        help="DNSE board ID; separate runs keep each board in its own directory.",
    )
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Page size")
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument("--timeout", type=float, default=45.0)
    parser.add_argument("--delay", type=float, default=0.2, help="Delay between pages, seconds")
    parser.add_argument("--include-weekends", action="store_true")
    parser.add_argument("--overwrite", action="store_true", help="Re-fetch dates whose output file already exists")
    args = parser.parse_args()

    if args.start > args.end:
        parser.error("--start must be on or before --end")
    if args.limit < 1:
        parser.error("--limit must be positive")
    if args.retries < 0:
        parser.error("--retries cannot be negative")
    if args.timeout <= 0 or args.delay < 0:
        parser.error("--timeout must be positive and --delay cannot be negative")
    return args


def main() -> int:
    args = parse_args()
    api_key = required_env("DNSE_API_KEY")
    api_secret = required_env("DNSE_API_SECRET")

    processed = 0
    skipped = 0
    total_rows = 0

    with requests.Session() as session:
        # Work newest-to-oldest so a provider retention boundary does not erase recent progress.
        current = args.end
        while current >= args.start:
            if not args.include_weekends and current.weekday() >= 5:
                current -= timedelta(days=1)
                continue

            output = (
                ROOT
                / "data"
                / "ticks"
                / args.board
                / str(current.year)
                / f"SAB_{current.isoformat()}.jsonl.gz"
            )
            if output.exists() and not args.overwrite:
                skipped += 1
                current -= timedelta(days=1)
                continue

            print(f"[{current.isoformat()}] board={args.board}", flush=True)
            rows, page_count = fetch_day(
                session=session,
                trade_date=current,
                board_id=args.board,
                api_key=api_key,
                api_secret=api_secret,
                limit=args.limit,
                retries=args.retries,
                timeout=args.timeout,
                delay=args.delay,
            )
            if rows:
                saved_path = write_daily_file(rows, args.board, current)
                relative_path = saved_path.relative_to(ROOT).as_posix()
                checksum = sha256_file(saved_path)
                status = "ok"
            else:
                # Record an empty market session in the manifest; do not create empty tick files.
                relative_path = ""
                checksum = ""
                status = "empty"
            entry = {
                "trade_date": current.isoformat(),
                "board_id": args.board,
                "row_count": str(len(rows)),
                "page_count": str(page_count),
                "relative_file": relative_path,
                "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                "status": status,
                "sha256": checksum,
            }
            update_manifest(entry)

            processed += 1
            total_rows += len(rows)
            print(
                f"  rows={len(rows)} pages={page_count} status={status} file={relative_path}",
                flush=True,
            )
            current -= timedelta(days=1)
            if args.delay > 0:
                time.sleep(args.delay)

    print(
        f"Done: processed_days={processed}, skipped_existing={skipped}, "
        f"downloaded_trade_rows={total_rows}, manifest={MANIFEST.relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted. Completed daily files remain on disk.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
