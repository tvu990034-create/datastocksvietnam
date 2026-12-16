#!/usr/bin/env python3
"""Resumable multi-stock DNSE matched-trade tick downloader.

Read-only endpoint: GET /price/{symbol}/trades. Credentials are read from
environment variables only and are never written to files.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import sys
import time
from datetime import date, datetime, time as dt_time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from dnse import DNSEClient

ROOT = Path(__file__).resolve().parents[1]
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
API_VERSION = os.getenv("DNSE_API_VERSION", "2026-07-23")
ALL_BOARDS = ("G1", "G4", "T1", "T3", "T4", "T6")

# First listed/trading dates recorded in the repository's ticker READMEs.
# These are request start dates, not claims about DNSE's historical retention.
FIRST_TRADING_DATE = {
    "ACB": date(2006, 11, 21),
    "BID": date(2014, 1, 24),
    "BSR": date(2018, 3, 1),
    "CTG": date(2009, 7, 16),
    "FPT": date(2006, 12, 13),
    "GAS": date(2012, 5, 21),
    "HDB": date(2018, 1, 5),
    "HPG": date(2007, 11, 15),
    "LPB": date(2017, 10, 5),
    "MBB": date(2011, 11, 1),
    "MCH": date(2017, 1, 5),
    "MSN": date(2009, 11, 5),
    "MWG": date(2014, 7, 14),
    "SAB": date(2016, 12, 6),
    "GVR": date(2020, 3, 17),
    # VN30 remainder (added 2026-12). Approximate HOSE listing dates used as
    # request start hints only; DNSE OpenAPI retention was observed to begin
    # 2026-03-25, so earlier dates return EMPTY and are skipped on resume.
    "SHB": date(2017, 3, 1),
    "SSB": date(2021, 9, 1),
    "SSI": date(2007, 7, 1),
    "STB": date(2009, 9, 1),
    "TCX": date(2025, 1, 2),
    "TCB": date(2018, 6, 1),
    "VCB": date(2006, 12, 1),
    "VHM": date(2018, 5, 1),
    "VIB": date(2017, 7, 1),
    "VIC": date(2018, 8, 1),
    "VJC": date(2017, 1, 1),
    "VNM": date(2006, 12, 1),
    "VPB": date(2009, 8, 1),
    "VPL": date(2023, 8, 1),
    "VRE": date(2016, 11, 1),
}

MANIFEST_FIELDS = [
    "date", "symbol", "board", "status", "records", "pages", "file",
    "sha256", "first_time", "last_time", "retrieved_at_utc", "detail",
]


def parse_iso_date(value: str | None, field: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{field} must use YYYY-MM-DD format") from exc


def parse_boards(value: str) -> list[str]:
    if value.strip().upper() == "ALL":
        return list(ALL_BOARDS)
    boards = [part.strip().upper() for part in value.split(",") if part.strip()]
    invalid = sorted(set(boards) - set(ALL_BOARDS))
    if not boards or invalid:
        raise argparse.ArgumentTypeError(
            f"Use G1, ALL, or comma-separated values from {', '.join(ALL_BOARDS)}"
        )
    return list(dict.fromkeys(boards))


def day_bounds(day: date) -> tuple[int, int]:
    start = datetime.combine(day, dt_time.min, tzinfo=VN_TZ)
    end = datetime.combine(day, dt_time(23, 59, 59), tzinfo=VN_TZ)
    return int(start.timestamp()), int(end.timestamp())


def decode_payload(status: int, body: Any) -> dict[str, Any]:
    if status != 200:
        detail = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else str(body)
        raise RuntimeError(f"DNSE HTTP {status}: {detail[:800]}")
    if isinstance(body, bytes):
        body = body.decode("utf-8")
    if isinstance(body, str):
        body = json.loads(body)
    if not isinstance(body, dict):
        raise RuntimeError(f"Unexpected DNSE payload type: {type(body).__name__}")
    return body


def get_day(
    client: DNSEClient,
    symbol: str,
    trading_day: date,
    board: str,
    limit: int,
    pause: float,
    retries: int,
) -> tuple[list[dict[str, Any]], int]:
    """Fetch every page for one symbol/board/day; never save a partial day."""
    from_ts, to_ts = day_bounds(trading_day)
    token: str | None = None
    seen_tokens: set[str] = set()
    rows: list[dict[str, Any]] = []
    pages = 0

    while True:
        payload: dict[str, Any] | None = None
        last_error = ""
        for attempt in range(retries + 1):
            try:
                status, body = client.get_trades(
                    symbol=symbol,
                    board_id=board,
                    from_date=from_ts,
                    to_date=to_ts,
                    limit=limit,
                    order="ASC",
                    next_page_token=token,
                )
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                if attempt >= retries:
                    raise RuntimeError(last_error) from exc
                time.sleep(min(2 ** attempt, 30))
                continue

            if status == 200:
                payload = decode_payload(status, body)
                break

            detail = body.decode("utf-8", errors="replace") if isinstance(body, bytes) else str(body)
            last_error = f"DNSE HTTP {status}: {detail[:800]}"
            if status not in (429, 500, 502, 503, 504):
                raise RuntimeError(last_error)
            if attempt >= retries:
                raise RuntimeError(last_error)
            time.sleep(min(2 ** attempt, 30))

        if payload is None:
            raise RuntimeError(last_error or "DNSE request failed")

        batch = payload.get("trades", [])
        if not isinstance(batch, list):
            raise RuntimeError("DNSE response does not contain a trades list")
        for row in batch:
            if not isinstance(row, dict):
                raise RuntimeError("DNSE returned a non-object trade record")
            returned_symbol = row.get("symbol")
            if returned_symbol and str(returned_symbol).upper() != symbol:
                raise RuntimeError(f"Requested {symbol}, but DNSE returned {returned_symbol}")
            rows.append(row)

        pages += 1
        next_token = payload.get("nextPageToken")
        if not next_token:
            break
        token = str(next_token)
        if token in seen_tokens:
            raise RuntimeError("DNSE repeated nextPageToken; stopping pagination")
        seen_tokens.add(token)
        if pause:
            time.sleep(pause)

    rows.sort(key=lambda row: str(row.get("time", "")))
    return rows, pages


def load_manifest(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    latest: dict[tuple[str, str], dict[str, str]] = {}
    if not path.exists():
        return latest
    with path.open("r", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            key = (row.get("date", ""), row.get("board", ""))
            if key != ("", ""):
                latest[key] = row
    return latest


def save_manifest(path: Path, rows: dict[tuple[str, str], dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    ordered = sorted(rows.values(), key=lambda row: (row["date"], row["board"]))
    with tmp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANIFEST_FIELDS)
        writer.writeheader()
        writer.writerows(ordered)
    tmp.replace(path)


def count_gzip_jsonl(path: Path) -> int:
    count = 0
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for _ in handle:
            count += 1
    return count


def write_day(
    symbol: str, trading_day: date, board: str, rows: list[dict[str, Any]]
) -> tuple[str, str]:
    folder = (
        ROOT / symbol / "data" / "raw" / "dnse" / "trades"
        / f"board={board}" / f"year={trading_day.year}"
    )
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{symbol}_{trading_day.isoformat()}.jsonl.gz"
    temporary = target.with_name(target.name + ".tmp")
    digest = hashlib.sha256()
    with gzip.open(temporary, "wt", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            handle.write(line)
            handle.write("\n")
            digest.update((line + "\n").encode("utf-8"))
    temporary.replace(target)
    return target.relative_to(ROOT).as_posix(), digest.hexdigest()


def make_manifest_row(
    trading_day: date,
    symbol: str,
    board: str,
    status: str,
    records: int = 0,
    pages: int = 0,
    file_path: str = "",
    sha256: str = "",
    first_time: str = "",
    last_time: str = "",
    detail: str = "",
) -> dict[str, str]:
    return {
        "date": trading_day.isoformat(),
        "symbol": symbol,
        "board": board,
        "status": status,
        "records": str(records),
        "pages": str(pages),
        "file": file_path,
        "sha256": sha256,
        "first_time": first_time,
        "last_time": last_time,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "detail": detail[:1000],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download resumable DNSE matched-trade data for one listed stock."
    )
    parser.add_argument("--symbol", required=True, help="Ticker, e.g. ACB or HPG")
    parser.add_argument(
        "--start-date", default="",
        help="Inclusive YYYY-MM-DD; defaults to the ticker's first listed date",
    )
    parser.add_argument(
        "--end-date", default="",
        help="Inclusive YYYY-MM-DD; defaults to today's Vietnam date",
    )
    parser.add_argument(
        "--boards", default="G1",
        help="G1 (regular lots), ALL, or comma-separated DNSE board IDs",
    )
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--pause", type=float, default=0.4)
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument(
        "--overwrite", action="store_true",
        help="Re-fetch successful dates and replace existing daily files",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    symbol = args.symbol.strip().upper()
    if not symbol or not symbol.replace(".", "").isalnum():
        parser.error("--symbol must be a valid ticker string")

    try:
        boards = parse_boards(args.boards)
        start_override = parse_iso_date(args.start_date, "--start-date")
        end_date = parse_iso_date(args.end_date, "--end-date")
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    start_date = start_override or FIRST_TRADING_DATE.get(symbol)
    if start_date is None:
        parser.error(
            f"No first-trading-date metadata for {symbol}; pass --start-date YYYY-MM-DD"
        )
    if end_date is None:
        end_date = datetime.now(VN_TZ).date()
    if start_date > end_date:
        parser.error("--start-date must be on or before --end-date")
    if args.limit < 1 or args.pause < 0.4 or args.retries < 0:
        parser.error(
            "--limit must be positive, --pause must be at least 0.4 seconds, "
            "and --retries cannot be negative"
        )

    api_key = os.getenv("DNSE_API_KEY", "").strip()
    api_secret = (
        os.getenv("DNSE_API_SECRET", "").strip()
        or os.getenv("DNSE_API_SECRET_KEY", "").strip()
    )
    if not api_key or not api_secret:
        parser.error(
            "Set DNSE_API_KEY and DNSE_API_SECRET (or DNSE_API_SECRET_KEY) "
            "as environment variables or GitHub Actions secrets"
        )

    client = DNSEClient(
        api_key=api_key,
        api_secret=api_secret,
        base_url="https://openapi.dnse.com.vn",
        api_version=API_VERSION,
    )

    manifest_path = ROOT / symbol / "metadata" / "dnse_tick_coverage.csv"
    manifest = load_manifest(manifest_path)
    (ROOT / symbol / "data" / "raw" / "dnse" / "trades").mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    completed = errors = queried = 0
    current = start_date
    print(
        f"DNSE backfill {symbol}: {start_date}..{end_date}; "
        f"boards={','.join(boards)}; pause={args.pause}s",
        flush=True,
    )

    try:
        while current <= end_date:
            if current.weekday() >= 5:
                current += timedelta(days=1)
                continue

            for board in boards:
                key = (current.isoformat(), board)
                previous = manifest.get(key)
                target = (
                    ROOT / symbol / "data" / "raw" / "dnse" / "trades"
                    / f"board={board}" / f"year={current.year}"
                    / f"{symbol}_{current.isoformat()}.jsonl.gz"
                )

                if not args.overwrite and previous:
                    old_status = previous.get("status", "")
                    old_file = previous.get("file", "")
                    if old_status == "EMPTY":
                        completed += 1
                        continue
                    if old_status in ("OK", "EXISTING") and old_file and (ROOT / old_file).exists():
                        completed += 1
                        continue

                if not args.overwrite and target.exists() and target.stat().st_size > 0:
                    try:
                        count = count_gzip_jsonl(target)
                        rel = target.relative_to(ROOT).as_posix()
                        manifest[key] = make_manifest_row(
                            current, symbol, board, "EXISTING",
                            records=count, file_path=rel,
                        )
                        save_manifest(manifest_path, manifest)
                        completed += 1
                        continue
                    except (OSError, EOFError, gzip.BadGzipFile):
                        pass

                queried += 1
                try:
                    rows, pages = get_day(
                        client, symbol, current, board,
                        args.limit, args.pause, args.retries,
                    )
                    if rows:
                        rel_path, checksum = write_day(symbol, current, board, rows)
                        status = "OK"
                        first_time = str(rows[0].get("time", ""))
                        last_time = str(rows[-1].get("time", ""))
                    else:
                        rel_path, checksum = "", ""
                        status = "EMPTY"
                        first_time = last_time = ""

                    manifest[key] = make_manifest_row(
                        current, symbol, board, status,
                        records=len(rows), pages=pages,
                        file_path=rel_path, sha256=checksum,
                        first_time=first_time, last_time=last_time,
                    )
                    save_manifest(manifest_path, manifest)
                    completed += 1
                    print(
                        f"[{status}] {symbol} {current} {board}: "
                        f"{len(rows)} trades / {pages} page(s)",
                        flush=True,
                    )
                except Exception as exc:
                    errors += 1
                    detail = f"{type(exc).__name__}: {exc}"
                    manifest[key] = make_manifest_row(
                        current, symbol, board, "ERROR", detail=detail
                    )
                    save_manifest(manifest_path, manifest)
                    print(
                        f"[ERROR] {symbol} {current} {board}: {detail}",
                        file=sys.stderr,
                        flush=True,
                    )

                if args.pause:
                    time.sleep(args.pause)

            current += timedelta(days=1)
    except KeyboardInterrupt:
        save_manifest(manifest_path, manifest)
        print("Interrupted; completed dates are saved and safe to resume.", file=sys.stderr)
        return 130

    save_manifest(manifest_path, manifest)
    print(
        f"Finished {symbol}: queried={queried}, completed/skipped={completed}, "
        f"errors={errors}; manifest={manifest_path.relative_to(ROOT)}",
        flush=True,
    )
    # Failed dates remain in the manifest and are retried by the next run.
    # Return a failing exit code so GitHub Actions does not mark an incomplete
    # backfill as successful; the workflow's always() commit step still saves
    # successful files and the error manifest for later resumption.
    if errors:
        print(
            f"Backfill incomplete: {errors} date/board requests failed. "
            "Successful files and the manifest were preserved; re-run to retry errors.",
            file=sys.stderr,
            flush=True,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
