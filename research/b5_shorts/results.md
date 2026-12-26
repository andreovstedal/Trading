# B5: shorts in crypto bear markets

As pre-registered (`research/PREREGISTRATION.md`, B5, committed in c12578d on 26 December 2026), run by `b5.py` on B3's `data.py`, `engine.py` and `stats.py`: B3's book (31.25 % BTC and ETH, 12.5 % XRP, ADA and SOL), Monday checks, monthly rebalancing with the 20 % band. Where B3's rule holds cash, its long/short version sells on Firi (B3's costs), moves the money to USD collateral on Kraken (0.5 %) and opens a 1x short perpetual at the same close (0.05 % fee + 0.02 % half-spread each way); a short more than 20 % from its collateral is reset on the first of the month; a day's high at 1.95 times the sizing price liquidates it, collateral lost. Funding as each event was stamped: Binance's archive to 30 November 2026, every 8 hours (SOL's every 2 or 4 hours from 9 to 18 November 2022, 101 events, the lowest −2 % each), OKX's every 8 hours for 1–23 December, 0 before a coin's first rate. 22 % tax on each year's net realised gain, everything closed at the end. Yahoo daily USD closes and highs to 23 December 2026; Bitcoin 2010–18 from Coin Metrics, closes only, the short paying 10 % a year.

**No rule clears the bar. As pre-registered, the trend book stays long/cash, no other short rule is tried on data up to 23 December 2026, and the hold book is unchanged; the README's Krypto section says so in one sentence.** The pre-registration expected this (about 75 % sure). These results were revised after an independent check on 26 December; see *After the check*.

## Reproduction first

B3's own code (`research/b3_crypto/b3.py --offline`, unchanged) on a new cache filled with B3's own requests on 26 December 2026 reproduces its results.json and results.md byte for byte when floats are summed as Python 3.11 sums them (and, run once by hand, under Python 3.11.18 itself). Under this repository's Python 3.13.18, results.md is identical and 1,297 numbers in results.json differ in their last digits (largest relative difference 8e-13, a near-zero window return), because Python 3.12 made `sum` of floats compensated; no verdict changes. So nothing B3 used has been revised since October in a way that moves a digit of its results. B5's own download (to 23 December, also made on 26 December) has the same closes to 7 October as B3's request, and on it the twins give B3's results exactly when summed as Python 3.11 sums: 1,331 of 1,331 numbers identical (the two periods 126 of 126, the 64 windows 1,152 of 1,152, the holdout 21 of 21, the DSR of B3's 8 rules 32 of 32). Summed as Python 3.13.18 sums, 882 are identical and the rest differ in the last digits (largest relative difference 8e-13, on a window's net return of −0.0137 %). `b5.py` stops before any short is added unless B3's re-run is byte for byte, every close is the same and every one of these numbers is identical. The researchers' download of 24 December matches the new one on every open, high, low and close to 23 December (16,926 coin-days).

## The bar

Net return a year after costs, funding and tax, %: losses *refunded*/*carried forward* with funding *as paid* · the same with funding *pay only*. The twins and buy and hold pay no funding, so they have two readings. A long/short rule must beat both its twin and buy and hold in every test and every reading, and have a DSR of at least 0.95.

| Book | Jul 2018 | Nov 2020 | 3-yr median | BTC 2010–18 | DSR | Clears |
|---|---|---|---|---|---|---|
| *Buy and hold* | *32.3/32.2* | *39.6/39.5* | *60.5/60.5* | *296/296* | – | – |
| 50-day, twin | 35.3/33.1 | 37.5/35.6 | 25.0/21.2 | 251/248 | 0.942 | – |
| 50-day, long/short | 25.3/24.3 · 22.5/21.7 | 27.7/27.4 · 24.3/24.2 | 13.0/12.7 · 10.0/9.7 | 156/144 · 156/144 | 0.837 | **no** |
| 100-day, twin | 31.1/30.4 | 30.3/29.6 | 16.5/15.3 | 267/266 | 0.920 | – |
| 100-day, long/short | 12.6/13.4 · 10.1/11.4 | 6.9/8.4 · 4.2/6.4 | −2.2/−2.2 · −4.5/−4.4 | 205/202 · 205/202 | 0.631 | **no** |
| 150-day, twin | 36.5/36.2 | 36.4/36.2 | 30.3/29.7 | 276/275 | 0.956 | – |
| 150-day, long/short | 24.0/24.1 · 21.8/21.9 | 19.6/19.9 · 17.3/17.7 | 19.1/18.7 · 16.3/15.9 | 202/201 · 202/201 | 0.830 | **no** |
| 200-day, twin | 34.1/34.0 | 39.0/39.0 | 33.9/33.9 | 277/275 | 0.941 | – |
| 200-day, long/short | 15.2/14.8 · 12.6/12.3 | 20.9/21.1 · 18.1/18.4 | 18.7/18.0 · 15.7/15.0 | 221/213 · 221/213 | 0.704 | **no** |
| 250-day, twin | 34.5/34.5 | 41.7/41.6 | 30.5/30.3 | 287/285 | 0.940 | – |
| 250-day, long/short | 15.0/14.4 · 12.3/11.6 | 26.1/26.1 · 23.3/23.4 | 16.1/15.8 · 13.5/13.1 | 246/244 · 246/244 | 0.706 | **no** |
| Momentum, twin | 19.5/18.7 | 22.0/21.3 | 14.2/13.9 | 275/274 | 0.774 | – |
| Momentum, long/short | −3.4/−3.1 · −5.9/−5.1 | −5.2/−3.7 · −7.6/−5.5 | −4.8/−5.7 · −7.3/−8.6 | 218/217 · 218/217 | 0.305 | **no** |

No long/short rule beats its twin or buy and hold in any test, in any reading: 0 of 6 pass test 1, 0 of 6 test 2, 0 of 6 test 3, four times over. The DSR misses 0.95 for all 6 (highest 0.837; the twins' DSRs are theirs as trials among the same 14): their Sharpe ratios are 0.19–0.71 a year, their twins' 0.63–0.96, holding's 0.79, against 0.37 for the best of 14 skill-less trials. Going short cost every rule return in every period: from July 2018 the long/short books trail their twins by 10.0–22.9 points a year after tax (refund, as paid), from November 2020 by 9.9–27.2, in the 3-year median by 11.2–19.0, and on Bitcoin 2010–18 by 41–95.

## Before tax, from July 2018

Funding as paid; the twin's numbers in brackets; costs and funding as % of the average book a year. Short leg = long/short minus its twin, daily log returns, % a year ± one standard error.

| Book | Return % | Worst fall % | Firi costs | Kraken costs | Transfers | Funding in/out | Liquidations | Short leg ±SE |
|---|---|---|---|---|---|---|---|---|
| Buy and hold | 35.1 | −81 | 1.4 | – | – | – | – | – |
| 50-day | 27.1 (36.7) | −74 (−62) | 14.8 (15.9) | 0.77 | 4.4 | 3.0/1.1 | 2 | −7±15 |
| 100-day | 11.5 (33.3) | −89 (−67) | 10.0 (10.6) | 0.53 | 2.7 | 2.9/2.0 | 3 | −18±16 |
| 150-day | 26.7 (40.6) | −68 (−55) | 7.3 (8.2) | 0.41 | 2.0 | 2.6/2.0 | 4 | −10±16 |
| 200-day | 16.0 (37.5) | −76 (−58) | 6.1 (6.9) | 0.37 | 1.7 | 2.5/1.8 | 2 | −17±16 |
| 250-day | 16.0 (37.9) | −85 (−64) | 5.5 (6.3) | 0.35 | 1.6 | 2.5/1.9 | 2 | −17±16 |
| Momentum | −7.4 (20.1) | −92 (−68) | 9.1 (10.2) | 0.51 | 2.5 | 3.1/1.6 | 3 | −26±16 |
| 200-day, half-short | 26.9 (37.5) | −65 (−58) | 6.4 (6.9) | 0.20 | 0.9 | 1.4/0.9 | 2 | −8±9 |

Every short leg loses over the whole span, none of them by two standard errors or more (t −1.6 to −0.5). Funding is a small part: the shorts received 2.5–3.1 and paid 1.1–2.0 % of the book a year (pay only: paid 1.1–2.0, received nothing), against 1.6–4.4 for moving money and 0.35–0.77 for Kraken's fee and spread. The long/short books fall further than their twins at worst (−68 to −92 %, the twins −55 to −68 %): a short loses while the coins rise from a low. Liquidations: 50-day 2, 100-day 3, 150-day 4, 200-day 2, 250-day 2, Momentum 3; they came on XRP 2018-09-21, SOL 2021-01-08, XRP 2021-01-30, SOL 2023-01-14, each a rise of more than 95 % from the price the short was last sized at.

## The short leg by calendar year

Long/short (funding as paid) minus its twin, before tax, daily log returns, % a year ± one standard error (2018 from July). – : the rule was never short that year.

| Rule | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|
| 50-day | +60±100 | −24±34 | −36±45 | −25±46 | +24±53 | −44±27 | −47±32 | +15±50 | +46±40 |
| 100-day | +69±101 | +14±44 | −65±43 | −52±38 | +35±62 | −106±33 | −49±28 | +11±49 | +28±47 |
| 150-day | +80±105 | +15±51 | −62±48 | −41±27 | +64±66 | −76±24 | −46±27 | +3±43 | +17±52 |
| 200-day | +89±106 | −30±53 | −65±47 | −43±21 | +65±68 | −82±26 | −46±27 | −4±41 | +18±51 |
| 250-day | +105±102 | −41±54 | −81±52 | −30±16 | +72±68 | −98±33 | −36±23 | −8±34 | +24±51 |
| Momentum | +89±102 | +22±43 | −130±49 | −68±33 | +37±65 | −109±35 | −25±28 | +8±51 | 0±48 |
| 200-day, half | +52±63 | −18±31 | −33±24 | −22±11 | +40±41 | −49±14 | −23±14 | +2±22 | +9±30 |

Bitcoin alone, 2010–18 (2010 from 19 July, 2018 to June; the short pays 10 % a year):

| Rule | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 |
|---|---|---|---|---|---|---|---|---|---|
| 50-day | −282±144 | +36±65 | −69±43 | −33±32 | +6±67 | −14±41 | −34±29 | −69±42 | +14±105 |
| 100-day | – | +25±68 | −61±25 | −18±27 | +29±65 | −42±44 | −32±14 | −74±55 | +9±115 |
| 150-day | – | −29±64 | −31±15 | −65±29 | −17±64 | −12±46 | – | – | −62±117 |
| 200-day | – | −21±55 | −75±56 | – | −37±57 | −12±46 | – | – | +3±91 |
| 250-day | – | −21±55 | −19±85 | – | −11±54 | −35±48 | – | – | −17±64 |
| Momentum | – | +3±56 | −19±14 | −51±30 | 0±65 | −38±46 | −28±14 | −14±10 | +5±100 |
| 200-day, half | – | −10±31 | −28±22 | – | −14±29 | −6±28 | – | – | +1±43 |

From July 2018 the short leg won for all 6 rules in 2018, 2022; for 5 of 6 in 2026; for 4 of 6 in 2025; for 3 of 6 in 2019; and lost for all 6 in 2020, 2021, 2023, 2024. No year's gain reaches two standard errors; 12 losses do: 8 from July 2018 (100-day 2023, 150-day 2023, 200-day 2021, 200-day 2023, 250-day 2023, Momentum 2020, Momentum 2021, Momentum 2023) and 4 in the holdout (100-day 2012, 100-day 2016, 150-day 2012, 150-day 2013). Over the whole holdout every short leg loses (−12 to −37 % a year).

## The half-short 200-day line (reported, not a trial)

Half of a short coin's money is collateral for a 1x short, half stays on Firi as cash. Net % a year after tax, as in the bar: from July 2018 24.5/24.3 · 23.2/23.0, from November 2020 29.8/29.8 · 28.3/28.4, 3-year median 25.9/25.7 · 24.3/24.1, Bitcoin 2010–18 254/250 · 254/250; Sharpe ratio 0.72 a year, PSR against the 14 trials' SR0 0.849. As expected it lies between its twin (the 200-day row above) and the full short, below the twin in every test.

## Kraken's funding beside Binance's

What a 1x short received, % a year, from Kraken's first whole day (2025-12-18) to the end of Binance's archive (2026-11-30), 348 days: Binance's USDⓈ-M rates (every 8 hours) and Kraken's PF_ perpetuals (hourly), on all days and on the days after a close below the 200-day average.

| Coin | Binance | Kraken | Binance, below 200-day | Kraken, below 200-day | Days below |
|---|---|---|---|---|---|
| BTC | +3.5 | +3.7 | +2.6 | +1.9 | 263 |
| ETH | +2.3 | +3.7 | +1.5 | +2.4 | 267 |
| XRP | +0.6 | +0.9 | −0.4 | −0.8 | 277 |
| ADA | +1.4 | −2.5 | +0.9 | −3.4 | 306 |
| SOL | −0.1 | +0.3 | −1.5 | −1.6 | 267 |

Binance and Kraken agree within 1.5 points a year for BTC, ETH, XRP, SOL; not for ADA. For 1–23 December (23 days) B5 used OKX: OKX / Kraken BTC +2.2 / +4.0; ETH +1.5 / +2.9; XRP +3.1 / −0.3; ADA −0.8 / −9.8; SOL +3.1 / +2.4. With Kraken's rates in place of B5's from 1 January 2026 (exploratory), each long/short book from July 2018 ends 0.2–0.6 % lower before tax.

The same months one by one, as the pre-registration asks: B5's rates (Binance's; OKX's in December 2026) / Kraken's, % a year, all days.

| Month | Days | BTC | ETH | XRP | ADA | SOL |
|---|---|---|---|---|---|---|
| 2025-12 | 14 | +6.7 / +7.3 | +4.3 / +5.7 | −0.3 / +0.2 | +3.2 / −0.1 | +4.8 / +6.9 |
| 2026-01 | 31 | +5.4 / +7.7 | +4.8 / +5.3 | +0.9 / +3.6 | +4.5 / +0.6 | +2.1 / +3.0 |
| 2026-02 | 28 | −0.8 / −0.8 | −4.0 / −1.8 | −7.1 / −7.2 | −3.1 / −7.1 | −13.4 / −9.8 |
| 2026-03 | 31 | −1.1 / −1.0 | −1.1 / −0.2 | −3.6 / −4.6 | −2.9 / −5.0 | −5.9 / −5.1 |
| 2026-04 | 30 | −2.2 / −3.4 | −1.6 / −1.6 | +0.1 / −3.0 | +1.9 / −2.4 | −0.1 / +0.4 |
| 2026-05 | 31 | +2.7 / +0.5 | +3.4 / +5.3 | +0.5 / −0.4 | +2.9 / −0.6 | +0.6 / +0.5 |
| 2026-06 | 30 | +2.5 / +0.2 | +0.6 / +2.1 | −4.5 / −3.9 | −4.3 / −9.1 | −4.7 / −5.9 |
| 2026-07 | 31 | +6.7 / +5.5 | +4.1 / +5.0 | +1.9 / +2.4 | +0.8 / −3.1 | +2.3 / 0.0 |
| 2026-08 | 31 | +7.3 / +5.3 | +5.7 / +7.5 | +4.6 / +7.4 | +6.0 / +1.4 | +4.6 / +6.2 |
| 2026-09 | 30 | +5.5 / +6.0 | +4.9 / +8.4 | +4.3 / +4.8 | +6.6 / +4.0 | +3.2 / +5.0 |
| 2026-10 | 31 | +4.8 / +10.4 | +3.3 / +6.7 | +4.2 / +8.5 | +3.2 / 0.0 | +4.1 / +5.7 |
| 2026-11 | 30 | +6.1 / +7.9 | +3.4 / +2.0 | +4.9 / +1.1 | −1.2 / −7.8 | +2.6 / −1.1 |
| 2026-12 (OKX) | 23 | +2.2 / +4.0 | +1.5 / +2.9 | +3.1 / −0.3 | −0.8 / −9.8 | +3.1 / +2.4 |

## The NOK run (reported beside the bar, not part of it)

As pre-registered, the same run in NOK: the coins' closes × USD/NOK, the shorts' collateral in USD valued at the day's rate, the tax in NOK. Tests 1 and 2 only, as in B3's NOK run: no holdout and no DSR. Net % a year after tax, readings as in the bar.

| Book | Jul 2018 | Nov 2020 | 3-yr median |
|---|---|---|---|
| *Buy and hold* | *35.3/35.3* | *40.7/40.7* | *60.2/60.2* |
| 50-day, twin | 28.7/26.2 | 35.0/33.0 | 23.7/23.2 |
| 50-day, long/short | 24.5/23.4 · 21.7/20.7 | 32.3/32.2 · 28.9/28.8 | 23.9/23.6 · 20.2/19.9 |
| 100-day, twin | 32.9/32.0 | 31.9/30.9 | 25.8/23.5 |
| 100-day, long/short | 18.2/18.8 · 15.8/16.7 | 9.4/10.5 · 6.9/8.4 | 4.6/3.2 · 2.0/0.9 |
| 150-day, twin | 33.8/33.3 | 34.6/34.1 | 30.9/29.7 |
| 150-day, long/short | 25.0/25.0 · 22.5/22.6 | 18.9/19.2 · 16.1/16.7 | 27.5/27.1 · 24.4/23.9 |
| 200-day, twin | 31.1/31.1 | 35.9/36.0 | 37.8/37.7 |
| 200-day, long/short | 18.1/17.6 · 15.6/15.1 | 22.8/22.7 · 20.2/20.1 | 39.3/39.3 · 36.0/36.0 |
| 250-day, twin | 34.9/34.9 | 41.9/41.9 | 35.7/35.4 |
| 250-day, long/short | 19.7/19.1 · 17.3/16.7 | 29.0/29.0 · 26.7/26.8 | 26.4/26.1 · 23.8/23.4 |
| Momentum, twin | 24.2/23.7 | 27.8/27.3 | 21.2/21.0 |
| Momentum, long/short | 5.0/4.5 · 2.2/1.9 | 1.6/1.3 · −1.5/−1.4 | 2.7/1.8 · −0.9/−1.5 |

Tests 1–2 pass for none of the 6 rules in any reading.

## Bear markets picked with hindsight

Total return before tax, %, twin → long/short (funding as paid). These windows were chosen after seeing the prices; they show where shorting pays, not whether it does.

| Book | Dec 2017 – Dec 2018 | Nov 2021 – Nov 2022 | Oct 2025 – 23 Dec 2026 | the account, 6 Oct – 23 Dec 2026 |
|---|---|---|---|---|
| Buy and hold | −36 | −76 | −68 | −49 |
| 50-day | 87 → 181 | −56 → −40 | −26 → 51 | −12 → 35 |
| 100-day | 57 → 48 | −55 → −40 | −26 → 28 | −20 → 14 |
| 150-day | 20 → −23 | −43 → 2 | −34 → −4 | −27 → −4 |
| 200-day | 58 → 148 | −39 → 6 | −35 → −6 | −26 → 0 |
| 250-day | 51 → 156 | −44 → −4 | −34 → 2 | −24 → 3 |
| Momentum | 47 → 66 | −48 → −25 | −50 → −35 | −33 → −17 |
| 200-day, half-short | 58 → 113 | −39 → −15 | −35 → −21 | −26 → −13 |

Long/short beat its twin in 4 of 6 (Dec 2017 – Dec 2018), 6 of 6 (Nov 2021 – Nov 2022), 6 of 6 (Oct 2025 – 23 Dec 2026), 6 of 6 (the account, 6 Oct – 23 Dec 2026). Even here the result swings with the rule: in Dec 2017 – Dec 2018 the 150-day long/short book made −23 % (2 liquidations), the 50-day one +181 %.

## Formulas and choices

- Net return a year = (V_end/100000)^(365.25/days)−1, V_end after closing everything and the last tax. Test 2: the 66 windows starting each month from July 2018 to December 2023, median against median (about 2.8 independent spans).
- DSR as in B3 with N = 14: B3's 8 rules re-run to 23 December and the 6 long/short rules, daily returns from July 2018 after costs and funding as paid, before tax (T = 3098).
- Chosen by the analyst, not in the pre-registration:
  - on a Monday a coin's money moves with it when it turns (B3's twin buys a returning coin to its target from the cash pool; the alternative is under Exploratory); on the first of the month a coin turning long is bought to its target by the rebalance, as in the twin, while a coin turning short sends all its money to Kraken and the band may bring part of it straight back (45k USD over the six rules from July 2018, as paid, about 1.1 % of it lost to costs); the short's size after its costs equals its collateral, sized at the close;
  - a coin's first close (SOL's, at the decision of 13 April 2020) is bought to its target from Firi's cash and, for what that lacks, from the short parts pro rata, paying their costs and the transfer: the twin buys it from the cash of the coins it does not hold, which here is the shorts' collateral;
  - the collateral is one part in the monthly rebalance, as the twin's cash is; money into or out of it is shared among the shorts by how far each is from its weight, and a short grows or shrinks with its collateral; a liquidated short stays closed until money comes in or the coin turns long (the alternative is under Exploratory);
  - funding by UTC day on the size at the close before (a short opened at a close is paid that night's 00:00 rate); none on the day of a liquidation;
  - the collateral's tax cost is what left Firi, the transfer cost included, so the 0.5 % is realised when the money comes back or is lost; Kraken's fees are realised when paid; a tax bill larger than Firi's cash is paid pro rata from the coins and the short parts (the alternative is under Exploratory);
  - the windows' dates: 1 December 2017 to 31 December 2018, 1 November 2021 to 30 November 2022, 1 October 2025 and 6 October 2026 to 23 December 2026.
- Checks: buy and hold run through the long/short engine is B3's engine to the bit; in every long/short run the realised gains add up to the change in value (largest gap 5e-15 of the book), so nothing escapes the tax. `checks.py`, in every run, traces the six long/short books from July 2018 in both funding readings: the funding booked on each of their 91,154 short coin-days equals the raw events recomputed (largest difference 2e-16 of the short's size); all 32 liquidations are at 1.95 times the close at which the short was last sized, on a day whose high reached it, and 0 days had a high at that level without one; after the 2,956 month decisions with a short, 0 were more than 20 % from their collateral; 0 coins were long and short at once; the transfer cost is 0.5 % of all money moved (to 1e-15); and each coin's first close bought it to at least 98 % of its target (after its costs). The holdout's books pass the same checks, its 10 % carry included (5,224 short days).

## Limits

- None of the data is unseen (the pre-registration says so); the holdout was looked at while B5 was written. Only a paper book after 23 December 2026 could test anything new.
- Survivorship cuts the other way here: the five coins are 2026's survivors, and a coin that died would have paid a short. The size of that is unknown.
- Funding is Binance's for a Kraken route; there is none before 2020 (0 then), so the 2018–19 shorts neither paid nor received any. Daily data: a liquidation inside a day is caught by the day's high, but funding uses the close before; no market impact; spreads fixed; the bar is in USD (the NOK run is beside it).

## Exploratory (not pre-registered)

- **Each short's collateral banded on its own**, like a coin, instead of all collateral as one part: 0 of 6 clear, and 0 of the 24 rule-readings pass tests 1–3; DSR 0.293–0.837.
- **Kraken's funding in place of Binance's** for 2026: see above.
- **No cost for moving money** (0 instead of 0.5 % each way; refund, as paid): the long/short books beat their twins in test 1 for 0, test 2 for 0 and test 3 for 0 of 6; the 200-day from July 2018 16.6 %, 3-year median 20.2 %. The 0.5 % decides nothing.
- **A tax bill larger than Firi's cash paid from the short parts first**, as B3 pays it from cash first, instead of pro rata from the coins and the short parts (refund, as paid): the long/short books' net return a year moves by −0.6 to +0.7 points from July 2018 and November 2020; the 200-day's from 15.2 to 15.6 % (July 2018) and from 20.9 to 21.6 % (November 2020). The smallest gap between a long/short book and its twin in test 1 is 9.9 points.
- **A coin turning long on a Monday buying at most its target**, as B3's twin caps a purchase at its cash, instead of with all of its money (refund, as paid): the long/short books' net return a year moves by −1.2 to +0.8 points from July 2018 and November 2020; the 200-day's from 15.2 to 15.4 % (July 2018) and from 20.9 to 21.4 % (November 2020). The smallest gap between a long/short book and its twin in test 1 is 9.9 points.

## After the check

Two independent checks of the first run (a re-implementation of the 200-day rule from the pre-registration, and an audit of the code against it) reported problems on 26 December 2026. Each was verified before anything changed. What changed:

- **A coin's first close was not held.** The pre-registration says a coin without enough history is held, but the long/short books bought SOL at its first decision (13 April 2020) from Firi's cash alone, which a long/short book does not have: all six held no SOL until 1 May while their twins held it. It is now bought to its target from the short parts (*Formulas and choices*).
- **On the first of the month a coin turning long was bought with all of its money, and the rebalance sold what was above its target straight back**: 234k USD of coins bought and sold again in the same decision over the six rules from July 2018 (as paid), each paying Firi's fee and spread twice. It is now bought to its target by the rebalance, as in B3's twin. The same happens on Kraken to a short opened on the first of the month (45k USD, about 1.1 % of it lost to costs); that is left as it was and disclosed.
- **The reproduction is now a gate.** The run stops before any short is added unless B3's re-run is byte for byte, every close is the same and every number compared is identical as Python 3.11 sums; the comparison now covers 1,331 numbers (the periods, all 64 windows, the holdout and the DSR) instead of 86, and 1,331 are identical.
- **The NOK run** was labelled exploratory; the pre-registration lists it beside the bar. It has its own section, with tests 1–2 only, as in B3.
- **Wording:** the short leg split 3–3 in 2019 (it said lost); the README sentence had not been written yet (it said written; it has been since); the evidence that Yahoo had revised nothing is B3's byte-for-byte re-run, not two downloads made the same day; Binance's SOL rates came every 2 or 4 hours in November 2022, not always every 8; the first hindsight window runs from December 2017; the 12 losses at two standard errors are 8 from July 2018 and 4 in the holdout.
- **Added:** Kraken's funding beside B5's month by month, as the pre-registration asks; the hand checks of funding, resets and liquidations are now `checks.py`, run every time over every day.

Net return a year after tax (refund, funding as paid), %: the book as first run → now, and what each fix moved on its own.

| Rule | Jul 2018 | first-close fix alone | first-of-month fix alone | Nov 2020 |
|---|---|---|---|---|
| 50-day | 25.63 → 25.25 | −0.40 | +0.03 | 27.63 → 27.66 |
| 100-day | 12.55 → 12.61 | +0.07 | −0.04 | 6.88 → 6.87 |
| 150-day | 23.98 → 23.99 | +0.05 | −0.01 | 19.61 → 19.57 |
| 200-day | 14.84 → 15.15 | +0.03 | +0.29 | 20.51 → 20.90 |
| 250-day | 14.88 → 15.01 | +0.10 | +0.04 | 26.09 → 26.11 |
| Momentum | −3.73 → −3.43 | +0.16 | +0.13 | −5.30 → −5.15 |

In the four readings the six rules' numbers moved by at most 0.42 points a year in the two periods and 0.21 in the 3-year medians; in the holdout by at most 2e-16 of themselves. The NOK run moved more: its periods by at most 1.53 points, its 3-year medians by up to 3.45 (200-day, refund/as paid: 35.81 → 39.26 %). In NOK the rules decide on NOK closes, so the coins turn on other days than in USD. In the 200-day book from June 2020 the fixes had left the two books 0.05 % apart by late November 2021, enough to decide whether ETH was more than 20 % from its target on 1 December 2021; the books then held different collateral through 2022 (traced by hand). The 20 % band makes every book path-dependent, so its last digits mean less than they seem. The verdict is the same: every rule fails every test in every reading, and its DSR is below 0.95. Not changed, because they are choices and not errors, disclosed under *Formulas and choices*: a coin turning long on a Monday buys with all of its money, and a tax bill larger than Firi's cash is paid pro rata from the coins and the short parts. The re-implementation made the other choice for both; how far each moves the books is now under *Exploratory*, and neither comes near a verdict.

## How to re-run

From `/home/user/Trading`: `.venv/bin/python research/b5_shorts/b5.py --offline` (about 2 minutes, a minute of it re-running B3; `--no-reproduce` skips that), or `research/b5_shorts/reproduce.py --offline` for step 1 alone. The cache defaults to `~/.cache/nordic-signals/b5/` (`--cache DIR`): `b3/` holds B3's own requests, `b5/` the download to 23 December, `funding/` the funding files, unpacked from `data/` (the researchers' download of 24 December 2026, see `data/README.md`). Without `--offline`, missing price files are fetched (13 Yahoo requests 3 s apart and Coin Metrics' btc.csv); Yahoo may have revised history since, which the reproduction step would catch for B3's part.
