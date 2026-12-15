#!/usr/bin/env python3
"""Download ACB matched trades from DNSE, partitioned by calendar year/day.

Credentials are read only from DNSE_API_KEY and DNSE_API_SECRET.
No trading endpoints are called. This script is read-only market-data retrieval.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any

from dnse import DNSEClient

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "dnse" / "trades"
MANIFEST = ROOT / "metadata" / "coverage.csv"
VN_TZ = timezone(timedelta(hours=7))


def epoch(dt: datetime) -> int:
    return int(dt.timestamp())


def as_dict(body: Any) -> dict:
    if isinstance(body, dict):
        return body
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    if isinstance(body, str):
        return json.loads(body)
    raise TypeError(f"Unexpected DNSE response body type: {type(body)!r}")


def get_day(client: DNSEClient, day: date, board: str, limit: int, pause: float):
    start = datetime.combine(day, dtime.min, tzinfo=VN_TZ)
    end = start + timedelta(days=1) - timedelta(seconds=1)
    token = None
    seen_tokens = set()
    records = []
    pages = 0
    while True:
        status, body = client.get_trades(
            symbol="ACB",
            board_id=board,
            from_date=epoch(start),
            to_date=epoch(end),
            limit=limit,
            next_page_token=token,
        )
        if status != 200:
            raise RuntimeError(f"DNSE HTTP {status}: {body}")
        payload = as_dict(body)
        batch = payload.get("trades", [])
        if not isinstance(batch, list):
            raise RuntimeError(f"Unexpected trades payload: {payload}")
        records.extend(batch)
        pages += 1
        next_token = payload.get("nextPageToken")
        if not next_token:
            break
        if next_token in seen_tokens:
            raise RuntimeError("DNSE repeated nextPageToken; stopping to avoid infinite loop")
        seen_tokens.add(next_token)
        token = next_token
        time.sleep(pause)
    # Stable sort; preserve all original fields.
    records.sort(key=lambda r: str(r.get("time", "")))
    # Deduplicate exact provider records, not merely equal price/size prints.
    unique = []
    fingerprints = set()
    for row in records:
        key = json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        if key not in fingerprints:
            fingerprints.add(key)
            unique.append(row)
    return unique, pages


def append_manifest(row: dict):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    exists = MANIFEST.exists()
    fields = ["date", "symbol", "board", "status", "records", "pages", "file", "detail"]
    with MANIFEST.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default="2006-11-21", help="First calendar date YYYY-MM-DD")
    parser.add_argument("--end", default=date.today().isoformat(), help="Last calendar date YYYY-MM-DD")
    parser.add_argument("--board", default="G1", choices=["G1", "G4", "T1", "T3", "T4", "T6"])
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--pause", type=float, default=0.15)
    parser.add_argument("--retry", type=int, default=3)
    args = parser.parse_args()

    api_key = os.getenv("DNSE_API_KEY")
    api_secret = os.getenv("DNSE_API_SECRET")
    if not api_key or not api_secret:
        sys.exit("Set DNSE_API_KEY and DNSE_API_SECRET in your local environment; never commit credentials.")

    start_day = date.fromisoformat(args.start)
    end_day = date.fromisoformat(args.end)
    if end_day < start_day:
        sys.exit("--end must be on or after --start")

    client = DNSEClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url="https://openapi.dnse.com.vn",
        api_version=os.getenv("DNSE_API_VERSION", "2026-07-23"),
    )

    current = start_day
    while current <= end_day:
        out = RAW / f"year={current.year}" / f"ACB_{current.isoformat()}.jsonl"
        # Existing files are retained for resumability; use --force by deleting a file manually to refresh.
        if out.exists() and out.stat().st_size > 0:
            current += timedelta(days=1)
            continue
        error = ""
        for attempt in range(args.retry + 1):
            try:
                rows, pages = get_day(client, current, args.board, args.limit, args.pause)
                out.parent.mkdir(parents=True, exist_ok=True)
                tmp = out.with_suffix(out.suffix + ".tmp")
                with tmp.open("w", encoding="utf-8") as f:
                    for row in rows:
                        f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                tmp.replace(out)
                append_manifest({
                    "date": current.isoformat(), "symbol": "ACB", "board": args.board,
                    "status": "OK" if rows else "EMPTY", "records": len(rows), "pages": pages,
                    "file": str(out.relative_to(ROOT)), "detail": "",
                })
                print(f"{current}: {len(rows)} trades ({pages} pages)")
                break
            except Exception as exc:
                error = str(exc)
                if attempt < args.retry:
                    time.sleep(min(2 ** attempt, 30))
        else:
            append_manifest({
                "date": current.isoformat(), "symbol": "ACB", "board": args.board,
                "status": "ERROR", "records": 0, "pages": 0, "file": "", "detail": error[:1000],
            })
            print(f"{current}: ERROR {error}", file=sys.stderr)
        current += timedelta(days=1)


if __name__ == "__main__":
    main()
