# ACB data-source catalogue

Research checked on 2026-12-15. Availability means a documented interface exists; it does **not** prove that a multi-year ACB archive is downloadable.

| Source | Data type | What is verified | Limitation / handling |
|---|---|---|---|
| DNSE OpenAPI | Historical matched trades | Official `GET /price/{symbol}/trades`; symbol ACB; board IDs include G1 (regular lot), G4 and negotiated boards; `from`/`to` window max one day; `nextPageToken` pagination; records expose `time`, `matchPrice`, `matchQtty`, `side`. | Historical retention is not specified in the public endpoint docs. Query day-by-day and record HTTP status / missing days. SDK uses API key + secret and signs requests. |
| DNSE OpenAPI | Historical OHLC | Official `GET /price/ohlc`; STOCK market; resolutions 1, 3, 5, 15, 30, 1H, 1D, 1W. | Aggregated candles, never label as tick data. |
| xnoapi / quantvn-vn-markets | Historical prices + intraday | Public docs describe `Quote("ACB").history(...)` and `intraday(page_size=...)`. | Intraday endpoint is documented as tick data but page-based/current intraday; no verified multi-year archival coverage. Check provider terms and retention. |
| vnstock | Historical prices + intraday | Project docs describe ACB historical quote history and intraday match records. | Intraday retrieval is not proof of a multi-year archive; use only after independently validating date range, timestamps and licensing. |
| KB Securities API wrapper docs | 1m/5m/etc. bars + trade history endpoint | Public GitHub documentation describes stock interval endpoints and `/trade/history/{symbol}`. | No verified retention horizon or public bulk archive. Not a tick-history guarantee. |
| Hugging Face | Reference metadata | `kjhq/Vietnam-Stock-Symbols-and-Metadata` includes ACB as HOSE-listed. | This is symbol metadata, not market-price or tick history. No verified ACB multi-year tick dataset found in the search. |
| GitHub datasets | Mixed price/financial examples | Search surfaced some Vietnam stock project examples with ACB price columns / API wrappers. | No verified freely downloadable, licensed multi-year ACB tick archive identified. Do not ingest snippets or generated sample data as historical trades. |

## Primary references

- DNSE historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE historical OHLC: https://developers.dnse.com.vn/docs/dnse/get-ohlc-history/
- Official DNSE Python SDK: https://github.com/dnse-tech/openapi-sdk
- xnoapi stock docs: https://xnoapi.readthedocs.io/vi/latest/data/stocks.html
- quantvn-vn-markets: https://github.com/quantvn/quantvn-vn-markets
- vnstock data toolkit: https://github.com/dangtranminhtan/vnstock_data
- KB Securities API wrapper docs: https://github.com/anhtri04/vnstock-java-kbs
- Hugging Face symbol metadata: https://huggingface.co/datasets/kjhq/Vietnam-Stock-Symbols-and-Metadata

## Findings

As of this research pass, no openly accessible multi-year ACB tick archive with verifiable provenance was found on GitHub or Hugging Face. The best actionable path is to query DNSE's official historical-trades endpoint and measure its actual retention. If DNSE rejects older dates, the manifest will expose the boundary rather than disguising it.
