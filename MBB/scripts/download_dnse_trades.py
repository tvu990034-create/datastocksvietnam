#!/usr/bin/env python3
"""Resumable downloader for MBB matched trade ticks from DNSE OpenAPI.

Secrets are read only from DNSE_API_KEY and DNSE_API_SECRET environment variables.
Only read-only market-data requests are made. No credentials or synthetic records
are written to the repository.
"""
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
from datetime import date, datetime, time as dtime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

BASE_URL = "https://openapi.dnse.com.vn"
SYMBOL = "MBB"
ROOT = Path(__file__).resolve().parents[1]
TRADES_ROOT = ROOT / "data" / "raw" / "dnse" / "trades"
MANIFEST = ROOT / "metadata" / "download_manifest.csv"
API_VERSION = os.getenv("DNSE_API_VERSION", "2026-07-23")
DATE_HEADER = os.getenv("DNSE_DATE_HEADER", "X-Aux-Date")
VN_TZ = timezone(timedelta(hours=7))
ALL_BOARDS = ("G1", "G4", "T1", "T3", "T4", "T6")


def signed_headers(path: str, api_key: str, api_secret: str) -> dict[str, str]:
    """Build a fresh DNSE HMAC-SHA256 signature for each request."""
    date_value = format_datetime(datetime.now(timezone.utc), usegmt=False)
    nonce = uuid.uuid4().hex
    header_name = DATE_HEADER.lower()
    signing_string = (
        f"(request-target): get {path}\n"
        f"{header_name}: {date_value}\n"
        f"nonce: {nonce}"
    )
    digest = hmac.new(
        api_secret.encode("utf-8"), signing_string.encode("utf-8"), hashlib.sha256
    ).digest()
    signature = base64.b64encode(digest).decode("ascii")
    signature = (
        signature.replace("+", "%2B").replace("/", "%2F").replace("=", "%3D")
    )
    authorization = (
        f'Signature keyId="{api_key}",algorithm="hmac-sha256",'
        f'headers="(request-target) {header_name}",'
        f'signature="{signature}",nonce="{nonce}"'
    )
    return {
        "X-API-Key": api_key,
        "X-Signature": authorization,
        DATE_HEADER: date_value,
        "version": API_VERSION,
        "Accept": "application/json",
    }


def request_page(
    session: requests.Session,
    path: str,
    params: dict[str, Any],
    api_key: str,
    api_secret: str,
    retries: int,
) -> dict[str, Any]:
    url = f"{BASE_URL}{path}"
    last_error = ""
    for attempt in range(retries + 1):
        headers = signed_headers(path, api_key, api_secret)
        try:
            response = session.get(url, params=params, headers=headers, timeout=(10, 60))
            if response.status_code == 429 or 500 <= response.status_code < 600:
                last_error = f"HTTP {response.status_code}: {response.text[:500]}"
                if attempt < retries:
                    retry_after = response.headers.get("Retry-After")
                    try:
                        delay = float(retry_after) if retry_after else min(2 ** attempt, 30)
                    except ValueError:
                        delay = min(2 ** attempt, 30)
                    time.sleep(delay)
                    continue
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError(f"Unexpected response type: {type(payload).__name__}")
            return payload
        except (requests.RequestException, ValueError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < retries:
                time.sleep(min(2 ** attempt, 30))
    raise RuntimeError(last_error or "DNSE request failed")


def get_day(
    session: requests.Session,
    trading_day: date,
    board: str,
    api_key: str,
    api_secret: str,
    limit: int,
    retries: int,
    pause: float,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch all pages for one board/date; each API window is exactly one day."""
    start = datetime.combine(trading_day, dtime.min, tzinfo=VN_TZ)
    end = start + timedelta(days=1) - timedelta(seconds=1)
    path = f"/price/{SYMBOL}/trades"
    base_params: dict[str, Any] = {
        "boardId": board,
        "from": int(start.timestamp()),
        "to": int(end.timestamp()),
        "limit": limit,
    }
    rows: list[dict[str, Any]] = []
    token: str | None = None
    seen_tokens: set[str] = set()
    pages = 0

    while True:
        params = dict(base_params)
        if token:
            params["nextPageToken"] = token
        payload = request_page(session, path, params, api_key, api_secret, retries)
        trades = payload.get("trades", [])
        if not isinstance(trades, list) or any(not isinstance(row, dict) for row in trades):
            raise ValueError("DNSE response contains an invalid 'trades' list")
        rows.extend(trades)
        pages += 1
        next_token = payload.get("nextPageToken")
        if not next_token:
            break
        token = str(next_token)
        if token in seen_tokens:
            raise RuntimeError("DNSE repeated nextPageToken; refusing an infinite loop")
        seen_tokens.add(token)
        if pause:
            time.sleep(pause)

    # Stable timestamp ordering; do not collapse prints that happen to look identical.
    rows.sort(key=lambda row: str(row.get("time", "")))
    return rows, pages


def completed_pairs() -> set[tuple[str, str]]:
    """Read prior successful/empty/weekend entries to make reruns resumable."""
    if not MANIFEST.exists():
        return set()
    done: set[tuple[str, str]] = set()
    with MANIFEST.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("symbol") == SYMBOL and row.get("status") in {
                "ok", "empty", "non_trading_day"
            }:
                done.add((row.get("date", ""), row.get("board", "")))
    return done


def append_manifest(
    trading_day: date,
    board: str,
    status: str,
    records: int = 0,
    pages: int = 0,
    file_path: str = "",
    detail: str = "",
) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "date", "symbol", "board", "status", "records", "pages",
        "file", "downloaded_at_utc", "detail",
    ]
    with MANIFEST.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writerow({
            "date": trading_day.isoformat(),
            "symbol": SYMBOL,
            "board": board,
            "status": status,
            "records": records,
            "pages": pages,
            "file": file_path,
            "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
            "detail": detail[:1000],
        })


def write_day(trading_day: date, board: str, rows: list[dict[str, Any]]) -> str:
    """Atomically save untouched provider records as daily compressed JSONL."""
    folder = TRADES_ROOT / f"board={board}" / f"year={trading_day.year}"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{SYMBOL}_{trading_day.isoformat()}.jsonl.gz"
    temporary = target.with_name(target.name + ".tmp")
    with gzip.open(temporary, "wt", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")
    temporary.replace(target)
    return str(target.relative_to(ROOT))


def parse_boards(value: str) -> list[str]:
    if value.strip().upper() == "ALL":
        return list(ALL_BOARDS)
    boards = [part.strip().upper() for part in value.split(",") if part.strip()]
    invalid = sorted(set(boards) - set(ALL_BOARDS))
    if not boards or invalid:
        raise argparse.ArgumentTypeError(
            f"Use ALL or a comma-separated list from {', '.join(ALL_BOARDS)}"
        )
    return list(dict.fromkeys(boards))



def write_coverage() -> None:
    """Summarize the latest status per date/board grouped by calendar year."""
    if not MANIFEST.exists():
        return
    latest: dict[tuple[str, str], dict[str, str]] = {}
    with MANIFEST.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("symbol") == SYMBOL:
                latest[(row.get("date", ""), row.get("board", ""))] = row
    grouped: dict[tuple[str, str], list[dict[str, str]]] = {}
    for (day_text, board), row in latest.items():
        if len(day_text) >= 4:
            grouped.setdefault((day_text[:4], board), []).append(row)
    output = ROOT / "metadata" / "coverage.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    columns = ["year", "board", "first_trade_date", "last_trade_date",
               "days_with_trades", "empty_days", "error_days", "total_records"]
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for (year, board), rows in sorted(grouped.items()):
            dates = sorted(row["date"] for row in rows
                           if row.get("status") == "ok" and int(row.get("records") or 0) > 0)
            writer.writerow({
                "year": year, "board": board,
                "first_trade_date": dates[0] if dates else "",
                "last_trade_date": dates[-1] if dates else "",
                "days_with_trades": len(dates),
                "empty_days": sum(row.get("status") == "empty" for row in rows),
                "error_days": sum(row.get("status") == "error" for row in rows),
                "total_records": sum(int(row.get("records") or 0) for row in rows
                                     if row.get("status") == "ok"),
            })


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download MBB historical matched trades from DNSE."
    )
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--boards", default="G1", help="G1, ALL or comma-separated board IDs")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--pause", type=float, default=0.15)
    parser.add_argument("--retries", type=int, default=3)
    args = parser.parse_args()

    if args.end < args.start:
        parser.error("--end must be on or after --start")
    if args.limit < 1 or args.pause < 0 or args.retries < 0:
        parser.error("--limit must be positive; pause/retries cannot be negative")
    try:
        boards = parse_boards(args.boards)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    api_key = os.getenv("DNSE_API_KEY")
    api_secret = os.getenv("DNSE_API_SECRET")
    if not api_key or not api_secret:
        sys.exit("Set DNSE_API_KEY and DNSE_API_SECRET as environment variables or Actions secrets.")

    session = requests.Session()
    completed = completed_pairs()
    errors = 0
    current = args.start
    while current <= args.end:
        for board in boards:
            key = (current.isoformat(), board)
            if key in completed:
                continue
            if current.weekday() >= 5:
                append_manifest(current, board, "non_trading_day")
                completed.add(key)
                continue
            try:
                rows, pages = get_day(
                    session, current, board, api_key, api_secret,
                    args.limit, args.retries, args.pause,
                )
                relative = write_day(current, board, rows) if rows else ""
                append_manifest(
                    current, board, "ok" if rows else "empty",
                    records=len(rows), pages=pages, file_path=relative,
                )
                completed.add(key)
                print(
                    f"[{'OK' if rows else 'EMPTY'}] {current} {board}: "
                    f"{len(rows)} trades, {pages} page(s)",
                    flush=True,
                )
            except Exception as exc:
                errors += 1
                detail = f"{type(exc).__name__}: {exc}"
                append_manifest(current, board, "error", detail=detail)
                print(f"[ERROR] {current} {board}: {detail}", file=sys.stderr, flush=True)
            if args.pause:
                time.sleep(args.pause)
        current += timedelta(days=1)

    write_coverage()
    print(
        f"Completed scan {args.start}..{args.end}; boards={','.join(boards)}; "
        f"errors={errors}; manifest={MANIFEST}",
        flush=True,
    )
    # Exit 0 so Actions can commit the manifest; error pairs are retried on next run.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
