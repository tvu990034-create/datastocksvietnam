#!/usr/bin/env python3
"""Download ACB historical trade prints from DNSE.

Credentials are read only from environment variables:
  DNSE_API_KEY, DNSE_API_SECRET

Never hard-code credentials or commit .env files.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import os
import time
import uuid
from datetime import date, datetime, time as dtime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import requests

BASE_URL = "https://openapi.dnse.com.vn"
SYMBOL = "ACB"
BOARD_ID = "G1"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "trades"
LOG = ROOT / "logs" / "download_manifest.csv"
API_VERSION = os.getenv("DNSE_API_VERSION", "2026-07-23")
# The historical-trades endpoint documents X-Aux-Date (not the generic Date header).
DATE_HEADER = os.getenv("DNSE_DATE_HEADER", "X-Aux-Date")
PATH = f"/price/{SYMBOL}/trades"
VIETNAM_TZ = timezone(timedelta(hours=7))


def signed_headers(method: str, path: str, api_key: str, secret: str) -> dict[str, str]:
    """Create a fresh DNSE HMAC-SHA256 signature for every HTTP request."""
    date_value = format_datetime(datetime.now(timezone.utc), usegmt=False)
    nonce = uuid.uuid4().hex
    header_key = DATE_HEADER.lower()

    signing_string = (
        f"(request-target): {method.lower()} {path}\n"
        f"{header_key}: {date_value}\n"
        f"nonce: {nonce}"
    )
    digest = hmac.new(secret.encode("utf-8"), signing_string.encode("utf-8"), hashlib.sha256).digest()
    signature = base64.b64encode(digest).decode("ascii")
    # DNSE requires encoding only these three Base64 characters.
    signature = signature.replace("+", "%2B").replace("/", "%2F").replace("=", "%3D")

    authorization = (
        f'Signature keyId="{api_key}",algorithm="hmac-sha256",'
        f'headers="(request-target) {header_key}",signature="{signature}",nonce="{nonce}"'
    )
    return {
        "X-API-Key": api_key,
        "X-Signature": authorization,
        DATE_HEADER: date_value,
        "version": API_VERSION,
        "Accept": "application/json",
    }


def request_day(
    day: date,
    api_key: str,
    secret: str,
    session: requests.Session,
    limit: int = 1000,
) -> list[dict]:
    """Fetch every page of G1 prints for one Vietnam calendar day."""
    start_dt = datetime.combine(day, dtime.min, tzinfo=VIETNAM_TZ)
    end_dt = start_dt + timedelta(days=1) - timedelta(seconds=1)
    params = {
        "boardId": BOARD_ID,
        "from": int(start_dt.timestamp()),
        "to": int(end_dt.timestamp()),
        "limit": limit,
    }

    rows: list[dict] = []
    next_page_token: str | None = None
    seen_tokens: set[str] = set()

    while True:
        query = dict(params)
        if next_page_token:
            # DNSE's SDK names the continuation query parameter nextPageToken.
            query["nextPageToken"] = next_page_token

        url = f"{BASE_URL}{PATH}?{urlencode(query)}"
        headers = signed_headers("GET", PATH, api_key, secret)

        response = None
        for attempt in range(8):
            response = session.get(url, headers=headers, timeout=(10, 60))
            if response.status_code != 429:
                break
            retry_after = response.headers.get("Retry-After")
            try:
                delay = float(retry_after) if retry_after else min(2 ** attempt, 30)
            except ValueError:
                delay = min(2 ** attempt, 30)
            time.sleep(delay)

        if response is None:
            raise RuntimeError("DNSE request did not produce a response")
        response.raise_for_status()

        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError(f"Unexpected DNSE response type: {type(payload).__name__}")
        batch = payload.get("trades", [])
        if not isinstance(batch, list):
            raise ValueError(f"Unexpected DNSE trades field: {batch!r}")
        rows.extend(batch)

        token = payload.get("nextPageToken")
        if not token:
            break
        token = str(token)
        if token in seen_tokens:
            raise RuntimeError("DNSE repeated a nextPageToken; stopping to avoid an infinite pagination loop")
        seen_tokens.add(token)
        next_page_token = token

    return rows


def append_manifest(day: date, count: int, status: str, error: str = "") -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    row = pd.DataFrame([{
        "date": day.isoformat(),
        "symbol": SYMBOL,
        "board": BOARD_ID,
        "rows": count,
        "status": status,
        "error": error,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
    }])
    row.to_csv(LOG, mode="a", header=not LOG.exists(), index=False)


def write_month(day: date, rows: list[dict]) -> None:
    if not rows:
        return

    year_month = day.strftime("%Y-%m")
    target_dir = OUT / str(day.year)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{SYMBOL}_trades_{year_month}_{BOARD_ID}.csv.gz"

    new = pd.DataFrame(rows)
    if "time" in new.columns:
        new["time"] = new["time"].astype(str)
        new = new.sort_values("time", kind="stable")

    if target.exists():
        old = pd.read_csv(target, compression="gzip", dtype={"time": "string"})
        new = pd.concat([old, new], ignore_index=True)

    dedupe_fields = [
        field for field in
        ["time", "symbol", "boardId", "matchPrice", "matchQtty", "side"]
        if field in new.columns
    ]
    if dedupe_fields:
        new = new.drop_duplicates(subset=dedupe_fields, keep="last")
    if "time" in new.columns:
        new = new.sort_values("time", kind="stable")
    new.to_csv(target, index=False, compression="gzip")


def load_completed_days() -> set[str]:
    if not LOG.exists():
        return set()
    try:
        manifest = pd.read_csv(LOG, dtype=str)
        required = {"date", "symbol", "board", "status"}
        if not required.issubset(manifest.columns):
            return set()
        done = manifest[
            (manifest["symbol"] == SYMBOL)
            & (manifest["board"] == BOARD_ID)
            & (manifest["status"].isin(["ok", "empty", "non_trading_day"]))
        ]
        return set(done["date"].dropna())
    except Exception:
        return set()


def main() -> int:
    parser = argparse.ArgumentParser(description="Download ACB G1 historical trades from DNSE.")
    parser.add_argument("--start", type=date.fromisoformat, required=True, help="First date, YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, required=True, help="Last date, YYYY-MM-DD")
    parser.add_argument("--sleep", type=float, default=0.15, help="Delay between dates in seconds")
    parser.add_argument("--retry", type=int, default=3, help="Retries for each failed date")
    parser.add_argument("--limit", type=int, default=1000, help="Rows per API page")
    args = parser.parse_args()

    if args.end < args.start:
        parser.error("--end must be on or after --start")
    if args.limit < 1:
        parser.error("--limit must be positive")

    api_key = os.getenv("DNSE_API_KEY")
    secret = os.getenv("DNSE_API_SECRET")
    if not api_key or not secret:
        raise SystemExit("Missing DNSE_API_KEY or DNSE_API_SECRET environment variable.")

    session = requests.Session()
    completed = load_completed_days()
    current = args.start
    processed = 0

    while current <= args.end:
        day_key = current.isoformat()
        if day_key in completed:
            current += timedelta(days=1)
            continue

        if current.weekday() >= 5:
            append_manifest(current, 0, "non_trading_day")
            current += timedelta(days=1)
            continue

        rows = None
        last_error = ""
        for attempt in range(max(args.retry, 1)):
            try:
                rows = request_day(current, api_key, secret, session, limit=args.limit)
                break
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                time.sleep(min(2 ** attempt, 15))

        if rows is None:
            append_manifest(current, 0, "error", last_error)
            print(f"[ERROR] {day_key}: {last_error}", flush=True)
        else:
            write_month(current, rows)
            append_manifest(current, len(rows), "ok" if rows else "empty")
            print(f"[{ 'OK' if rows else 'EMPTY' }] {day_key}: {len(rows)} trades", flush=True)

        processed += 1
        current += timedelta(days=1)
        time.sleep(max(args.sleep, 0))

    print(f"Finished. Newly processed weekdays: {processed}. Manifest: {LOG}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
