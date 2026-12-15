#!/usr/bin/env python3
"""Backfill MSN matched-trade records from the official DNSE OpenAPI.

Credentials are read only from DNSE_API_KEY and DNSE_API_SECRET environment
variables. This module never prints credentials, signatures, or request headers.
"""
from __future__ import annotations

import argparse
import base64
import calendar
import csv
import gzip
import hashlib
import hmac
import json
import os
import random
import sys
import time
from datetime import date, datetime, time as datetime_time, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

BASE_URL = "https://openapi.dnse.com.vn"
SYMBOL = "MSN"
DEFAULT_START = date(2009, 11, 5)  # MSN first traded on HOSE on this date.
DEFAULT_API_VERSION = "2026-07-23"
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DATE_HEADER_NAME = os.getenv("DATE_HEADER", "Date")
STANDARD_COLUMNS = [
    "time",
    "symbol",
    "matchPrice",
    "matchQtty",
    "side",
    "avgPrice",
    "totalVolumeTraded",
    "grossTradeAmount",
    "openPrice",
    "highestPrice",
    "lowestPrice",
]


class DNSEError(RuntimeError):
    """Raised for non-retryable DNSE API failures."""


def make_signature(api_key: str, api_secret: str, method: str, path: str):
    """Build the HTTP Signature format used by DNSE's official Python SDK."""
    date_value = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S %z")
    nonce = os.urandom(16).hex()
    header_key = DATE_HEADER_NAME.lower()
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
    encoded = quote(base64.b64encode(digest).decode("ascii"), safe="")
    signature = (
        f'Signature keyId="{api_key}",algorithm="hmac-sha256",'
        f'headers="(request-target) {header_key}",'
        f'signature="{encoded}",nonce="{nonce}"'
    )
    return date_value, signature


def request_json(path: str, query: dict, api_key: str, api_secret: str,
                 api_version: str, retries: int = 6):
    """Send one signed GET request. The query string is not part of the SDK's
    signing target; the path is, matching DNSE's official SDK implementation.
    """
    url = f"{BASE_URL}{path}?{urlencode(query)}"

    for attempt in range(retries):
        # Generate a fresh Date, nonce, and signature on every retry.
        date_value, signature = make_signature(api_key, api_secret, "GET", path)
        headers = {
            DATE_HEADER_NAME: date_value,
            "X-Signature": signature,
            "x-api-key": api_key,
            "version": api_version,
            "Accept": "application/json",
            "User-Agent": "datastocksvietnam-msn-backfill/1.0",
        }
        request = Request(url, headers=headers, method="GET")
        try:
            with urlopen(request, timeout=45) as response:
                raw = response.read().decode("utf-8")
                try:
                    return json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise DNSEError(
                        f"DNSE returned non-JSON response (HTTP {response.status})."
                    ) from exc
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
            if exc.code not in (429, 500, 502, 503, 504) or attempt == retries - 1:
                raise DNSEError(
                    f"DNSE HTTP {exc.code} for {path}: {detail}"
                ) from exc
            retry_after = exc.headers.get("Retry-After")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else (2 ** attempt)
            time.sleep(min(wait, 60) + random.random())
        except (URLError, TimeoutError, OSError) as exc:
            if attempt == retries - 1:
                raise DNSEError(f"DNSE request failed: {exc}") from exc
            time.sleep(min(2 ** attempt, 60) + random.random())

    raise DNSEError("DNSE request failed after retry limit.")


def _find_token(obj):
    if isinstance(obj, dict):
        for key in ("nextPageToken", "next_page_token"):
            if obj.get(key):
                return str(obj[key])
        for value in obj.values():
            if isinstance(value, dict):
                token = _find_token(value)
                if token:
                    return token
    return None


def _find_record_list(obj):
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for key in ("data", "trades", "items", "records", "result", "content"):
            value = obj.get(key)
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                nested = _find_record_list(value)
                if nested is not None:
                    return nested
        # Some API responses return a single trade object.
        if any(key in obj for key in ("matchPrice", "matchQtty", "time")):
            return [obj]
    return None


def unpack_page(payload):
    if isinstance(payload, dict) and (
        payload.get("status") == "error" or payload.get("code") in ("OA-400", "OA-401")
    ):
        raise DNSEError(f"DNSE API error: {payload}")
    records = _find_record_list(payload)
    if records is None:
        raise DNSEError(
            "Unrecognized DNSE trade response shape; refusing to silently drop data."
        )
    return [row for row in records if isinstance(row, dict)], _find_token(payload)


def local_day_epoch_bounds(day: date):
    start = datetime.combine(day, datetime_time.min, tzinfo=VN_TZ)
    next_day = start + timedelta(days=1)
    return int(start.timestamp()), int(next_day.timestamp()) - 1


def fetch_one_day(day: date, board: str, api_key: str, api_secret: str,
                  api_version: str, limit: int, delay: float):
    """Fetch every page for a single Vietnam trading date."""
    from_ts, to_ts = local_day_epoch_bounds(day)
    if to_ts - from_ts >= 86400:
        raise DNSEError("Internal error: DNSE request window exceeds one day.")

    page_token = None
    seen_tokens = set()
    rows = []
    pages = 0

    while True:
        query = {
            "boardId": board,
            "from": from_ts,
            "to": to_ts,
            "limit": limit,
            "order": "ASC",
        }
        if page_token:
            query["nextPageToken"] = page_token

        payload = request_json(
            f"/price/{SYMBOL}/trades",
            query,
            api_key,
            api_secret,
            api_version,
        )
        page_rows, next_token = unpack_page(payload)
        rows.extend(page_rows)
        pages += 1

        if not next_token:
            break
        if next_token in seen_tokens:
            raise DNSEError(
                f"DNSE repeated a pagination token on {day.isoformat()}; stopping to avoid a loop."
            )
        seen_tokens.add(next_token)
        page_token = next_token
        if delay > 0:
            time.sleep(delay)

    return rows, pages


def next_month_start(day: date):
    if day.month == 12:
        return date(day.year + 1, 1, 1)
    return date(day.year, day.month + 1, 1)


def month_key(day: date):
    return f"{day.year:04d}-{day.month:02d}"


def csv_value(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return str(value)


def normalize_row(row: dict):
    return {str(key): csv_value(value) for key, value in row.items()}


def read_existing_partition(path: Path):
    if not path.exists():
        return []
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def merge_exact_rows(existing_rows, new_rows):
    """Merge overlap-safe month reruns; only byte-equivalent normalized rows
    are removed. No price/time bucket aggregation is performed.
    """
    merged = []
    seen = set()
    for row in list(existing_rows) + [normalize_row(item) for item in new_rows]:
        normalized = {str(k): csv_value(v) for k, v in row.items()}
        signature = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(signature.encode("utf-8")).hexdigest()
        if digest not in seen:
            seen.add(digest)
            merged.append(normalized)
    merged.sort(key=lambda item: (item.get("time", ""), item.get("tradeId", item.get("id", ""))))
    return merged


def write_partition(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    extra = sorted({key for row in rows for key in row} - set(STANDARD_COLUMNS))
    columns = STANDARD_COLUMNS + extra
    with gzip.open(path, "wt", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def load_manifest(path: Path):
    if not path.exists():
        return {
            "symbol": SYMBOL,
            "source": "DNSE OpenAPI GET /price/{symbol}/trades",
            "timezone": "Asia/Ho_Chi_Minh (GMT+7)",
            "status": "backfill_in_progress",
            "months": {},
        }
    with path.open("r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    manifest.setdefault("months", {})
    return manifest


def run_backfill(start: date, end: date, board: str, output_root: Path,
                 api_key: str, api_secret: str, api_version: str,
                 limit: int, delay: float):
    if start > end:
        raise ValueError("start-date must be on or before end-date.")
    if end > datetime.now(VN_TZ).date():
        raise ValueError("end-date cannot be in the future.")
    if limit < 1 or limit > 1000:
        raise ValueError("limit must be between 1 and 1000.")
    if delay < 0:
        raise ValueError("delay-seconds cannot be negative.")

    manifest_path = output_root.parent / "metadata" / "coverage.json"
    manifest = load_manifest(manifest_path)
    manifest["symbol"] = SYMBOL
    manifest["source"] = "DNSE OpenAPI GET /price/{symbol}/trades"
    manifest["board"] = board
    manifest["timezone"] = "Asia/Ho_Chi_Minh (GMT+7)"
    manifest["api_version"] = api_version
    manifest["status"] = "backfill_in_progress"

    current_month = date(start.year, start.month, 1)
    while current_month <= end:
        this_month_end = next_month_start(current_month) - timedelta(days=1)
        range_start = max(start, current_month)
        range_end = min(end, this_month_end)
        key = month_key(current_month)
        partition = (
            output_root / "trades" / board / f"{current_month.year:04d}" /
            f"{key}.csv.gz"
        )

        old_rows = read_existing_partition(partition)
        fetched_rows = []
        queried_dates = set(
            manifest["months"].get(key, {}).get("queried_dates", [])
        )
        returned_dates = set(
            manifest["months"].get(key, {}).get("dates_with_trades", [])
        )
        days_requested = 0
        days_with_trades_this_run = 0
        pages_this_run = 0

        day = range_start
        while day <= range_end:
            # Skip weekends. Exchange holidays are queried as weekdays and
            # recorded as zero-row days if DNSE returns no executions.
            if day.weekday() < 5:
                rows, pages = fetch_one_day(
                    day, board, api_key, api_secret, api_version, limit, delay
                )
                days_requested += 1
                pages_this_run += pages
                queried_dates.add(day.isoformat())
                if rows:
                    days_with_trades_this_run += 1
                    returned_dates.add(day.isoformat())
                    fetched_rows.extend(rows)
                if delay > 0:
                    time.sleep(delay)
            day += timedelta(days=1)

        merged_rows = merge_exact_rows(old_rows, fetched_rows)
        if merged_rows:
            write_partition(partition, merged_rows)

        all_times = [row.get("time", "") for row in merged_rows if row.get("time")]
        month_info = manifest["months"].get(key, {})
        month_info.update({
            "board": board,
            "file": str(partition).replace("\\", "/") if merged_rows else None,
            "queried_dates": sorted(queried_dates),
            "dates_with_trades": sorted(returned_dates),
            "queried_range_this_run": {
                "start": range_start.isoformat(),
                "end": range_end.isoformat(),
            },
            "days_requested_this_run": days_requested,
            "days_with_trades_this_run": days_with_trades_this_run,
            "pages_fetched_this_run": pages_this_run,
            "rows_total_after_merge": len(merged_rows),
            "rows_fetched_this_run_before_merge": len(fetched_rows),
            "rows_added_after_exact_dedup": max(0, len(merged_rows) - len(old_rows)),
            "first_trade_time": min(all_times) if all_times else None,
            "last_trade_time": max(all_times) if all_times else None,
            "last_updated_utc": datetime.now(timezone.utc).isoformat(),
        })
        manifest["months"][key] = month_info
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("w", encoding="utf-8") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")

        print(
            f"{key} {board}: requested_days={days_requested}, "
            f"days_with_trades={days_with_trades_this_run}, "
            f"rows_new={len(fetched_rows)}, rows_total={len(merged_rows)}"
        )
        current_month = next_month_start(current_month)

    manifest["status"] = "backfill_completed_for_requested_range"
    manifest["last_run"] = {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "board": board,
        "completed_utc": datetime.now(timezone.utc).isoformat(),
    }
    with manifest_path.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Download MSN historical matched trades from DNSE and save monthly gzip CSV partitions."
    )
    parser.add_argument("--start-date", default=DEFAULT_START.isoformat(),
                        help="Inclusive date in YYYY-MM-DD (default: 2009-11-05).")
    parser.add_argument("--end-date", default="",
                        help="Inclusive date in YYYY-MM-DD (default: today in Vietnam).")
    parser.add_argument("--board", default="G1",
                        choices=("G1", "G4", "T1", "T3", "T4", "T6"),
                        help="DNSE board ID; G1 is the default regular-lot board.")
    parser.add_argument("--output-root", default="MSN/data",
                        help="Directory under which trades/ and metadata/ are written.")
    parser.add_argument("--limit", type=int, default=1000,
                        help="DNSE records per page (1..1000).")
    parser.add_argument("--delay-seconds", type=float, default=0.15,
                        help="Delay between requests to reduce API pressure.")
    return parser.parse_args()


def main():
    args = parse_args()
    api_key = os.getenv("DNSE_API_KEY", "").strip()
    api_secret = os.getenv("DNSE_API_SECRET", "").strip()
    api_version = (os.getenv("DNSE_API_VERSION") or DEFAULT_API_VERSION).strip()
    if not api_key or not api_secret:
        raise SystemExit(
            "Missing DNSE_API_KEY or DNSE_API_SECRET environment variable. "
            "Set both locally or as GitHub Actions secrets; do not place them in source files."
        )

    try:
        start = date.fromisoformat(args.start_date)
        end = (
            date.fromisoformat(args.end_date)
            if args.end_date
            else datetime.now(VN_TZ).date()
        )
        run_backfill(
            start=start,
            end=end,
            board=args.board,
            output_root=Path(args.output_root),
            api_key=api_key,
            api_secret=api_secret,
            api_version=api_version,
            limit=args.limit,
            delay=args.delay_seconds,
        )
    except (ValueError, DNSEError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
