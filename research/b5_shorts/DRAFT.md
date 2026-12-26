# B5 draft: shorts in crypto bear markets

**Superseded:** the pre-registration is now the B5 section of `research/PREREGISTRATION.md`, committed on 26 December 2026 before any backtest, with the defaults below. This file keeps the draft and its open choices as they were. Written 24 December 2026 from the research in `NOTES.md`.

## The draft section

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

## Open choices for the owner

Open choices for the owner. The draft's default comes first in each item.

1. **What the rule must beat.** Default: both its long/cash twin and buy and hold, as B3 asked of the main account. Alternative: the twin only. The short book would only sit beside the others as a paper book, so beating the twin already answers "do shorts pay in bad times?". This bar is easier to clear.
2. **Which rules.** Default: all six B3 trend rules with a short side, 14 trials in the deflated Sharpe ratio, so no average is picked by hand. Alternative: the 200-day rule alone, which is the account's own rule. That makes 9 trials, one chance to clear and a simpler story.
3. **Which coins.** Default: all five, since Kraken EEA lists all five. Alternative: BTC and ETH only. Their markets are deeper and their funding has been kinder to shorts. SOL's funding was about −16 % a year while it was below its 200-day line, and since mid-November ADA shorts have paid about 9 % a year.
4. **Route.** Default: Kraken perpetuals only. Alternative: also report a Nordnet-only line on BTC alone, through Valour Short Bitcoin. It costs about 10.5 % a year, resets daily, trades in SEK and has about USD 0.27 M under management. It shows what an ordinary Nordnet account could actually do.
5. **Liquidation level.** Default: Kraken today, at +95 %. Alternative: +60 %, the CFD rule's 50 % close-out. That would apply if Norway follows ESMA's February 2026 view that perpetuals are CFDs.
6. **Exchange cost.** Default: 0.5 % each way, an estimate with low confidence. The owner's bank's real NOK/USD or NOK/EUR price, or Wise's, could replace it.
7. **Funding readings.** Default: two, as paid and pay only, and the rule must clear both. Alternative: as paid only.
8. **Currency.** Default: USD, as in B3, so the twins reproduce B3. Alternative: NOK as the main run. Kroner are the account's currency and the tax's, and in NOK the USD collateral adds an exchange-rate bet.
9. **End date.** Default: the close of 23 December 2026. Alternative: 31 December 2026, a whole tax year, for a week's wait.
10. **Holdout carry.** Default: the short pays 10 % a year. Alternatives: 0 %, or Bitfinex's actual daily rates, which exist only from July 2016.
11. **Half-short.** Default: a reported line. Alternative: a seventh trial. It falls about halfway between its twins, so as a trial it adds little except a more cautious book with a smaller worst fall.
12. **If nothing clears.** Default: no short book. Alternative: run a paper 200-day long/short book anyway, labelled as failing, the way B3 kept the 200-day rule beside holding as a comparison. This is the only way to see unseen data, at the risk of it looking like an endorsement.
13. **Transfer timing.** Default: the short opens at the same close as the sale on Firi. Alternative: a day's delay for the bank transfer to Kraken, which is closer to how money actually moves.
14. **How funding is taxed.** Default: as a gain or loss when paid, since Skatteetaten has no guidance. Alternative: folded into the short's result when it closes. This changes when the tax falls, not how much.
