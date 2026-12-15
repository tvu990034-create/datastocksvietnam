# SAB tick-data storage

Raw DNSE matched trades are written here by `collect_dnse_ticks.py`.

- Daily files: `ticks/<boardId>/<year>/SAB_YYYY-MM-DD.jsonl.gz`
- Manifest: `manifest.csv`
- JSONL preserves the DNSE response fields without lossy schema conversion.
- This initial commit contains no fabricated or downloaded trade records.

Do not publish downloaded records until the applicable DNSE data-redistribution terms have been confirmed.
