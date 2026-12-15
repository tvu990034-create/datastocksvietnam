# LPB data

Raw DNSE downloads are written here by `../scripts/download_dnse_trades.py`.

The GitHub Actions workflow uploads `raw/` and `coverage.csv` as a downloadable artifact. Raw files and the coverage manifest are intentionally ignored by Git to avoid oversized history and unreviewed redistribution of provider data.

Extract the artifact into this directory. Before using it, inspect `coverage.csv` and distinguish:
- `ok`: DNSE successfully returned one or more matched trades;
- `empty`: DNSE successfully returned no trades for the date/board;
- `error`: request failed; coverage is unknown.

A requested date range is not proof of actual data coverage. No OHLCV, minute bars, or synthetic ticks are stored here as substitutes.
