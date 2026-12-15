#!/usr/bin/env python3
"""Download ACB historical trade prints from DNSE and store year/month partitions.

Credentials are read only from environment variables:
  DNSE_API_KEY, DNSE_API_SECRET
Never hard-code credentials or commit .env files.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import date, datetime, time as dtime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote, urlencode

import pandas as pd
import requests

BASE_URL = "https://openapi.dnse.com.vn"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "trades"
LOG = ROOT / "logs" / "download_manifest.csv"
API_VERSION = os.getenv("DNSE_API_VERSION", "2026-07-23")
DATE_HEADER = os.getenv("DNSE_DATE_HEADER", "Date")


def signed_headers(method: str, path: str, api_key: str, secret: str) -> dict[str, str]:
    date_value = format_datetime(datetime.now(timezone.utc), usegmt=True)
    nonce = uuid.uuid4().hex
    header_key = DATE_HEADER.lower()
    signing = (
        f"(request-target): {method.lower()} {path}\n"
        f"{header_key}: {date_value}\n"
        f"nonce: {nonce}"
    )
    digest = hmac.new(secret.encode(), signing.encode(), hashlib.sha256).digest()
    signature = base64.b64encode(digest).decode()
    signature = signature.replace("+", "%2B").replace("/", "%2F").replace("=", "%3D")
    auth = (
        f'Signature keyId="{api_key}",algorithm="hmac-sha256",'
        f'headers="(request-target) {header_key}",signature="{signature}",nonce="{nonce}"'
    )
    return {
        "X-API-Key": api_key,
        "X-Signature": auth,
        DATE_HEADER: date_value,
        "version": API_VERSION,
        "Accept": "application/json",
    }


def request_day(day: date, api_key: str, secret: str, session: requests.Session) -> list[dict]:
    # DNSE documents a maximum one-day interval. Use local Vietnam midnight boundaries.
    from_dt = datetime.combine(day, dtime.min, tzinfo=timezone(timedelta(hours=7)))
    to_dt = from_dt + timedelta(days=1) - timedelta(seconds=1)
    start_ts, end_ts = int(from_dt.timestamp()), int(to_dt.timestamp())
    path = f"/price/ACB/trades"
    params = {"boardId": "G1", "from": start_ts, "to": end_ts, "limit": 1000}
    rows: list[dict] = []
    page_token = None

    while True:
        query = dict(params)
        if page_token:
            query["pageToken"] = page_token
        url = f"{BASE_URL}{path}?{urlencode(query)}"
        headers = signed_headers("GET", path, api_key, secret)
        response = session.get(url, headers=headers, timeout=45)
        if response.status_code == 429:
            time.sleep(3)
            continue
        response.raise_for_status()
        payload = response.json()
        batch = payload.get("trades", [])
        rows.extend(batch)
        page_token = payload.get("nextPageToken")
        if not page_token:
            break
    return rows


def append_manifest(day: date, count: int, status: str, error: str = "") -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    row = pd.DataFrame([{
        "date": day.isoformat(), "symbol": "ACB", "board": "G1",
        "rows": count, "status": status, "error": error,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
    }])
    row.to_csv(LOG, mode="a", header=not LOG.exists(), index=False)


def write_month(day: date, rows: list[dict]) -> None:
    if not rows:
        return
    year_month = day.strftime("%Y-%m")
    target_dir = OUT / str(day.year)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"ACB_trades_{year_month}.csv.gz"
    new = pd.DataFrame(rows)
    if "time" in new.columns:
        new = new.sort_values("time", kind="stable")
    if target.exists():
        old = pd.read_csv(target, compression="gzip")
        new = pd.concat([old, new], ignore_index=True)
    subset = [c for c in ["time", "symbol", "boardId", "matchPrice", "matchQtty", "side"] if c in new.columns]
    if subset:
        new = new.drop_duplicates(subset=subset, keep="last")
    if "time" in new.columns:
        new = new.sort_values("time", kind="stable")
    new.to_csv(target, index=False, compression="gzip")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--sleep", type=float, default=0.15)
    parser.add_argument("--retry", type=int, default=3)
    args = parser.parse_args()
    if args.end < args.start:
        parser.error("--end must be on or after --start")

    api_key = os.getenv("DNSE_API_KEY")
    secret = os.getenv("DNSE_API_SECRET")
    if not api_key or not secret:
        raise SystemExit("Set DNSE_API_KEY and DNSE_API_SECRET in the environment.")
    session = requests.Session()

    completed = set()
    if LOG.exists():
        try:
            manifest = pd.read_csv(LOG)
            completed = set(
                manifest.loc[manifest["status"].isin(["ok", "empty"]), "date"].astype(str)
            )
        except Exception:
            completed = set()

    current = args.start
    while current <= args.end:
        if current.isoformat() in completed:
            current += timedelta(days=1)
            continue
        rows = None
        last_error = ""
        for attempt in range(args.retry):
            try:
                rows = request_day(current, api_key, secret, session)
                break
            except Exception as exc:  # record failures and continue to next date
                last_error = f"{type(exc).__name__}: {exc}"
                time.sleep(min(2 ** attempt, 15))
        if rows is None:
            append_manifest(current, 0, "error", last_error)
        else:
            write_month(current, rows)
            append_manifest(current, len(rows), "ok" if rows else "empty")
        current += timedelta(days=1)
        time.sleep(args.sleep)

    print(f"Finished. Manifest: {LOG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
