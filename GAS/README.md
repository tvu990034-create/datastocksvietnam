# GAS — PV GAS (HOSE)

Canonical downloaded tick files are stored under [`data/GAS/`](../data/GAS/). GAS first traded on HOSE on **2012-05-21**.

- Symbol: `GAS`
- Issuer: Tổng Công ty Khí Việt Nam – CTCP (PV GAS)
- Market: HOSE
- Dataset: DNSE matched-trade prints (individual executions), not OHLC candles

See [data/GAS/README.md](../data/GAS/README.md) for the downloader and workflow. No rows are described as collected until they are actually returned by DNSE and recorded in the manifest.

```
GAS/
  README.md
  metadata/symbol.json
  sources/catalog.md
data/GAS/
  README.md
  SOURCES.md
  requirements.txt
  scripts/download_dnse_trades.py
  trades/board=G1/year=YYYY/GAS_YYYY-MM-DD.jsonl.gz
  logs/download_manifest.csv
```
