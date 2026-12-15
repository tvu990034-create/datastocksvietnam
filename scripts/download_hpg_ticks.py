#!/usr/bin/env python3
"""Backfill HPG matched-trade ticks from DNSE OpenAPI.

Credentials are read only from DNSE_API_KEY and DNSE_API_SECRET_KEY.
The script stores one gzip CSV per trading date and resumes from its manifest.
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
import random
import time
import uuid
from datetime import date, datetime, time as datetime_time, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests

BASE_URL = "https://openapi.dnse.com.vn"
SYMBOL = "HPG"
BOARD_ID = "G1"
ENDPOINT_PATH = f"/price/{SYMBOL}/trades"
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
FIELDS = [
    "marketId",
    "boardId",
    "isin",
    "symbol",
    "matchPrice",
    "matchQtty",
    "side",
    "avgPrice",
    "totalVolumeTraded",
    "grossTradeAmount",
    "highestPrice",
    "lowestPrice",
    "openPrice",
    "time",
    "trade_date",
    "source",
]


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing environment variable: {name}")
    return value


def auth_headers(path: str) -> dict[str, str]:
    """Build DNSE HMAC-SHA256 headers using the documented X-Aux-Date scheme."""
    api_key = required_env("DNSE_API_KEY")
    api_secret = required_env("DNSE_API_SECRET_KEY")
    api_version = os.getenv("DNSE_API_VERSION", "2026-07-23")

    date_value = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S %z")
    nonce = uuid.uuid4().hex
    signing_string = (
        f"(request-target): get {path}\n"
        f"x-aux-date: {date_value}\n"
        f"nonce: {nonce}"
    )
    digest = hmac.new(
        api_secret.encode("utf-8"),
        signing_string.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    encoded_signature = quote(base64.b64encode(digest).decode("ascii"), safe="")

    signature_header = (
        f'Signature keyId="{api_key}",'
        f'algorithm="hmac-sha256",'
        f'headers="(request-target) x-aux-date",'
        f'signature="{encoded_signature}",'
        f'nonce="{nonce}"'
    )
    return {
        "X-API-Key": api_key,
        "X-Aux-Date": date_value,
        "X-Signature": signature_header,
        "version": api_version,
        "Accept": "application/json",
    }


def unix_bounds(day: date) -> tuple[int, int]:
    start = datetime.combine(day, datetime_time.min, tzinfo=VN_TZ)
    end = start + timedelta(days=1) - timedelta(seconds=1)
    return int(start.timestamp()), int(end.timestamp())


def request_page(
    session: requests.Session,
    day: date,
    page_token: str | None,
    limit: int,
    timeout: int,
    retries: int,
) -> dict[str, Any]:
    start_ts, end_ts = unix_bounds(day)
    params: dict[str, Any] = {
        "boardId": BOARD_ID,
        "from": start_ts,
        "to": end_ts,
        "limit": limit,
    }
    if page_token:
        params["nextPageToken"] = page_token

    for attempt in range(retries + 1):
        headers = auth_headers(ENDPOINT_PATH)
        try:
            response = session.get(
                f"{BASE_URL}{ENDPOINT_PATH}",
                params=params,
                headers=headers,
                timeout=timeout,
            )
        except requests.RequestException:
            if attempt >= retries:
                raise
            time.sleep(min(60.0, (2**attempt) + random.random()))
            continue

        if response.status_code == 429 or response.status_code == 418 or response.status_code >= 500:
            if attempt >= retries:
                response.raise_for_status()
            retry_after = response.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else min(
                60.0, (2**attempt) + random.random()
            )
            time.sleep(delay)
            continue

        if response.status_code in (401, 403):
            raise RuntimeError(
                f"DNSE authentication/permission failure HTTP {response.status_code}: "
                f"{response.text[:500]}"
            )

        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise RuntimeError(f"Unexpected DNSE response type: {type(payload).__name__}")
        return payload

    raise RuntimeError("DNSE request exhausted retries")


def fetch_day(
    session: requests.Session,
    day: date,
    *,
    limit: int,
    timeout: int,
    retries: int,
    request_pause: float,
    max_pages: int,
) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    seen_tokens: set[str] = set()
    token: str | None = None
    pages = 0

    while True:
        if pages >= max_pages:
            raise RuntimeError(f"Exceeded max_pages={max_pages} on {day.isoformat()}")
        payload = request_page(session, day, token, limit, timeout, retries)
        pages += 1
        trades = payload.get("trades", [])
        if not isinstance(trades, list):
            raise RuntimeError(f"DNSE response 'trades' is not a list on {day.isoformat()}")

        for trade in trades:
            if not isinstance(trade, dict):
                continue
            row = {field: trade.get(field) for field in FIELDS if field not in ("trade_date", "source")}
            row["trade_date"] = day.isoformat()
            row["source"] = "DNSE"
            # Do not deduplicate by time/price/quantity/side: two genuine prints
            # can share all of those fields when timestamps have millisecond precision.
            rows.append(row)

        next_token = payload.get("nextPageToken")
        if not next_token:
            break
        next_token = str(next_token)
        if next_token in seen_tokens or next_token == token:
            raise RuntimeError(f"DNSE repeated nextPageToken on {day.isoformat()}")
        seen_tokens.add(next_token)
        token = next_token
        if request_pause > 0:
            time.sleep(request_pause)

    rows.sort(key=lambda item: str(item.get("time") or ""))
    return rows, pages


def atomic_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)


def write_day_csv(path: Path, rows: list[dict[str, Any]]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(temp, "wt", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp, path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


def load_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "dataset": "HPG_HOSE_G1_DNSE_MATCHED_TRADES",
            "symbol": SYMBOL,
            "market": "STO",
            "board_id": BOARD_ID,
            "source": "DNSE OpenAPI GET /price/HPG/trades",
            "timezone": "Asia/Ho_Chi_Minh",
            "granularity": "matched trade prints",
            "dates": {},
        }
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or not isinstance(value.get("dates"), dict):
            raise ValueError("invalid manifest structure")
        return value
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"Cannot read manifest {path}: {exc}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", required=True, help="Inclusive YYYY-MM-DD")
    parser.add_argument("--end-date", default=date.today().isoformat(), help="Inclusive YYYY-MM-DD")
    parser.add_argument("--output-dir", default="HPG", help="Output directory (default: HPG)")
    parser.add_argument("--limit", type=int, default=100, help="DNSE page size (default: 100)")
    parser.add_argument("--request-pause", type=float, default=0.25, help="Pause between pages in seconds")
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument("--max-pages-per-day", type=int, default=10000)
    parser.add_argument("--max-error-days", type=int, default=20, help="Stop after this many failed dates")
    parser.add_argument("--no-resume", action="store_true", help="Re-query dates already marked complete")
    args = parser.parse_args()

    start_day = date.fromisoformat(args.start_date)
    end_day = date.fromisoformat(args.end_date)
    if end_day < start_day:
        parser.error("--end-date must be on or after --start-date")
    if not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    if args.request_pause < 0:
        parser.error("--request-pause cannot be negative")
    if args.max_error_days < 1:
        parser.error("--max-error-days must be positive")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.json"
    manifest = load_manifest(manifest_path)
    manifest["last_run_started_utc"] = datetime.now(timezone.utc).isoformat()
    manifest["requested_range"] = {"start": start_day.isoformat(), "end": end_day.isoformat()}
    manifest["api_version"] = os.getenv("DNSE_API_VERSION", "2026-07-23")
    atomic_json(manifest_path, manifest)

    session = requests.Session()
    errors = 0
    current = start_day
    total_rows = 0
    requested_days = 0

    while current <= end_day:
        day_text = current.isoformat()
        output_file = output_dir / str(current.year) / f"HPG_{day_text}.csv.gz"
        old_entry = manifest["dates"].get(day_text, {})
        if not args.no_resume and (
            output_file.exists()
            or old_entry.get("status") == "empty"
        ):
            print(f"[SKIP] {day_text} already complete")
            current += timedelta(days=1)
            continue

        if requested_days and args.request_pause > 0:
            time.sleep(args.request_pause)
        requested_days += 1
        if requested_days and args.request_pause > 0:
            time.sleep(args.request_pause)
        requested_days += 1
        print(f"[FETCH] {day_text}", flush=True)
        started = time.monotonic()
        try:
            rows, pages = fetch_day(
                session,
                current,
                limit=args.limit,
                timeout=args.timeout,
                retries=args.retries,
                request_pause=args.request_pause,
                max_pages=args.max_pages_per_day,
            )
            elapsed = round(time.monotonic() - started, 3)
            if rows:
                checksum = write_day_csv(output_file, rows)
                status = "downloaded"
                first_time = rows[0].get("time")
                last_time = rows[-1].get("time")
                total_rows += len(rows)
                file_path = output_file.as_posix()
            else:
                checksum = None
                status = "empty"
                first_time = None
                last_time = None
                file_path = None

            manifest["dates"][day_text] = {
                "status": status,
                "rows": len(rows),
                "pages": pages,
                "first_time": first_time,
                "last_time": last_time,
                "file": file_path,
                "sha256": checksum,
                "elapsed_seconds": elapsed,
                "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
            print(f"[{status.upper()}] {day_text}: rows={len(rows)} pages={pages}", flush=True)
        except Exception as exc:  # keep per-day error evidence; do not mark errors as empty
            errors += 1
            manifest["dates"][day_text] = {
                "status": "error",
                "error": str(exc)[:1000],
                "failed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
            print(f"[ERROR] {day_text}: {exc}", flush=True)
            if "authentication/permission failure" in str(exc).lower():
                atomic_json(manifest_path, manifest)
                raise
        finally:
            manifest["last_processed_date"] = day_text
            manifest["last_run_updated_utc"] = datetime.now(timezone.utc).isoformat()
            atomic_json(manifest_path, manifest)

        if errors >= args.max_error_days:
            print(f"[STOP] reached max-error-days={args.max_error_days}; preserving partial manifest", flush=True)
            break
        current += timedelta(days=1)

    completed = [
        day for day, entry in manifest["dates"].items()
        if entry.get("status") == "downloaded"
    ]
    if completed:
        manifest["observed_coverage"] = {
            "first_date_with_ticks": min(completed),
            "last_date_with_ticks": max(completed),
            "downloaded_dates": len(completed),
            "total_rows_this_run": total_rows,
        }
    manifest["last_run_finished_utc"] = datetime.now(timezone.utc).isoformat()
    manifest["last_run_errors"] = errors
    atomic_json(manifest_path, manifest)
    print(
        json.dumps(
            {"total_rows_this_run": total_rows, "error_dates_this_run": errors,
             "manifest": str(manifest_path)},
            ensure_ascii=False,
        )
    )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
