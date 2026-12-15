# FPT tick-data storage

Raw DNSE matched trades are written here by collect_dnse_ticks.py.

- Daily files: ticks/<boardId>/<year>/FPT_YYYY-MM-DD.jsonl.gz
- Manifest: manifest.csv
- JSONL preserves the API response fields without lossy schema conversion.
- No downloaded trade records are included in this initial commit.

Do not publish downloaded records until you have confirmed the applicable DNSE data-redistribution terms.