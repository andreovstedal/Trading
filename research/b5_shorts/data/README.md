# B5's funding inputs

The perpetual-futures funding rates B5 used, as downloaded on 24 December 2026 (about 19:35–19:55 UTC) and gzipped
here because these one-off downloads are not easy to repeat. A positive rate means longs pay shorts, so a short
receives it. `inputs.copy_funding` unpacks them into the cache's `funding/` folder; everything else B5 reads
(Yahoo and Coin Metrics prices) is fetched again as B3 fetches it.

| File | Source | Instruments | Range | Interval |
|---|---|---|---|---|
| `funding_binance.csv.gz` | Binance's public archive, `https://data.binance.vision/data/futures/{um,cm}/monthly/fundingRate/<SYM>/<SYM>-fundingRate-YYYY-MM.zip` (Binance's API refused this machine with HTTP 451) | USDⓈ-M BTCUSDT, ETHUSDT, XRPUSDT, ADAUSDT, SOLUSDT (used); coin-M …USD_PERP (not used) | USDⓈ-M January 2020 (SOL September 2020) to 30 November 2026 | 8 hours; SOL every 2 or 4 hours on 9–18 November 2022 (column `interval_hours`) |
| `funding_okx.csv.gz` | OKX's archive files (`/api/v5/public/market-data-history`, module 3) and `https://www.okx.com/api/v5/public/funding-rate-history` for the last three months | BTC/ETH/XRP/ADA/SOL-USDT-SWAP (used for 1–23 December 2026), BTC-USD-SWAP, ETH-USD-SWAP | September 2021 to 24 December 2026, missing 1 October 2021 to 16 January 2022 | 8 hours |
| `funding_kraken.csv.gz` | `https://futures.kraken.com/derivatives/api/v4/historicalfundingrates?symbol=…` (only the last 12 months are served) | PF_XBTUSD, PF_ETHUSD, PF_XRPUSD, PF_ADAUSD, PF_SOLUSD (`relativeFundingRate`, compared with Binance's for the same months); PI_ inverse contracts (not used) | 17 December 2025 to 24 December 2026 | hourly |

The researchers' notes on these and other sources (Deribit, Hyperliquid, Bitfinex borrowing rates, short ETPs) are
in `../NOTES.md`.
