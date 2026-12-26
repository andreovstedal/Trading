# Pre-registration: the first backtests (8 October 2026)

Written and committed before any of these backtests was run, so the results cannot shape the questions or the
bars. Anything not listed here is exploratory, and is reported as such.

## The crypto decision: trade or hold?

The question: can trading the coins extract value over holding them, on Firi, after its costs?

- **Data:** Yahoo daily closes for BTC, ETH, XRP, ADA and SOL in USD; Bitcoin alone from July 2010 to June 2018
  as a holdout (Coin Metrics or another public series), which no rule in this project was chosen on.
- **The book:** the account's coin part, 31.25 % BTC and ETH, 12.5 % XRP, ADA and SOL (the 80 % of coins scaled
  to 100 %; the pump.fun part is the same in both books and stays out), rebalanced on the first of each month
  with the 20 % band. A coin without enough history for a rule is held.
- **Costs per trade:** Firi's 0.7 % fee plus the spreads seen in the account, each way: BTC 0.33 %, ETH 1.5 %,
  XRP 1 %, ADA 0.7 %, SOL 1.1 %. Bitcoin's holdout pays Bitcoin's.
- **The rules, all checked on Mondays on Sunday's close unless stated:** the 50-, 100-, 150-, 200- and 250-day
  average; 12-week time-series momentum; buy and hold scaled to 60 % annual volatility; and every month, the 2 of
  the 5 coins with the best 3-month return. Eight rules; no others are tried for this decision.
- **Bar:** a rule is "trading that extracts value" if its net return a year beats buy and hold
  1. from July 2018 and from November 2020 (the README's two periods),
  2. in the median of all 3-year windows starting each month from July 2018,
  3. and, for the average rules and the momentum rule, on Bitcoin alone in the 2010-2018 holdout,

  each after Norwegian tax of 22 % on realised gains (both books sold at the end; losses deductible), and its
  deflated Sharpe ratio for 8 trials is at least 0.95.
- **Decision:** if one or more rules clear the bar, the one with the highest median 3-year net return becomes the
  main crypto account, and buy and hold stays as its yardstick. If none does, buy and hold becomes the main crypto
  account and the 200-day rule stays beside it as the comparison. The pump.fun part stays in both.

## B1: event study of the short-term signals

- **Events, each counted once** (the Norwegian and English versions of a notice are one event):
  new buyback programmes on Oslo (NewsWeb, own shares category, classified by `features.buyback_start`, model v3);
  Swedish insider cluster buying (Finansinspektionen's register, as `features.py` defines a cluster); and, for
  comparison, Norwegian insider purchase notices (NewsWeb).
- **Entry as the account trades:** an event published by the 20:45 UTC decision on day D is bought at the next
  opening; later ones a day later. **Exit** at the close of the 5th trading day, the buying day being the first.
  Also reported: the gap from the previous close to that opening, and 20, 60 and 250 days.
- **Costs:** a round trip of 0.30 % in Oslo and 0.80 % in Stockholm (`paper.costs`).
- **Benchmark:** the market's gross index over the same days (OSEBX GI, OMX Stockholm Benchmark GI).
- **Statistic:** mean net excess return per event, its t-statistic with standard errors clustered by calendar
  month.
- **Bar:** the 5-day trade earns money only if the mean net excess is above 0 with t of at least 2 (the effects are
  published, so this is a replication). Events whose stock Yahoo no longer has are counted and reported.

## B2: the score's price-only part

Momentum (12-1) and low volatility, as `scoring.py` computes them, in equal parts; the top 12 bought, held while
in the top 24, rebalanced monthly; Nordnet's fees and an estimated half-spread. Universe: today's Oslo and
Stockholm stocks on Nordnet's list, so delisted stocks are missing (stated with every number). Benchmark: OSEBX
GI and OMX Stockholm Benchmark GI in the book's country mix, March 2013 to September 2026. This calibrates
turnover, costs and the direction of the momentum effect; it sets no bar and moves no money.

## B4: trading less (added 9 October 2026, before it was run)

B2 found the score's price part earned about what the indexes did after costs of 3.3 % a year, with a quarter of
the book changing every month. The question: does trading less keep the return and cut the costs?

- **The book, data, costs, universe and benchmark are B2's** (`research/b2_prices/`): momentum and low volatility in
  equal parts, the top 12 in equal weights, Nordnet's fees and the estimated half-spread, March 2013 to September
  2026.
- **Three rules, and no others:**
  1. *current:* keep a holding while it ranks in the top 24, check every month (what the account does today);
  2. *wide:* keep it while it ranks in the top 36, check every month;
  3. *quarterly:* keep it while it ranks in the top 24, check in January, April, July and October only.
- **Bar:** a rule replaces *current* in the next stock account if its net return a year beats *current*'s over the
  whole period and in each half (March 2013 to December 2019, January 2020 to September 2026). If both clear it,
  the one with the higher net return over the whole period. Reported with it: turnover, costs, and the monthly
  difference from *current* with its standard error.
- **Caveat:** the account ranks on the whole score (value and quality too), which B4 cannot test, so its turnover
  will differ; the direction of the result is what carries over.

## B5: shorts in crypto bear markets (added 26 December 2026, before it was run)

Since the Krypto account started on 6 October 2026 the five coins have fallen to 25–33 % below their 200-day
averages. On 24 December the hold book was down 64 %. The trend book was down 53 %, and all its coins had been in cash
since mid-November. B3 found that stepping aside to cash did not beat holding. The question: would the trend rules
earn more if they went short below their line instead of going to cash, after realistic costs, funding and tax?

- **Data:**
  - Prices: Yahoo daily USD closes for BTC, ETH, XRP, ADA and SOL, as in B3, now to the close of 23 December 2026.
    The day's high is used for liquidations.
  - Funding: Binance's public archive (data.binance.vision, USDⓈ-M perpetuals, every 8 hours) runs to 30 November
    2026. It starts in January 2020 for BTC, ETH, XRP and ADA, and on 13 September 2020 for SOL. OKX's USDT swaps
    cover 1–23 December 2026. Before a coin's first rate, funding is 0.
  - Holdout: Bitcoin alone, July 2010 to June 2018, from Coin Metrics, as in B3. It has closes only, so its
    liquidations are judged on closes.
- **None of this data is unseen.** B3 used all of these prices. While B5 was being written, an exploratory check ran
  Bitcoin's 200-day rule long/short over 2011–2026, holdout included. Its short leg lost over the whole span and
  won in 2018, 2022 and since October 2025. The holdout stays a test so that B5 can be compared with B3, but it is
  not blind. The only unseen data is what comes after 23 December 2026, and only a paper book can measure that.
- **The book:** B3's book: 31.25 % BTC and ETH, 12.5 % each XRP, ADA and SOL. pump.fun is left out because it is the
  same in every book. The rules check on Mondays, on Sunday's close, and rebalance on the first of the month with
  the 20 % band. A coin without enough history is held. The book keeps all five coins, not only BTC and ETH, because a
  Norwegian retail client can short all five on Kraken's EEA perpetuals (Payward Europe, licensed by CySEC):
  PF_XBTUSD, PF_ETHUSD, PF_XRPUSD, PF_ADAUSD and PF_SOLUSD. Their half-spreads were 0.001–0.008 % on 24 December
  2026. Firi offers spot trading only, and the only −1x product found on Nordnet is on Bitcoin.
- **How a short is held:**
  - When a rule turns a coin short, the coin is sold on Firi as in B3. The kroner become USD collateral on Kraken,
    and a 1x short perpetual of the same size opens at the same close. Turning back reverses this.
  - On the first of the month, a short whose size is more than 20 % away from its collateral's value is reset to
    that value. The collateral counts in the monthly rebalance the way the twin's cash does.
  - If a day's high reaches 1.95 times the price at which a short was last sized, the short is closed at that price
    and its collateral is lost. At that point 95 % of a 1x short's collateral is gone, about where the exchange
    liquidates it.
- **Costs, each way:**
  - long side: as in B3, Firi's 0.7 % fee plus the account's spreads;
  - short side: Kraken's taker fee of 0.05 % plus a half-spread of 0.02 %, the measured spreads rounded up for
    quiet hours;
  - moving money between Firi and Kraken: 0.5 %, an estimate of a bank's NOK/USD exchange cost (0.25–1 %). Firi's own
    USDC book had a 4.5 % spread on 24 December;
  - funding: every 8 hours, the short receives rate × size when the rate is positive and pays it when it is negative.
    There are two readings. *As paid* uses the rates as they were. In *pay only*, the short never receives. That
    mimics a venue without Binance's built-in 0.01 % per 8 hours, about 11 % a year;
  - holdout: there were no perpetuals then, so the short pays 10 % a year, about Bitfinex's average rate for
    borrowing Bitcoin from July 2016 to 2018.
- **Tax:**
  - As in B3: 22 % of each year's net realised gain, everything closed at the end. A year's net loss is either
    refunded or carried forward, and both readings are run.
  - A short's gain is realised when the short is cut or closed, measured against its average entry price.
  - Funding counts as a gain or loss when it is paid. Skatteetaten gives no guidance on this; it is the likeliest
    reading.
  - The run is in USD, as in B3. The same run in NOK is reported but is not part of the bar.
- **The rules, six and no others:** B3's five average rules (50, 100, 150, 200 and 250 days) and its 12-week momentum
  rule. Each goes short wherever B3's version holds cash, and is measured against its long/cash twin: B3's rule
  re-run to 23 December 2026. B3's volatility and top-2 rules never hold cash, so they have no short version. A
  half-short version of the 200-day rule (half the money short, half in cash) is reported but is not a trial,
  because its result falls about halfway between its two twins.
- **Bar:** a rule "makes money by going short" if its net return a year beats both its long/cash twin and buy and hold
  1. from July 2018 and from November 2020,
  2. in the median of the 66 3-year windows starting each month from July 2018 to December 2023 (median against
     median),
  3. on Bitcoin alone in the 2010–2018 holdout.

  Each test is after tax and must pass in all four readings: losses refunded or carried forward, and funding as paid
  or pay only. The rule's deflated Sharpe ratio must also be at least 0.95 for 14 trials: B3's 8 rules re-run to 23
  December plus these 6. It uses daily returns from July 2018, after costs and funding as paid, before tax.
- **Reported beside the bar, not part of it:**
  - each rule's short leg alone (long/short minus its twin) by calendar year, with its standard error;
  - funding received and paid, costs, liquidations and the worst fall;
  - the half-short line;
  - Kraken's 12 months of funding beside Binance's for the same months;
  - the NOK run;
  - three bear markets: December 2017 to December 2018, November 2021 to November 2022, and October 2025 to December
    2026. Also the account's own 6 October to 23 December 2026. These windows are marked as picked with hindsight.
- **Choices fixed with the owner on 26 December 2026:** the drafted defaults (`research/b5_shorts/DRAFT.md`, open
  choices): all six rules, all five coins, Kraken perpetuals as the only route, liquidation at +95 %, 0.5 % each way
  for moving money, both funding readings, USD as the main run, the close of 23 December 2026 as the end, 10 % a year
  for the holdout's carry, the half-short as a reported line, no short book if nothing clears, the short opening at
  the same close as the sale, and funding taxed when paid.
- **Decision:**
  - If one or more rules clear the bar, the one with the highest median 3-year net return becomes a paper short book
    on the Krypto page, beside the trend book. It starts with 100,000 NOK and the trend book's coins and pump.fun part,
    from the first Monday after the result is committed. Its shorts are priced from Kraken's public order book and
    hourly funding, with B5's costs. Nothing is traded. Real money needs its own bar for the paper book's record,
    pre-registered later.
  - If none clears, the trend book stays long/cash and the README's Krypto section says so in one sentence. No other
    short rule is tried on data up to 23 December 2026.
  - The hold book is unchanged either way.
- **Code:** `research/b5_shorts/`, reusing B3's `data.py`, `engine.py` and `stats.py`. Before any short is added, the
  twins must reproduce B3's results to 7 October 2026 exactly.
- **Expected outcome (a judgement, written before running):** none of the six clears; about 75 % sure. The
  literature found that the short side of crypto trend rules loses over whole cycles. Funding is also small or
  negative while the rules are short: below the 200-day line it was 0 to +6 % a year for BTC, ETH, XRP and ADA, and
  about −16 % for SOL.
- **Sources:**
  - Kraken EEA derivatives: https://support.kraken.com/articles/derivatives-offerings-for-eea-clients
  - Kraken fees (0.02 % maker, 0.05 % taker): https://support.kraken.com/articles/fees-for-derivatives-trading-eea
  - Kraken spreads: https://futures.kraken.com/derivatives/api/v3/tickers (24 December 2026, 19:57 UTC)
  - Firi's licence (spot only): https://firi.com/about/financial-supervisory-authority
  - Valour Short Bitcoin: https://valour.com/sv/products/valour-bitcoin-btc-short
  - Funding: https://data.binance.vision and https://www.okx.com/api/v5/public/funding-rate-history
  - Bitfinex borrowing rates: https://api-pub.bitfinex.com/v2/candles/
  - Tax on derivatives: https://www.nordnet.no/faq/skatt-og-skattemelding/beskatning-av-derivater
