# SAB data-source catalogue

Research checked: 2026-12-15.

## Instrument

- Symbol: `SAB`
- Company: Tổng Công ty Cổ phần Bia - Rượu - Nước giải khát Sài Gòn (SABECO)
- Exchange: HOSE (`marketId=STO` in DNSE's market identifiers)
- First trading date: 2016-12-06
- Earliest defensible backfill date: 2016-12-06. SAB did not trade on HOSE before its first trading date.

## Sources checked

| Source | Data type | What is documented | Decision |
|---|---|---|---|
| DNSE OpenAPI | Historical matched trades | `GET /price/{symbol}/trades`; `symbol=SAB`; supports `boardId`, `from`, `to`, `limit`, and `nextPageToken`; each request's time window must not exceed one day. Returned fields include `time`, `matchPrice`, `matchQtty`, `side`, `boardId`, and `marketId`. | Primary source. The public docs do not state the historical retention horizon; actual earliest available date must be measured by querying older sessions. |
| FinLens Python SDK | Intraday matched ticks | The vendor documents `client.intraday.stock.ticks("SAB", date="YYYY-MM-DD")`-style per-symbol/per-session tick retrieval and says its tick history starts in 2022. The documented tape distinguishes `buy`, `sell`, and `auction`. | Candidate fallback for 2022 onward only. Requires a separate FinLens account/API access; no FinLens credential was supplied. |
| Hugging Face `datnkhptit/vn-stock-ohlcv` | Historical OHLCV | Dataset card describes HOSE price/fundamental data for 473 historical VNAllshare constituents, with daily price history from 2014-01-02 through 2026-11-30. Dataset access is gated and its license is listed as `other`. | Not tick data. Do not copy its candles into the tick folder or assume redistribution rights. |
| GitHub | Code and data examples | Search did not identify a verified, publicly downloadable multi-year SAB transaction-level tape. DNSE's official SDK is available, but it is a client library, not a historical archive. | No raw data imported. |
| Other public stock-history sites | EOD / daily bars | Public SAB history pages and company/HOSE listing references describe daily prices, listing details, or company events. | Not transaction-level ticks; excluded from raw tick data. |

## Important distinctions

- A DNSE trade tick is an individual matched execution. It is not an OHLC candle, minute bar, quote, or order-book snapshot.
- The DNSE public endpoint permits at most one day per request and uses pagination. The collector requests one Vietnam calendar day at a time and follows every page token.
- DNSE does not publish a guaranteed number of years of retained ticks in the endpoint documentation. The attempted range (2016-12-06 onward) is not a claim that all those dates are available.
- FinLens documents ticks from 2022, but that is a separate provider and requires its own entitlement. Its intraday prices are raw/unadjusted and carry Vietnam timezone information.
- No missing days are filled with synthetic records or substituted OHLC data. Weekend/holiday/empty dates remain distinguishable from API errors in the manifest.

## References

- DNSE historical trades: https://developers.dnse.com.vn/docs/dnse/get-history-trades/
- DNSE authentication and HMAC-SHA256 signing: https://developers.dnse.com.vn/docs/guide/intro/authentication/
- DNSE FAQ / market-data WebSocket details: https://developers.dnse.com.vn/docs/guide/faq/
- Official DNSE Python SDK: https://github.com/dnse-tech/openapi-sdk
- FinLens Python SDK: https://docs.finlens.vn/python-sdk
- FinLens package and tick-history notes: https://pypi.org/project/finlens/
- Hugging Face Vietnam stock OHLCV dataset: https://huggingface.co/datasets/datnkhptit/vn-stock-ohlcv
- SAB first trading date (SABECO annual report): https://www.sabeco.com.vn/Data/Sites/1/media/co%20dong/2-dai-hoi-dong-co-dong/2018/agm-2018/SAB%20ANNUAL%20REPORT%2017.pdf
- VSDC security registration information: https://vsdc.vn/vi/s-detail/4469
