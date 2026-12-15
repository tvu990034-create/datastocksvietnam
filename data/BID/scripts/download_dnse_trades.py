#!/usr/bin/env python3
"""Read-only BID historical trade downloader for DNSE OpenAPI."""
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
from datetime import date, datetime, time as day_time, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit
from uuid import uuid4

import requests

BASE_URL = "https://openapi.dnse.com.vn"
SYMBOL = "BID"
LISTING_DATE = date(2014, 1, 24)
VN_TZ = timezone(timedelta(hours=7))
DATE_HEADER = os.getenv("DNSE_DATE_HEADER", "X-Aux-Date")
API_VERSION = os.getenv("DNSE_API_VERSION", "2026-07-23")
ROOT = Path(__file__).resolve().parents[1]
TRADES_DIR = ROOT / "trades"
MANIFEST = ROOT / "logs" / "download_manifest.csv"
MANIFEST_FIELDS = ["date", "symbol", "board", "status", "records", "pages", "file", "detail"]


def signed_headers(method: str, path: str, api_key: str, api_secret: str) -> dict[str, str]:
    """Build one fresh HMAC-SHA256 signature using the official DNSE SDK format."""
    date_value = format_datetime(datetime.now(timezone.utc), usegmt=False)
    nonce = uuid4().hex
    date_header = DATE_HEADER.lower()
    signing_text = (
        f"(request-target): {method.lower()} {path}\n"
        f"{date_header}: {date_value}\n"
        f"nonce: {nonce}"
    )
    digest = hmac.new(
        api_secret.encode("utf-8"), signing_text.encode("utf-8"), hashlib.sha256
    ).digest()
    signature = quote(base64.b64encode(digest).decode("ascii"), safe="")
    authorization = (
        f'Signature keyId="{api_key}",algorithm="hmac-sha256",'
        f'headers="(request-target) {date_header}",signature="{signature}",nonce="{nonce}"'
    )
    return {
        "X-API-Key": api_key,
        "X-Signature": authorization,
        DATE_HEADER: date_value,
        "version": API_VERSION,
        "Accept": "application/json",
        "User-Agent": "datastocksvietnam-bid-ingestor/1.0",
    }


def retry_delay(response: requests.Response | None, attempt: int) -> float:
    if response is not None:
        raw = response.headers.get("Retry-After")
        if raw:
            try:
                return min(max(float(raw), 1.0), 120.0)
            except ValueError:
                pass
    return min(2 ** attempt, 30)


def fetch_day(
    session: requests.Session,
    day: date,
    board: str,
    api_key: str,
    api_secret: str,
    limit: int,
    delay: float,
    retries: int,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch all pages for one Vietnam calendar day."""
    start = datetime.combine(day, day_time.min, tzinfo=VN_TZ)
    end = start + timedelta(days=1) - timedelta(seconds=1)
    base_params: dict[str, Any] = {
        "from": int(start.timestamp()),
        "to": int(end.timestamp()),
        "limit": limit,
    }
    # ALL omits boardId and retains each trade's returned boardId.
    if board != "ALL":
        base_params["boardId"] = board

    endpoint = f"{BASE_URL}/price/{SYMBOL}/trades"
    all_rows: list[dict[str, Any]] = []
    token: str | None = None
    seen_tokens: set[str] = set()
    pages = 0

    while True:
        params = dict(base_params)
        if token:
            params["nextPageToken"] = token

        prepared = requests.Request("GET", endpoint, params=params).prepare()
        if not prepared.url:
            raise RuntimeError("Could not prepare DNSE request URL")
        # The official DNSE Python OpenAPI SDK signs the endpoint path,
        # while query parameters are sent separately.
        request_path = urlsplit(prepared.url).path

        response: requests.Response | None = None
        for attempt in range(retries + 1):
            prepared.headers.update(
                signed_headers("GET", request_path, api_key, api_secret)
            )
            try:
                response = session.send(prepared, timeout=(10, 60))
            except requests.RequestException:
                if attempt >= retries:
                    raise
                time.sleep(min(2 ** attempt, 30))
                continue

            if response.status_code == 429 or response.status_code in (408, 500, 502, 503, 504):
                if attempt >= retries:
                    response.raise_for_status()
                time.sleep(retry_delay(response, attempt))
                continue
            response.raise_for_status()
            break

        if response is None:
            raise RuntimeError("DNSE returned no HTTP response")
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError("Unexpected DNSE response: expected a JSON object")
        batch = payload.get("trades", [])
        if not isinstance(batch, list):
            raise RuntimeError("Unexpected DNSE response: trades is not a list")
        all_rows.extend(item for item in batch if isinstance(item, dict))
        pages += 1

        next_token = payload.get("nextPageToken")
        if not next_token:
            break
        next_token = str(next_token)
        if next_token in seen_tokens:
            raise RuntimeError("DNSE repeated nextPageToken; stopping pagination safely")
        seen_tokens.add(next_token)
        token = next_token
        if delay:
            time.sleep(delay)

    all_rows.sort(key=lambda item: str(item.get("time", "")))
    unique: list[dict[str, Any]] = []
    fingerprints: set[str] = set()
    for item in all_rows:
        fingerprint = json.dumps(
            item, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        if fingerprint not in fingerprints:
            fingerprints.add(fingerprint)
            unique.append(item)
    return unique, pages


def read_latest_manifest_statuses() -> dict[tuple[str, str], str]:
    latest: dict[tuple[str, str], str] = {}
    if not MANIFEST.exists():
        return latest
    with MANIFEST.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            key = (row.get("date", ""), row.get("board", ""))
            if all(key):
                latest[key] = row.get("status", "")
    return latest


def append_manifest(row: dict[str, Any]) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    write_header = not MANIFEST.exists() or MANIFEST.stat().st_size == 0
    with MANIFEST.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def write_day(day: date, board: str, rows: list[dict[str, Any]]) -> Path:
    directory = TRADES_DIR / f"year={day.year}"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{SYMBOL}_{day.isoformat()}_{board}.jsonl.gz"
    temporary = target.with_suffix(target.suffix + ".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8", newline="") as handle:
        for item in rows:
            handle.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")
    os.replace(temporary, target)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download BID historical matched trades from DNSE (read-only)."
    )
    parser.add_argument("--start", type=date.fromisoformat, default=LISTING_DATE)
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    parser.add_argument(
        "--board", default="ALL",
        choices=["ALL", "G1", "G4", "T1", "T3", "T4", "T6"],
        help="ALL omits boardId and retains the boardId returned on each trade.",
    )
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--retries", type=int, default=4)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.start < LISTING_DATE:
        parser.error(f"BID began trading on HOSE on {LISTING_DATE}; --start cannot be earlier.")
    if args.end < args.start:
        parser.error("--end must be on or after --start")
    if args.limit < 1 or args.retries < 0 or args.delay < 0:
        parser.error("--limit must be positive; --retries and --delay cannot be negative")

    api_key = os.getenv("DNSE_API_KEY")
    api_secret = os.getenv("DNSE_API_SECRET")
    if not api_key or not api_secret:
        sys.exit("Missing DNSE_API_KEY or DNSE_API_SECRET environment variables.")

    completed = read_latest_manifest_statuses()
    session = requests.Session()
    current = args.start

    while current <= args.end:
        key = (current.isoformat(), args.board)
        if not args.force and completed.get(key) in {"OK", "EMPTY", "NON_TRADING_DAY"}:
            current += timedelta(days=1)
            continue

        if current.weekday() >= 5:
            append_manifest({
                "date": current.isoformat(), "symbol": SYMBOL, "board": args.board,
                "status": "NON_TRADING_DAY", "records": 0, "pages": 0,
                "file": "", "detail": "Weekend skipped; not queried.",
            })
            current += timedelta(days=1)
            continue

        try:
            rows, pages = fetch_day(
                session, current, args.board, api_key, api_secret,
                args.limit, args.delay, args.retries,
            )
            output_path = write_day(current, args.board, rows) if rows else None
            relative_path = str(output_path.relative_to(ROOT)) if output_path else ""
            status = "OK" if rows else "EMPTY"
            append_manifest({
                "date": current.isoformat(), "symbol": SYMBOL, "board": args.board,
                "status": status, "records": len(rows), "pages": pages,
                "file": relative_path, "detail": "",
            })
            print(f"{current}: {len(rows):,} trades across {pages} page(s) [{status}]")
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"[:500]
            append_manifest({
                "date": current.isoformat(), "symbol": SYMBOL, "board": args.board,
                "status": "ERROR", "records": 0, "pages": 0, "file": "", "detail": detail,
            })
            print(f"{current}: ERROR - {detail}", file=sys.stderr)

        current += timedelta(days=1)
        if args.delay:
            time.sleep(args.delay)

    session.close()
    print(f"Manifest: {MANIFEST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
