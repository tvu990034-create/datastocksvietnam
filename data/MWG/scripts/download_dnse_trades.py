#!/usr/bin/env python3
"""Resumable downloader for MWG historical matched trades from DNSE.

Credentials are read only from DNSE_API_KEY and DNSE_API_SECRET environment variables.
No credentials are stored in this repository. Raw provider records are retained.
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
from datetime import date, datetime, time as day_time, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any

import requests

BASE_URL = "https://openapi.dnse.com.vn"
SYMBOL = "MWG"
ROOT = Path(__file__).resolve().parents[1]
TRADES_ROOT = ROOT / "trades"
MANIFEST = ROOT / "logs" / "download_manifest.csv"
FIRST_TRADING_DATE = date(2014, 7, 14)
API_VERSION = os.getenv("DNSE_API_VERSION", "2026-07-23")
DATE_HEADER = os.getenv("DNSE_DATE_HEADER", "X-Aux-Date")
VN_TZ = timezone(timedelta(hours=7))
ALL_BOARDS = ("G1", "G4", "T1", "T3", "T4", "T6")
MANIFEST_FIELDS = [
    "date", "symbol", "board", "status", "records", "pages",
    "file", "sha256", "downloaded_at_utc", "detail",
]


def signed_headers(path: str, api_key: str, api_secret: str) -> dict[str, str]:
    """Create a fresh HMAC-SHA256 HTTP Signature for every request."""
    date_value = format_datetime(datetime.now(timezone.utc), usegmt=False)
    nonce = uuid.uuid4().hex
    header_name = DATE_HEADER.lower()
    signing_string = (
        f"(request-target): get {path}\n"
        f"{header_name}: {date_value}\n"
        f"nonce: {nonce}"
    )
    digest = hmac.new(
        api_secret.encode("utf-8"),
        signing_string.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    signature = base64.b64encode(digest).decode("ascii")
    signature = signature.replace("+", "%2B").replace("/", "%2F").replace("=", "%3D")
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
        "User-Agent": "datastocksvietnam-MWG-tick-collector/1.0",
    }


def request_page(
    session: requests.Session,
    path: str,
    params: dict[str, Any],
    api_key: str,
    api_secret: str,
    retries: int,
    timeout: float,
) -> dict[str, Any]:
    url = f"{BASE_URL}{path}"
    last_error = ""
    for attempt in range(retries + 1):
        headers = signed_headers(path, api_key, api_secret)
        try:
            response = session.get(url, params=params, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < retries:
                time.sleep(min(2 ** attempt, 30))
                continue
            break

        if response.status_code == 429 or 500 <= response.status_code < 600:
            last_error = f"HTTP {response.status_code}: {response.text[:500]}"
            if attempt < retries:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    delay = float(retry_after) if retry_after else min(2 ** attempt, 30)
                except ValueError:
                    delay = min(2 ** attempt, 30)
                time.sleep(max(0.5, min(delay, 60)))
                continue

        if not response.ok:
            raise RuntimeError(
                f"DNSE returned HTTP {response.status_code}: {response.text[:1000]}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError("DNSE returned a non-JSON response") from exc
        if not isinstance(payload, dict):
            raise RuntimeError(f"Unexpected DNSE response type: {type(payload).__name__}")
        return payload

    raise RuntimeError(last_error or "DNSE request failed")


def fetch_day(
    session: requests.Session,
    trade_date: date,
    board: str,
    api_key: str,
    api_secret: str,
    limit: int,
    retries: int,
    timeout: float,
    pause: float,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch every DNSE page for one board and one Vietnam calendar day."""
    start = datetime.combine(trade_date, day_time.min, tzinfo=VN_TZ)
    finish = start + timedelta(days=1) - timedelta(seconds=1)
    start_ts, end_ts = int(start.timestamp()), int(finish.timestamp())
    if end_ts - start_ts >= 86400:
        raise RuntimeError("Internal error: DNSE request interval must be shorter than one day")

    path = f"/price/{SYMBOL}/trades"
    base_params: dict[str, Any] = {
        "boardId": board,
        "from": start_ts,
        "to": end_ts,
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
        payload = request_page(
            session, path, params, api_key, api_secret, retries, timeout
        )
        batch = payload.get("trades", [])
        if not isinstance(batch, list):
            raise RuntimeError("DNSE response field 'trades' is not a list")
        for row in batch:
            if not isinstance(row, dict):
                raise RuntimeError("DNSE returned a non-object trade row")
            if row.get("symbol") != SYMBOL:
                raise RuntimeError(
                    f"Expected symbol {SYMBOL}, got {row.get('symbol')!r}"
                )
            if row.get("boardId") != board:
                raise RuntimeError(
                    f"Expected board {board}, got {row.get('boardId')!r}"
                )
            raw_time = row.get("time")
            if not isinstance(raw_time, str):
                raise RuntimeError("DNSE trade row is missing its time field")
            try:
                event_time = datetime.fromisoformat(raw_time)
            except ValueError as exc:
                raise RuntimeError(f"Unparseable DNSE trade time: {raw_time!r}") from exc
            if event_time.date() != trade_date:
                raise RuntimeError(
                    f"Trade timestamp {raw_time!r} does not belong to {trade_date}"
                )
            rows.append(row)

        pages += 1
        next_token = payload.get("nextPageToken")
        if not next_token:
            break
        token = str(next_token)
        if token in seen_tokens:
            raise RuntimeError("DNSE repeated nextPageToken; stopping to prevent a loop")
        seen_tokens.add(token)
        if pause:
            time.sleep(pause)

    rows.sort(key=lambda row: str(row.get("time", "")))
    return rows, pages


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_day(trade_date: date, board: str, rows: list[dict[str, Any]]) -> tuple[str, str]:
    folder = TRADES_ROOT / f"board={board}" / f"year={trade_date.year}"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{SYMBOL}_{trade_date.isoformat()}.jsonl.gz"
    temporary = target.with_name(target.name + ".tmp")
    try:
        with gzip.open(temporary, "wt", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
                handle.write("\n")
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target.relative_to(ROOT).as_posix(), sha256_file(target)


def completed_pairs() -> set[tuple[str, str]]:
    """Use only completed statuses when deciding which date/board pairs to skip."""
    if not MANIFEST.exists():
        return set()
    completed: set[tuple[str, str]] = set()
    with MANIFEST.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row.get("symbol") == SYMBOL and row.get("status") in {
                "ok", "empty", "non_trading_day"
            }:
                completed.add((row.get("date", ""), row.get("board", "")))
    return completed


def append_manifest(
    trade_date: date,
    board: str,
    status: str,
    records: int = 0,
    pages: int = 0,
    file_path: str = "",
    sha256: str = "",
    detail: str = "",
) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    needs_header = not MANIFEST.exists() or MANIFEST.stat().st_size == 0
    with MANIFEST.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        if needs_header:
            writer.writeheader()
        writer.writerow({
            "date": trade_date.isoformat(),
            "symbol": SYMBOL,
            "board": board,
            "status": status,
            "records": records,
            "pages": pages,
            "file": file_path,
            "sha256": sha256,
            "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
            "detail": detail[:1000],
        })


def parse_boards(value: str) -> list[str]:
    if value.strip().upper() == "ALL":
        return list(ALL_BOARDS)
    boards = [item.strip().upper() for item in value.split(",") if item.strip()]
    invalid = sorted(set(boards) - set(ALL_BOARDS))
    if not boards or invalid:
        raise argparse.ArgumentTypeError(
            f"Use ALL or a comma-separated list from {', '.join(ALL_BOARDS)}"
        )
    return list(dict.fromkeys(boards))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download MWG historical matched-trade prints from DNSE."
    )
    parser.add_argument("--start", type=date.fromisoformat, default=FIRST_TRADING_DATE)
    parser.add_argument("--end", type=date.fromisoformat, default=datetime.now(VN_TZ).date())
    parser.add_argument("--boards", default="G1", help="G1, ALL or comma-separated board IDs")
    parser.add_argument("--limit", type=int, default=1000, help="Rows requested per page")
    parser.add_argument("--pause", type=float, default=0.15, help="Delay between pages/dates in seconds")
    parser.add_argument("--retries", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    if args.start < FIRST_TRADING_DATE:
        parser.error(f"--start cannot be earlier than MWG's first trading date ({FIRST_TRADING_DATE})")
    if args.end < args.start:
        parser.error("--end must be on or after --start")
    if args.limit < 1 or args.pause < 0 or args.retries < 0 or args.timeout <= 0:
        parser.error("--limit/--timeout must be positive and pause/retries cannot be negative")
    try:
        args.boards = parse_boards(args.boards)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    return args


def main() -> int:
    args = parse_args()
    api_key = os.getenv("DNSE_API_KEY", "").strip()
    api_secret = os.getenv("DNSE_API_SECRET", "").strip()
    if not api_key or not api_secret:
        print(
            "Missing DNSE_API_KEY or DNSE_API_SECRET. Set them as environment variables "
            "or GitHub Actions repository secrets; never put them in source files.",
            file=sys.stderr,
        )
        return 2

    completed = set() if args.overwrite else completed_pairs()
    errors = 0
    scanned = 0
    with requests.Session() as session:
        current = args.start
        while current <= args.end:
            for board in args.boards:
                pair = (current.isoformat(), board)
                if pair in completed:
                    continue
                if current.weekday() >= 5:
                    append_manifest(current, board, "non_trading_day")
                    completed.add(pair)
                    continue
                try:
                    rows, pages = fetch_day(
                        session, current, board, api_key, api_secret,
                        args.limit, args.retries, args.timeout, args.pause,
                    )
                    relative_file, checksum = write_day(current, board, rows)
                    status = "ok" if rows else "empty"
                    append_manifest(
                        current, board, status, records=len(rows), pages=pages,
                        file_path=relative_file, sha256=checksum,
                    )
                    completed.add(pair)
                    print(
                        f"[{status.upper()}] {current} {board}: "
                        f"{len(rows)} trades across {pages} page(s)",
                        flush=True,
                    )
                except Exception as exc:
                    errors += 1
                    detail = f"{type(exc).__name__}: {exc}"
                    append_manifest(current, board, "error", detail=detail)
                    print(f"[ERROR] {current} {board}: {detail}", file=sys.stderr, flush=True)
                scanned += 1
                if args.pause:
                    time.sleep(args.pause)
            current += timedelta(days=1)

    print(
        f"Finished MWG scan {args.start}..{args.end}; boards={','.join(args.boards)}; "
        f"scanned_pairs={scanned}; errors={errors}; manifest={MANIFEST}",
        flush=True,
    )
    # Preserve the manifest so failed pairs can be retried on the next run.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
