# BID — BIDV historical market data

BID is the HOSE ticker for Joint Stock Commercial Bank for Investment and Development of Vietnam (BIDV). BID began trading on HOSE on **2014-01-24**; the historical downloader uses that date as its earliest valid start.

## Layout

- `sources/catalog.md`: source inventory and quality / licensing notes.
- `scripts/`: pointers to the executable ingestion script.
- `data/raw/dnse/trades/`: placeholder for raw DNSE trade-print archives.
- `metadata/`: source and coverage metadata.

The executable dataset and downloader are maintained under [`data/BID/`](../data/BID/). DNSE records are matched trade prints, not full order-book depth. Never fill missing ticks with OHLC bars or synthetic observations.

## Current acquisition status

No BID tick rows have been downloaded into this repository yet. The DNSE backfill workflow is prepared; it requires rotated DNSE credentials to be added by the repository owner as GitHub Actions secrets. See [data/BID/README.md](../data/BID/README.md).
