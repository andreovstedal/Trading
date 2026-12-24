# Research for B5: shorting crypto from Norway (24 December 2026)

Three research reports, kept as written: how a Norwegian private investor can short crypto and what it costs, what the evidence says about trend rules with a short side, and which data a backtest can use. Facts carry their sources; judgements are marked as such.

## How to go short from Norway

**Summary.** I found three working ways for a Norwegian private investor to go short crypto in late 2026. Firi isn't one of them: its MiCA licence from 22 May 2026 covers spot services only, and its public API lists only spot NOK markets. Route 1: Nordnet, through an ordinary aksje- og fondskonto (not an ASK). The only -1x product I could confirm there is Valour Short Bitcoin (CH1149139649, Spotlight, SEK, BTC only). It costs about 10.5 % a year: a 2.5 % fee plus about 8 % to borrow the bitcoin, and the borrowing rate changes. Its assets are only about USD 0.27 M. There is also HANetf's -2x short bitcoin product (TER 2 %), and Vontobel sells short mini futures on the CME bitcoin future with knock-outs. Nordnet Norway access to those two is unconfirmed. I found no ETH, XRP, ADA or SOL short product on Nordnet. Route 2: EU-licensed crypto derivatives venues, which are the cheapest. Kraken (CySEC, MiFID II) and OKX Europe (MFSA, five-year 'X-Perps') both list BTC, ETH, XRP, ADA and SOL. Taker fees are about 0.05 % each way, and retail leverage is up to 10x for now. In February 2026 ESMA said perpetuals are probably CFDs, which would mean a 2:1 cap. Funding is a payment between traders, not a fee: when it is positive, longs pay shorts. Measured from Kraken's public data for the last 12 months, a 1x short received about +3.6 % a year on BTC and +3.5 % on ETH, roughly 0 on XRP and SOL, and paid about 3 % a year on ADA. Since 15 Nov 2026, ADA shorts have paid about 9 % a year. Route 3: CFDs (IG, eToro), which Norway caps at 50 % margin (2:1), with admin or overnight fees of roughly 4-20 % a year. CME micro futures through Interactive Brokers also cover all five coins. Binance stopped new EEA business on 1 Jul 2026, and Bybit EU still has no derivatives licence. Tax (high confidence): gains on crypto, derivatives, CFDs and ETNs/certificates are all 22 % capital income with losses deductible at 22 %, and none of these can go in an ASK. A short through a certificate is taxed the same way as a long one. I found no Skatteetaten guidance on how perp funding payments are taxed, and positions at foreign venues must be reported by the owner. Daily-reset -1x products are path-dependent. In clean falls they did better than a plain short (BTC since 6 Oct 2026: +62 % against +43 % before costs). In choppy years they did worse (XRP 2018: +21 % against +85 %). Held for years they go to zero: 21Shares' short bitcoin ETP lost 99 % from 2020 and has been liquidated. My judgement: the play-money short book should model a 1x, fully collateralised, USD-margined Kraken perpetual short on the same five coins. Use Kraken's real hourly funding (public API, both signs), 0.05 % taker fee plus spread each way, a cost for converting NOK to USD collateral, a liquidation if price roughly doubles, and 22 % tax on realised net gains. A BTC-only Valour SBTC line at 10.5 % a year can run beside it as the Nordnet-only variant, and CFDs aren't worth modelling.

## How to go short crypto from Norway (as of 24 Dec 2026)

Confidence: **H** = high (issuer or regulator page, or my own data), **M** = medium (trade press or several secondary sources agree), **L** = low (conflicting, old or one weak source). Facts and my judgement are kept separate; the judgement is the last section.

### 1. Firi: no way to short (H)
- Finanstilsynet gave Firi its MiCA licence (Art. 63) on 22 May 2026. It covers custody, running a trading platform, crypto-for-money and crypto-for-crypto exchange, order execution and transfers. There is no margin, lending or derivatives. https://firi.com/about/financial-supervisory-authority
- Firi's public API lists only spot markets: ADANOK, BTCNOK, ETHNOK, SOLNOK, USDCNOK, XRPNOK (my call to https://api.firi.com/v2/markets, 24 Dec 2026).
- Derivatives would need a MiFID II licence, which Firi doesn't have. So the shorting has to happen somewhere else.

### 2. Nordnet Norway: listed products
**What exists:**
- **Valour Short Bitcoin (SBTC) SEK** (H)
  - ISIN CH1149139649. Listed on Spotlight Stock Market in SEK, -1x on spot BTC.
  - Costs: management fee 2.5 % plus a borrowing cost of currently 8 % a year that moves with the lending market, so about **10.5 % a year**.
  - AUM about USD 0.27 M.
  - Valour says it is "not designed for a long-term bearish view".
  - nordnet.no lists it as tradable, 0 % loan value, 20 Nordnet owners. The book was empty on 24 Dec, a Swedish market holiday.
  - Whether it resets daily isn't stated (M).
  - Sources: https://valour.com/sv/products/valour-bitcoin-btc-short and https://www.nordnet.no/etp/sertifikat/trackers/liste/valour-short-bitcoin-sbtc-sek-valour-shbtc-sek-spsd
- **HANetf 2x Short Bitcoin ETC** (H for the facts, L for Nordnet NO access)
  - XS2948761114. Daily -2x BTC, TER 2.00 %.
  - Listings: Nasdaq Stockholm 2SBT (SEK), Nasdaq Helsinki 2SBE (EUR), Wiener Börse, Warsaw. Net assets SEK 20.9 M on 30 Nov 2026.
  - It is backed by shares of an underlying fund, so there are costs inside it that the TER doesn't show.
  - Factsheet: https://hanetf.com/wp-content/assets/upload/11-25-Factsheet-2SBT-XS2948761114-en.pdf (the 11-26 file, fetched by me).
- **Vontobel Bitcoin short mini futures** (M for the facts, L for Nordnet NO access)
  - Underlying is the CME Bitcoin future (Jan 2027 contract, USD 47,280 on the page). Open-ended, BTC only. The en-fi list has no ETH products.
  - Example: DE000BE8M0H7, strike 69,725, stop-loss 64,210, leverage 2.14, first traded 17 Dec 2026. Shorts on the list run from leverage 2.1 to 6.3.
  - Financing: the cost is passed on through a daily cut to the strike. The spread isn't shown on the page; it would be in the KID. A short also gains from futures contango, though not from the product itself.
  - Knock-out at the stop-loss.
  - Sources: https://markets.vontobel.com/en-fi/products/leverage/mini-futures?q=Bitcoin and https://markets.vontobel.com/en-se/education/6387/mini-futures
- **21Shares Short Bitcoin ETP (SBTC)** (H)
  - TER 2.5 %, launched Jan 2020, now **liquidated**.
  - justETF shows -99.19 % since inception. That is what holding a -1x crypto short for years does. https://www.justetf.com/en/etf-profile.html?isin=CH0514065058
- I found **no** inverse ETP for ETH, XRP, ADA or SOL on Nordnet. Nordnet's own bull/bear and mini futures (issued by Nordea) showed no crypto underlying (M).

**Accounts and costs:**
- **ASK:** not allowed (H). An ASK may hold only listed EEA shares and equity funds with more than 80 % shares (https://www.skatteetaten.no/person/skatt/hjelp-til-riktig-skatt/aksjer-og-verdipapirer/om/aksjesparekonto-ask/). Nordnet says crypto instruments can only be bought in an aksje- og fondskonto (https://www.nordnet.no/faq/skatt-og-skattemelding/skatt-pa-aksje-og-fondskonto/hvordan-rapportere-krypto-og-bitcoin-instrumenter-i-skattemeldingen).
- **Nordnet trading costs:**
  - Nordic courtage is about 0.035-0.049 % with a minimum of 39-79 NOK (M), plus about 0.25 % currency exchange each way (L): https://www.nordnet.no/kundeservice/prisliste
  - The market maker's spread on small crypto ETPs isn't published. My estimate is 0.5-2 % (L).

### 3. Crypto derivatives venues open to Norwegian residents (EEA, MiFID II)
**Rules:**
- **ESMA, 24 Feb 2026:** perpetual futures are "likely" CFDs. If so, the retail CFD rules apply: 2:1 leverage on crypto, close-out at 50 % of required margin, and negative balance protection.
- **What venues actually do:** on 4 Nov 2026 the licensed venues still let retail clients use up to 10x (M). https://cryptoticker.io/en/perpetuals-mifid-classification-leverage-cap/ and https://cryptoticker.io/en/crypto-futures-exchanges-eu/
- **Norway's CFD rule:** a 50 % margin requirement on crypto CFDs for non-professional clients (H). https://www.finanstilsynet.no/4a74b7/contentassets/f9103634e71d4ea48f817bae942ef13d/forskrift-forbud-begrensning-binare-opsjoner-og-cfder.pdf

**Kraken** (M-H)
- Payward Europe Digital Solutions (CY), CySEC licence 342/17. Offered across the EEA since May 2025; Norway isn't named, but it is in the EEA.
- New clients take an appropriateness test and give a tax ID (TIN). The support page was updated 11 Dec 2026 and says existing clients will be moved to the new entity.
- Perpetual markets include BTC, ETH, XRP, ADA and SOL. Up to 10x, maker/taker 0.02/0.05 %, funding every hour.
- Sources: https://support.kraken.com/articles/derivatives-offerings-for-eea-clients, https://www.kraken.com/be/pro/perps/crypto-perpetuals, https://www.coinperps.com/learn/best-crypto-futures-platforms-in-europe
- Kraken's **spot margin** short costs an opening fee plus a rollover of 0.01-0.02 % every 4 hours, about **22-44 % a year** (M): https://support.kraken.com/articles/us-margin-fees

**OKX Europe** (M)
- MFSA, Malta. "X-Perps" are five-year contracts that work like perpetuals, launched April 2026 in all 30 EEA countries.
- Launch coins included BTC, ETH, ADA, SOL and XRP. Up to 10x, 0.02/0.05 %, funding every 8 hours.
- https://moneycheck.com/okx-launches-europe-x-perps-for-retail-and-institutions-under-mifid-rules/

**Others:**
- **Coinbase Europe** (CySEC): five-year and dated futures, hourly funding, 10x on BTC/ETH. Live in 26 countries; Norway isn't stated (M).
- Also licensed: One Trading (AFM), Robinhood EU, Gemini EU (M).
- **Binance:** stopped new EEA business on 1 Jul 2026 after withdrawing its MiCA application; it has no MiFID licence (M). https://wherelegalcrypto.com/exchanges/binance/norway/
- **Bybit EU** (Austria): MiCA covers spot and margin only; its MiFID application (Sep 2025) was still pending (M).
- **Bitget:** I found no EEA derivatives licence (L).
- **Deribit:** not verified.
- **Hyperliquid:** an unregulated on-chain exchange with no KYC, open to EU residents, with none of the EU investor protections. I wouldn't use it as a realistic route.

**CFDs:**
- **IG** offers all five coins at 50 % retail margin, with a 7.5 % a year admin fee on both sides. Its Irish page says shorts receive 5 % a year on BTC (net), but IG's example elsewhere shows shorts paying 4 % (L, the pages conflict). https://www.ig.com/ie/cryptocurrency/cryptocurrency-cfd-product-details
- **eToro** (CySEC) runs all shorts as CFDs. Its Norwegian page shows a BTC overnight fee of about USD 25.7 per BTC per night, about 20 % a year if shorts pay it (L). https://www.etoro.com/nb-no/trading/fees/cfd-overnight-fees/

**CME futures through Interactive Brokers** (M)
- All five coins have contracts: micro BTC 0.1 BTC, micro ETH 0.1 ETH, micro XRP 2,500 XRP, micro SOL 25 SOL, micro ADA 10,000 ADA (ADA since 9 Feb 2026).
- IBKR commission on micro BTC is USD 0.85 a side, plus exchange fees.
- A short earns the basis (crypto carry), which BIS WP 1087 puts at more than 10 % a year on average; it is lower in bear markets. Contracts have to be rolled.
- Sources: https://www.cmegroup.com/media-room/press-releases/2026/2/11/cme-group-announcesfirsttradesfornewcardanochainlinkandstellarcr, https://www.interactivebrokers.com/en/pricing/commissions-futures.php, https://www.bis.org/publ/work1087.htm

### How funding works (H)
- Funding is a periodic cash payment between longs and shorts, not an exchange fee. Positive means longs pay shorts; negative means shorts pay longs. It keeps the perp near spot. https://blog.kraken.com/product/quick-primer-on-funding-rates
- Binance-style formulas add a fixed interest part of 0.01 % per 8 hours (0.03 % a day, about 11 % a year). So when the market is calm, shorts collect. https://www.binance.com/en/support/faq/360033525031
- Kraken caps funding at ±0.5 % an hour on its multi-collateral perps.

**What a 1x short received or paid on Kraken** (my calculation from Kraken's public `historicalfundingrates`, hourly). Positive means the short received; negative means it paid.

| Contract | Last 12 months | Since 6 Oct 2026 (annualised) | Since 15 Nov 2026 (annualised) |
|---|---|---|---|
| PF_XBTUSD | +3.6 % | +8.0 % | +4.5 % |
| PF_ETHUSD | +3.5 % | +3.9 % | +1.7 % |
| PF_XRPUSD | +0.8 % | +3.5 % | -1.0 % |
| PF_SOLUSD | +0.2 % | +2.1 % | -0.6 % |
| PF_ADAUSD | -3.0 % | -5.8 % | -8.8 % |

So in this bear market, funding is small next to price moves, and it turns against shorts on the weaker coins.

### 4. Norwegian tax (H unless marked)
- **Crypto on its own:** treated as property. Gains are taxable and losses deductible at 22 % capital income, with no 1.72 gross-up. The owner reports it. Exchanges must report to Skatteetaten from 2026 (CARF): https://www.skatteetaten.no/en/press/nyhetsrommet/forventer-at-kryptovaluta-for-milliarder-rapporteres-i-skattemeldingen/
- **Derivatives, options, ETNs, mini futures:** 22 % on gains, losses deductible at the same rate, including when the underlying is shares or an index. https://www.nordnet.no/faq/skatt-og-skattemelding/beskatning-av-derivater
- **ETNs and certificates:** the gain is taxable and the loss deductible; courtage is added to the cost price. https://www.skatteetaten.no/rettskilder/type/handboker/skatte-abc/2024/f-4-finansielle-instrumenter--etp-exchange-traded-products/F-4.009/F-4.012/
- **Certificate or ETP short:** not taxed differently from a long. The gain or loss is on the note itself.
- **Reporting:**
  - Nordnet pre-fills warrants and mini futures with a Norwegian ISIN in NOK.
  - Foreign ISINs (CH, DE, XS) and crypto instruments are reported by the owner under "Andre finansprodukter / virtuelle eiendeler", using Nordnet's årsoppgave.
  - Kraken, OKX, IBKR and CFD positions are reported by the owner.
- **Funding payments:** I found no Skatteetaten guidance on how they are taxed (M-L). They are most likely capital income or cost at 22 %, either when paid or as part of the contract's result.
- **USD/USDC collateral:** creates its own currency or crypto gains and losses, because USDC counts as a crypto asset.
- **Wealth tax:** market value on 1 January.
- **Timing (my reading of the rules):** a short that hedges the long book creates taxable gains as it is closed, while the hold book's loss stays undeductible until its coins are sold.

### 5. Practical risks
- **Liquidation.** A fully collateralised 1x linear short is liquidated when price roughly doubles (+95-98 %, depending on maintenance margin). At 2x it goes at about +45 %. If perps fell under the CFD rules, the 50 % close-out would hit a fully collateralised short at about +60 %. Real reversals have been that big: in 2023 BTC rose 154 % and SOL 917 %.
- **Counterparty:**
  - Kraken and OKX: exchange custody under MiFID client-asset rules.
  - ETNs (Valour, HANetf, 21Shares): issuer risk. 21Shares SBTC was simply wound down.
  - Vontobel and Nordea mini futures: issuer credit risk.
  - CFDs: the broker is the counterparty.
- **Tracking:**
  - Valour's borrowing cost floats (8 % now), and the product has small AUM and a thin book.
  - Products are priced in SEK or EUR, so there is NOK exchange-rate exposure.
  - Mini futures follow a CME future (basis, roll, CME trading hours), not spot.
  - Perps can trade at a premium or discount and pay funding.
- **Knock-out:** mini futures and turbos end at their stop-loss and pay at most a residual value.
- **Daily reset** (my simulation on Yahoo daily closes, before costs, -1x daily reset against a static 1x short):

| Window | Coin | Coin itself | Static short | -1x daily reset |
|---|---|---|---|---|
| 6 Oct-24 Dec 2026 | BTC | -43.5 % | +43.5 % | +62.5 % |
| 6 Oct-24 Dec 2026 | ADA | -52 % | +52 % | +86 % |
| 2022 | XRP | -60 % | +60 % | +20.5 % |
| 2022 | SOL | -94 % | +94 % | +339 % |
| 2018 | XRP | -85 % | +85 % | +21 % |
| 2023 | BTC | +154 % | -154 % (liquidated in practice) | -68 % |
| Jul 2018-Dec 2026 | BTC | +657 % | far below -100 % (liquidated) | -99.4 % (zero) |

  Decay is path-dependent. A clean trend compounds in the short's favour, chop eats it, and over years the product goes to zero.

### Comparison table

| Route | Instruments | Open to a Norwegian retail account? | Yearly cost of holding a 1x short | Cost per round trip | Tax | Main risks |
|---|---|---|---|---|---|---|
| Firi | none (spot only) | – | – | – | – | – |
| Nordnet: Valour SBTC | -1x BTC ETN, SEK, Spotlight | Yes, ordinary account only, not ASK (H) | about 10.5 % (2.5 % fee + about 8 % borrow, variable), plus the daily-reset path effect | about 1-2.5 % (courtage 2 × ~0.04 %, min 39-79 NOK; FX 2 × 0.25 %; spread 0.5-2 % (est.)) | 22 %, losses deductible; owner reports, using the årsoppgave | issuer risk, tiny AUM and liquidity, decay, SEK |
| Nordnet/Nasdaq: HANetf 2SBT | -2x BTC ETC | Listed in Stockholm and Helsinki; Nordnet NO not confirmed (L) | 2 % TER plus the underlying fund's costs (unknown); a -2x product's decay grows with the square of the leverage | similar to Valour | 22 % | decay, can go to zero, issuer risk |
| Vontobel short mini futures | BTC (CME future) at 2-6x | Nordic listing; Nordnet NO not confirmed (L) | issuer financing spread (unpublished; est. 2-5 %), partly offset by contango | spread about 0.1-0.2 % + courtage | 22 % | knock-out, issuer risk, basis and roll, CME hours |
| Kraken EU perps | BTC, ETH, XRP, ADA, SOL | Yes, EEA under CySEC; test + TIN (M-H) | funding: last 12 months +3.6 % (BTC) to -3 % (ADA) a year; plus the cost of USD collateral | taker 0.05 % × 2 + spread, about 0.1-0.2 %; NOK→USD conversion 0.25-1 % via a bank. Firi USDCNOK's spread was 4.5 % on 24 Dec. | 22 %; owner reports; funding treatment unclear | liquidation (~+100 % at 1x), exchange risk, possible 2:1 reclassification |
| OKX Europe X-Perps | same five coins | Yes, all 30 EEA countries (M) | funding every 8 h, same order of size | 0.02/0.05 % | 22 % | same as Kraken |
| Kraken spot margin | spot short | eligible clients (M) | about 22-44 % (rollover) | trading fee + opening fee | 22 % | cost, margin calls |
| CFDs (IG, eToro) | IG: all five | Yes, 2:1 (H) | IG: 7.5 % admin, net about -4 % to +5 % (L); eToro about 20 % (L) | BTC spread from 0.07 %; alts wider | 22 % | 50 % close-out, broker as counterparty, cost |
| CME micro futures (IBKR) | all five coins | Yes, via IBKR Ireland (M) | negative cost: the short earns the basis (historically >10 % a year, lower in bear markets), minus roll | USD 0.85 commission + exchange fees per side, about 0.05-0.1 % | 22 % | margin calls, roll, hours, contract size |
| Binance, Bybit, Bitget, Hyperliquid | – | Binance closed to EEA since 1 Jul 2026; Bybit EU has no derivatives; Hyperliquid is unregulated | – | – | – | regulatory and counterparty |

### My judgement (not facts)
- **What to model for a realistic play-money short book:** a **1x fully collateralised short in Kraken EU's USD-margined perpetuals** (PF_XBTUSD, PF_ETHUSD, PF_XRPUSD, PF_ADAUSD, PF_SOLUSD). It is the only route that is licensed for a Norwegian retail client, covers all five coins and is cheap. It also has fetchable public data:
  - hourly funding from `https://futures.kraken.com/derivatives/api/v4/historicalfundingrates?symbol=PF_XBTUSD`, which worked from here;
  - prices and order books from the same public API.
- **What to include in the model:**
  - 0.05 % taker fee each way plus the measured spread;
  - a one-off NOK→USD cost for the collateral, about 0.5 % via a bank. Firi USDC would be worse, at 0.7 % fee plus a spread that was 4.5 % on 24 Dec;
  - USD/NOK revaluation of the collateral;
  - funding of both signs;
  - liquidation if price reaches about +95 %;
  - 22 % tax on realised net gains, with losses deductible.
- **Optional second line:** Valour SBTC (BTC only, 10.5 % a year, daily reset, SEK) as what someone with only a Nordnet account could actually do.
- **Not worth modelling:** CFDs (dearer, no advantage), Kraken spot margin (dear), and offshore venues.
- **Before any real money:** a short rule needs its own written-down bar. B3 showed that switching between trend and cash didn't beat holding after costs and tax. A short book adds the opposite bet, so in choppy markets its whipsaw costs are about double.
- **Confidence in this recommendation:** medium. The main open questions are whether national regulators force 2:1 on perps (which doesn't matter at 1x) and exactly how Skatteetaten taxes funding payments.

### Scratch files
All under /tmp/claude-0/s/329388330422/scratchpad/shorts/routes-costs/:
- /tmp/claude-0/s/329388330422/scratchpad/shorts/routes-costs/kraken_funding_summary.txt and /tmp/claude-0/s/329388330422/scratchpad/shorts/routes-costs/decay_summary.txt: the results.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/routes-costs/scripts/funding.py and /tmp/claude-0/s/329388330422/scratchpad/shorts/routes-costs/scripts/decay.py: the scripts.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/routes-costs/dl/: the downloads (Kraken funding JSON, Yahoo closes, HANetf factsheets).

I changed nothing in the repository and made no commits.

## What the evidence says

**Summary.** Short answer: no. The evidence gives no good reason to expect a pre-registered trend long/short rule on a few coins to beat trend-to-cash after costs over a full cycle. It also gives no reliable reason to expect it to beat buy-and-hold after tax. I am fairly sure of this, about 75 %. Trend signals in crypto are real, but most of their value comes from the long side, plus the smaller losses from stepping aside. The best evidence that the short side is weak: Han, Kang and Ryu (Review of Asset Pricing Studies, Oct 2026) find time-series momentum is strong but concentrated in bull markets, and that "selling the market when it falls" lost money in most cases. In Liu and Tsyvinski's quintile sorts, even the worst-week quintile had a positive next-week return (+1.07 % a week). An Erasmus master's thesis found 85 % of long-only portfolios significant and no long/short portfolio significant. Cross-sectional crypto momentum (about 3 % a week, Liu, Tsyvinski and Wu) disappears when Bitcoin is shorted in place of the small losing coins, which cannot be shorted. A 2026 replication cuts the published 'trend factor' (CTREND) from 3.87 % to 0.05 % a week, with large losses on concentrated shorts. Against this, Borgards (2014–19, 20 coins) found short trades earned more than long trades, and Man AHL reports that a 10 %-volatility BTC/ETH long/short trend proxy beat holding since 2017. Diversified futures trend following (Hurst, Ooi, Pedersen) made money in 8 of the 10 worst 60/40 drawdowns. But that relies on about 60 weakly correlated markets, while coins correlate at about 0.6. Funding does not reliably pay shorts when trend rules are short. Binance BTC funding averaged about 13.7 % a year in 2020–25 but only 4.3 % in 2022. In 2026 the 30-day average was negative for 67 days running (the longest this decade), and funding turned sharply negative again on 7 Dec 2026. My exploratory, not pre-registered check (BTC, 200-day rule checked on Mondays, 0.2 % cost per unit traded, no funding) found the short leg made money in each bear market picked with hindsight (+46 % in 2018, +82 % in 2022, +42 % from Oct 2025 to 24 Dec 2026). Over the whole sample it lost about 92 % (2011–26), and long/short trailed long/cash: 10 % against 30 % a year from July 2018. Horizons: predictability is strongest at 1 day to 4 weeks and fades by about 16 weeks. That is exactly where Firi's 0.7 % fee and the spreads bite hardest, so if a long/short test is pre-registered at all, expect it to lose to trend-to-cash and set the bar accordingly.

## 1. Verdict (my judgement, separate from the facts below)

- **Long/short against trend-to-cash, coin by coin, horizons of 1–12 months:** I expect it to lose after costs over a full cycle. Confidence about 75 %. The short leg pays inside bear markets but loses in bear-market rallies, in sideways markets and when a recovery starts. Crypto's strong long-run upward drift makes shorting a losing bet on average. When a trend rule is short, funding is usually near zero or negative.
- **Long/short against buy-and-hold after Norwegian tax:** whether it wins depends on the sample period. I see no reliable edge (about 65–70 % confident it would fail a B3-style bar). B3 already showed trend-to-cash fails against holding after tax. Long/short adds yearly taxed gains and short-leg losses.
- **Horizons:** the documented crypto momentum is short: daily and 1–4 weeks (Liu–Tsyvinski; Liu–Tsyvinski–Wu; Borgards daily). It is insignificant by about 16 weeks (LTW: 0.4 % a week, not significant). Short horizons mean high turnover, which 0.7 % a trade plus spreads would largely eat. The slow 100–200-day rules the account uses are where the short leg looks worst.
- **Timing now (24 Dec 2026), my judgement:** a trend short started now would come after a −60 % fall, with funding negative (7 Dec 2026). K33's history shows negative-funding regimes followed by strong rallies (see 4). Hurst et al. say trend following fails at sharp reversals. The setup resembles the late-2018 and late-2022 bottoms, where trend shorts were stopped out by rallies.
- **If it is tested anyway:** pre-register long/short against trend-to-cash (not only against holding) on the same signal. Include historical funding (shorts paying it when it is negative), liquidation and margin, and Norwegian tax. Judge it over full cycles, not peak-to-trough windows. A trend-to-cash rule is already in place, so the bar should be "long/short beats trend-to-cash in all sub-periods".

## 2. Sources: main result, numbers, URL, how sure I am

Confidence: **High** = I read the text myself. **Medium** = abstract or credible secondary summary only. **Low** = weak source or not peer reviewed.

### A. Crypto time-series and trend studies

| Source | Design | Main result (numbers) | Bearing on shorts | Conf. |
|---|---|---|---|---|
| Liu & Tsyvinski, *Risks and Returns of Cryptocurrency*, RFS 34(6) 2021 – https://www.nber.org/papers/w24877 ; https://academic.oup.com/rfs/article-abstract/34/6/2689/5912024 | BTC, ETH, XRP, 2011–2018 | Strong time-series momentum at daily and weekly frequency. One-SD rise in this week's BTC return → +3.16 % next week (VoxEU). Weekly quintile sort: top quintile +11.2 % a week (Sharpe 0.48), bottom +1.07 % a week (another vintage gives +2.60 %). Top beats bottom at 1–4 weeks | Even after the worst weeks the average next week was **positive**. My inference: the momentum is "less up after down", not "down after down", so shorting after falls lost money on average | Medium (figures from snippets; PDF blocked) |
| Liu, Tsyvinski & Wu, *Common Risk Factors in Cryptocurrency*, JF 2022 – https://cowles.yale.edu/sites/default/files/2022-10/LiuTsyvinskiWu2019%20COMMON%20RISK%20FACTORS.pdf | Cross-section, 2014–2018, up to 1,707 coins | 1–4-week momentum long/short ≈ 3 % a week (2.7 % for 1-week). Above-median size 4.2 % a week; below-median 0.6 % (not significant). 16-week momentum 0.4 % a week, not significant | §5.1: "shorting is not readily available for most of the coins". Shorting BTC instead of the loser quintile makes 1-, 2- and 4-week momentum **insignificant**. The profit depends on shorting coins that cannot be shorted | High |
| Han, Kang & Ryu, *Momentum in the Cryptocurrency Market: A Comprehensive Analysis under Realistic Assumptions*, Review of Asset Pricing Studies, advance article 13 Oct 2026 – https://academic.oup.com/raps/advance-article/doi/10.1093/rapstu/raag011/8914819 (WP: SSRN 4675565) | Time-series and cross-sectional momentum, marked to market daily, with liquidation | Abstract (Crossref): "Evidence of time-series momentum is strong, whereas evidence of cross-sectional momentum is almost nonexistent". Many cross-sectional portfolios are liquidated; significant mean returns "often earn negative profits". The mean return alone is an insufficient test | WP text (search snippets): selling the market when it falls "yields negative profits in most cases, implying that time-series momentum is concentrated in a bullish market". The long-when-bullish strategy "defends well against market downturns". Most short-only portfolios fell about 99 % in the 2017 and 2020 bull markets | Abstract high; short-side text medium (one snippet worded it "buys", which contradicts the rest) |
| Borgards, *Dynamic time series momentum of cryptocurrencies*, NAJEF 57 (2021) – https://ideas.repec.org/a/eee/ecofin/v57y2021ics1062940821000590.html (PDF: https://community.portfolio123.com/uploads/short-url/amrMsuqIKzdHcHHyvMud4YNPwZB.pdf) | 20 coins, 2014–2019, daily, 0.2 % fee, no funding or borrow cost | Total net return (sum over trades, coin average): long trades 127 %, **short trades 173 %**. Buy-and-hold 186 % gross with max drawdown −90 %, against −17 % / −15 % for the strategy legs | The one academic case where the short side earned more. The sample is dominated by two bear markets (2014–15, 2018), uses coins that survived, and ignores shorting costs | High |
| Wisselink, MSc thesis, Erasmus 2018 – https://thesis.eur.nl/pub/44390/Wisselink-NJ-483391-BA-thesis.pdf | Three time-series momentum rules, daily rebalancing | 85 % of long-only portfolios had significant excess returns; **no long/short portfolio did** | Direct long/cash vs long/short contrast | Low–medium (thesis) |
| Corbet, Eraslan, Lucey & Sensoy, FRL 31 (2019) – https://econpapers.repec.org/RePEc:eee:finlet:v:31:y:2019:i:c:p:32-37 | 1-minute BTC, MA and breakout rules | Variable-length MA rule best; "buy signals generating higher returns than sell signals" | Sell (short) side weaker | Medium |
| Hudson & Urquhart, *Technical trading and cryptocurrencies*, Ann. Oper. Res. 297 (2021) – https://link.springer.com/article/10.1007/s10479-019-03357-1 | 14,919 rules; BTC, ETH, LTC, XRP | Many rules stay significant after data-snooping corrections; rules "significantly reduce" drawdowns; break-even costs high | Supports trend information and drawdown control. Not specific to shorts | Medium |
| Gerritsen, Bouri, Ramezanifar & Roubaud, FRL 34 (2020) – https://ideas.repec.org/a/eee/finlet/v34y2020ics1544612319303770.html | BTC, Jul 2010–Jan 2019, 7 trend rules | Trading-range breakout rules show significant forecasting power | Covers 2014–15 and 2018 | Medium |
| Detzel, Liu, Strauss, Zhou & Zhu, Financial Management 50(1) 2021 – https://ideas.repec.org/a/bla/finmgt/v50y2021i1p107-137.html | BTC price-to-moving-average ratios | Predict daily BTC returns in and out of sample | Short horizon | Medium |
| Grobys, Ahmed & Sapkota, FRL 32 (2020) – https://ideas.repec.org/a/eee/finlet/v32y2020ics1544612319308852.html | 11 coins, 2016–2018, 20-day MA | Excluding BTC, 8.76 % a year excess return after controlling for the market | Short 2-year sample | Medium |
| Zarattini, Pagani & Barbon, *Catching Crypto Trends*, SFI RP 25-80 (2025) – https://abarbon.com/papers/catching-crypto-trends ; summary https://www.cxoadvisory.com/technical-trading/crypto-asset-trend-following-strategies/ | **Long-only** Donchian ensemble (5–360 days), 25 % volatility target; data free of survivorship bias, 21,616 assets, 2010–Mar 2025 | Top-20 rotation: Sharpe >1.5 net, alpha 10.8 % against BTC. Secondary: BTC ensemble CAGR about 30 %, Sharpe 1.56, max drawdown 19 % at 10 bp; at 50 bp a 5-day model's CAGR drops from 34 % to 18 % | Credible practitioners chose long/cash; costs matter a lot | Medium |
| Fieberg, Liedtke, Poddig, Walker & Zaremba, CTREND, JFQA 60(7) 2025 – https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/trend-factor-for-the-cross-section-of-cryptocurrency-returns/4C1509ACBA33D5DCAF0AC24379148178 | Cross-sectional machine-learning trend factor, >3,000 coins, long/short quintiles | Published weekly mean about 3.87 %; "survives transaction costs" | See next row | Medium |
| Pang & Wang, *The Cryptocurrency Trend Factor Revisited*, arXiv 2611.01951 (Nov 2026) – https://arxiv.org/pdf/2611.01951 | Replication with the original code | Correcting timing/look-ahead first raises the mean from 4.07 % to 4.25 % a week but lowers Sharpe from 2.08 to 1.48. The full correction gives a mean of **0.05 %**, Sharpe 0.01, alpha −1.38 % (not significant), with "large losses on concentrated short positions". Full long/short net under the lowest costs: **−0.87 % a week** | Look-ahead and implementation bias; the short leg is the problem | High |

### B. Trend following outside crypto (the source of the "trend makes money in bad times" idea)

- **Moskowitz, Ooi & Pedersen, *Time Series Momentum*, JFE 104(2) 2012** – https://econpapers.repec.org/RePEc:eee:jfinec:v:104:y:2012:i:2:p:228-250. 58 futures and forwards; 12-month lookback, 1-month hold. Significant in every one of the 58; persists 1–12 months, then partly reverses; a diversified portfolio does best in extreme markets. Futures make shorting cheap and symmetric. Conf. high.
- **Hurst, Ooi & Pedersen, *A Century of Evidence on Trend-Following Investing*, JPM 2017** – https://fairmodel.econ.yale.edu/ec439/hurst.pdf. 67 markets, 1880–2016, long/short, 10 % volatility target. Positive in every decade. **The average single-market Sharpe is only about 0.4 gross**; the high portfolio Sharpe comes from diversification. Did well in 8 of the 10 worst 60/40 drawdowns because bear markets unfold gradually (about 15 months on average). "May not perform well in bear markets that occur very rapidly"; its own worst drawdowns (up to about 25 %) come in sharp reversals. Bear vs bull difference "only marginally significant". Conf. high.
- **Man Group (Rzym & Abou Zeid), *In Crypto We Trend*, Dec 2024** – https://www.man.com/insights/in-crypto-we-trend. Average high-frequency pairwise correlation between coins is about 0.6. With an MA-crossover model including shorting costs and availability, the best Sharpe comes at about 10–15 coins (breakouts about 10). The Sharpe is "higher than expected… probably a function of the short history". Bloomberg (3 Apr 2024, https://www.bloomberg.com/news/articles/2024-04-03/quant-momentum-trade-is-hot-again-in-crypto-amid-sharp-reversal) reports that a Man AHL long/short trend proxy in BTC and ETH beat buy-and-hold since 2017 at 10 % volatility. Conf. medium (only the summary, no numbers).
- **Coinbase Institutional, *Trend following in uncertain times*, Sep 2022** – https://www.coinbase.com/institutional/research-insights/research/monthly-outlook/trend-following-in-uncertain-times-september-2022. Profitable cumulatively over several years, but 2022 was "highly variable". The Jul–Aug 2022 bear-market rally hurt time-series momentum; "the infrastructure in crypto is not necessarily there to quickly short assets". Conf. medium (page blocked; from snippet).
- **Monash Centre for Financial Studies, *Trend-following strategies for crypto investors* (2023)** – https://www.monash.edu/business/mcfs/our-research/all-projects/investment-strategy/trend-following-strategies-for-crypto-investors. Shorter lookbacks give higher Sharpe, but costs from frequent rebalancing cut profits. Conf. low–medium.
- **Grayscale, *The Trend is Your Friend* (2023)** – https://research.grayscale.com/reports/the-trend-is-your-friend-managing-bitcoins-volatility-with-momentum-signals. Long/cash rules (50-day MA; a 20/100 crossover) beat holding BTC 2012–2023 in a backtest. Conf. low–medium (excerpts only).
- **Weak or vendor evidence (shown as examples of overfitting):**
  - Rozario et al., arXiv 2009.12155 (2020): "255 % walk-forward annualised" with "hyper-optimised" windows.
  - Bui & Nguyen, arXiv 2602.11708 (Feb 2026), a vendor paper: claims a 70/30 long/short with Sharpe 2.41 for 2022–24. Even so, its bear regime has Sharpe −0.31 (−4.2 % a year), and it weights 70/30 because of crypto's "structural positive drift". Its 1- and 3-month benchmarks: Sharpe 0.65 / 0.54, max drawdown −35 % / −38 %.
  - Kumar & Jenefer, Zenodo (Apr 2026), https://zenodo.org/records/19671502: volatility-scaled time-series momentum, 2018–Mar 2026; Sharpe 0.82 before vs 1.22 after the spot ETF, p = 0.58.
  - Gbadebo, BATP 2026, https://www.journals.vu.lt/BATP/lt/article/download/44540/42590/138419: 31.96 % a year, 2020–Oct 2025.
  - Conf. low.

### C. Funding and borrowing

- **He, Manela, Ross & von Wachter, *Fundamentals of Perpetual Futures*, arXiv 2212.06888 v5 (2024)** – https://arxiv.org/abs/2212.06888. Longs pay shorts when the perpetual trades above spot. Funding was "substantially negative" in March 2020 and "highly positive" in early 2021. Deviations are much larger than in currency markets; an arbitrage strategy reaches Sharpe 1.8 on BTC at high costs. Conf. high.
- **Schmeling, Schrimpf & Todorov, *Crypto carry*, BIS WP 1087 / Management Science** – https://www.bis.org/publ/work1087.htm. Carry averages above 10 % a year and can reach 40–60 %. It is driven by trend-chasing small leveraged investors in booms, and high carry predicts crashes. Conf. medium–high. *My judgement:* carry is high when trend rules are long, not when they are short.
- **Haghani & White (Elm Wealth), *Perpetual Futures*, 4 Aug 2026** – https://elmwealth.com/perpetual-futures/. Binance BTC perpetual funding averaged about 13.7 % a year over 2020–25, against T-bills 3.1 %. By year: 2020 18.8 %, 2021 35.9 %, **2022 4.3 %** (bear), 2023 8.2 %, 2024 12.7 %, 2025 5.3 %. The 0.01 % per 8 hours base rate is about 11 % a year. Conf. high (their table; Binance data).
- **K33 via The Block**:
  - 15 Apr 2026, https://www.theblock.co/amp/post/397531/bitcoin-breakout-odds-rise-negative-funding-streak-mirrors-bottoming-regimes-k33: the BTC 30-day average funding was negative for 46 days, matching the late-2022 bear bottom.
  - 6 May 2026, https://www.theblock.co/amp/post/400182/bitcoin-longest-negative-funding-streak-this-decade-k33-flags-short-squeeze-risk: the streak reached **67 days, the longest this decade**. Earlier streaks: Mar–May 2020 (63 days) and Jun–Aug 2021 (49 days). BTC was back above $82k. Buying in negative-funding regimes (Oct 2018–2026) won 83–96 % of the time at 30–360 days, against 55–70 % for a random entry.
  - Conf. high that they reported this; the trading claim itself is K33's.
- **Santiment via edgeX/CryptoNews, 8 Dec 2026** – https://pro.edgex.exchange/en-US/news/article/bitcoin-funding-rates-six-month-low. Binance BTC funding "turned sharply negative", a six-month low on 7 Dec 2026; squeeze risk flagged. Conf. medium.
- **Borrowing:** LTW (above) say most coins cannot readily be shorted. Man's model includes shorting costs and availability. *My judgement:* tokens like the pump.fun part are in practice unshortable.

### D. Known biases in this literature

- **Survivorship:** Ammann, Liebi, Stöckl et al., *Survivorship and Delisting Bias in Cryptocurrency Markets* (St. Gallen WP 2022), https://alexandria.unisg.ch/handle/20.500.14171/108037: 3,904 coins, 2014–2021. Bias is **0.93 % a year value-weighted, 62.19 % a year equal-weighted**; the size premium is overstated by about 50 %. It flatters long legs of survivors. Shorts of dead coins would look good, but those coins usually could not be shorted.
- **Look-ahead / timing:** Pang & Wang (CTREND, above).
- **Data mining:** thousands of rules and optimised windows (Hudson & Urquhart corrected for it; Rozario et al. did not). Hurst's pre-1985 out-of-sample decades are the strongest counter-evidence, but only outside crypto.
- **Window choice:** studies that start after 2017 or 2021 contain one or two bear markets. Results shift with the start date (Borgards admits this).
- **Mean ≠ profit:** fat tails and liquidation (Han et al.).

## 3. Exploratory check (not pre-registered; my calculation)

Setup:
- BTC/USD daily, Coin Metrics to 16 Sep 2014, then Yahoo to 24 Dec 2026, read from the data agent's files.
- 200-day average checked on Mondays; the position starts the next day. Long/cash = 1/0; long/short = 1/−1.
- Cost 0.2 % per unit of turnover; no funding, no tax, USD.
- Scripts and output: /tmp/claude-0/s/329388330422/scratchpad/shorts/evidence/calc/btc_ls.py, /tmp/claude-0/s/329388330422/scratchpad/shorts/evidence/calc/yearly.py, /tmp/claude-0/s/329388330422/scratchpad/shorts/evidence/calc/btc_ls_output.txt

| Window (picked with hindsight) | Hold % | Long/cash % | Long/short % | Short leg % |
|---|---|---|---|---|
| 2013-12-04 → 2015-01-14 bear | −83.1 | −61.6 | −42.1 | +52.2 |
| 2017-12-17 → 2018-12-15 bear | −83.4 | −65.7 | −50.2 | +46.4 |
| 2019-06 → 2020-03 chop | −57.8 | −43.8 | −41.7 | +4.8 |
| 2021-11-08 → 2022-11-21 bear | −75.1 | −32.7 | +21.4 | +81.5 |
| 2024-03 → 2024-10 range | −1.8 | −30.4 | −53.4 | −32.6 |
| 2025-10-06 → 2026-12-24 bear | −60.7 | −29.6 | −0.4 | +42.2 |

Whole periods (a year):

| Period | Hold | Long/cash | Long/short | Short leg overall |
|---|---|---|---|---|
| 2011–2026 | 98.8 % | 107.5 % | 76.2 % | −92 % |
| From Jul 2018 | 27.0 % | 30.0 % | 10.1 % | −74 % |

- **By calendar year:** the short leg made money only in 2018 (+21.6 %), 2022 (+87.3 %) and 2026 to date (+20.0 %). It lost in the other 10 years in which it was used, including the 2014 bear year (−6.8 %) and 2015 (−25.3 %).
- **Robustness:** the same pattern holds with 50-, 100- and 150-day averages, with 0.7 % costs, and with shorts paying 10 % a year or receiving 8 % a year. Long/short trails long/cash in every case, and the short leg loses over the whole sample.
- **Limits:** one coin, in-sample, closing prices, no slippage, liquidation or tax, not NOK.

## 4. Facts vs judgement

**Facts** are what the cited sources report (sections 2 and 3). **Judgement** is mine:
- the expected sign of a pre-registered test;
- the 65–75 % confidence levels;
- the reading that funding is "on" mainly when trend rules are long;
- the analogy of today to past bottoms.

I could not read these full texts: Liu–Tsyvinski (NBER), Han et al. (paywalled), Coinbase, Grayscale and Monash. Their figures come from abstracts or search snippets.

## Data for a backtest

**Summary.** Enough data is reachable to backtest crypto shorts from 2019 on. Funding history before 2019 (BitMEX) could not be fetched.

What worked:
- **Yahoo daily prices** for all five coins and USDNOK. BTC starts 2014-09-17, ETH/XRP/ADA 2017-11-09, SOL 2020-04-10, USDNOK 2001-07-15. The requested `range=max&interval=1d` URL does not give daily bars: Yahoo sent monthly bars for BTC and USDNOK and weekly bars for the others. Asking with `period1`/`period2` gives daily bars.
- **Short and inverse ETPs on Yahoo:** BITI (from 2022-06), SBIT, BTCZ, SETH, ETHD, BITI.TO (from 2021-04), the Leverage Shares -3x products, and 2SBT.ST (a 2x short Bitcoin product listed in Stockholm, from 2025-07). I found none for SOL, XRP or ADA.
- **Funding history:**
  - Binance, through its public file archive (data.binance.vision), 2020-01 to 2026-11. The Binance API itself is blocked.
  - Deribit, hourly, BTC/ETH from 2019-04-30 and XRP/ADA/SOL from 2022-03.
  - OKX, 2021-09 to now, missing Oct 2021 to mid-Jan 2022.
  - Hyperliquid, from 2023.
  - Kraken, last 12 months only.
- **Other:** Coin Metrics CSVs (BTC back to 2010, but they end 2026-05-23) and Bitfinex daily rates for borrowing a coin to short it (from 2016-07).

Blocked:
- Binance API: HTTP 451, "restricted location".
- Bybit: HTTP 403, CloudFront blocks the country.
- BitMEX: HTTP 403. Its homepage says it "ceased trading on 23 September 2026"; I have not checked that anywhere else.
- Coin Metrics funding API: HTTP 403, needs credentials.

What the funding numbers say (positive means a short would have received it):
- **Binance USD-margined BTC, % a year:** 2020 +17.2, 2021 +30.6, 2022 +4.2, 2023 +7.9, 2024 +11.9, 2025 +5.1, 2026 (to 30 Nov) +3.4. Rates were positive 76–93% of the time. ETH, XRP and ADA look similar, with 2021 at +37 to +48%.
- **SOL** is the exception: 2022 was -38% on Binance and -41 to -48% at OKX and Deribit.
- **Deribit** runs lower than Binance: BTC 2019 +14.6, 2022 -2.3, 2026 +1.4. I believe Binance-style funding has a built-in baseline of about 11% a year that Deribit's formula lacks, but I'm only moderately sure of that.
- **When the coin was below its 200-day average** (when a trend short would be open), funding was only about 0 to +6% a year for BTC/ETH/XRP/ADA on USDT-margined perps, slightly negative on Deribit's coin-margined perps, and -15 to -17% for SOL (shorts paid). Above the average it was +9 to +26%. So the big payments to shorts came in rising markets, when shorting loses.
- **Since 6 Oct 2026:** about +0.5 to +7.7% a year on USDT-margined perps, about 0 on Deribit, and -6.4% for ADA on Hyperliquid.

The prices cross-check with your figures: BTC is down 42.9% in NOK from 6 Oct to the 23 Dec close, and all five coins are 25–33% below their 200-day averages.

How sure I am: high on the downloaded data and how I computed the stats; medium on why the venues differ; low on the Bitfinex borrow rates (thin market, many days at 0) and on my rough estimate of how far the ETPs drift from a plain -1x short.

## Files (all under /tmp/claude-0/s/329388330422/scratchpad/shorts/)
- /tmp/claude-0/s/329388330422/scratchpad/shorts/data/README.md: what each file is, the exact URL and method used, date ranges, data faults, and what was blocked.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/data/yahoo_daily.csv: 33 symbols, daily bars. The log is in /tmp/claude-0/s/329388330422/scratchpad/shorts/data/yahoo_log.json.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/data/funding_binance.csv, funding_deribit.csv, funding_okx.csv, funding_hyperliquid.csv and funding_kraken.csv (same folder): one file per source.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/data/borrow_bitfinex_funding.csv: Bitfinex rates for borrowing a coin, per day.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/data/coinmetrics_prices.csv: parsed prices. The raw Coin Metrics CSVs are in /tmp/claude-0/s/329388330422/scratchpad/shorts/data/raw/coinmetrics/.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/data/funding_stats.json and /tmp/claude-0/s/329388330422/scratchpad/shorts/data/funding_stats_by_year.csv: the derived funding statistics.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/data_sources/funding_tables.md: the full tables, every venue, coin and year.
- /tmp/claude-0/s/329388330422/scratchpad/shorts/data_sources/etp_tracking.txt and /tmp/claude-0/s/329388330422/scratchpad/shorts/data_sources/borrow_stats.txt: the ETP drift estimate and the yearly borrow rates.
- Scripts are in /tmp/claude-0/s/329388330422/scratchpad/shorts/data_sources/scripts/: common.py, yahoo.py, binance.py, deribit.py, okx.py, misc.py (Coin Metrics, Kraken, Hyperliquid), bitfinex.py, stats.py, table.py, etp.py, borrow_stats.py. Run them with `/home/user/Trading/.venv/bin/python -I`.
- Raw responses are under /tmp/claude-0/s/329388330422/scratchpad/shorts/data/raw/ (about 150 MB in total).

## 1. Yahoo (facts)
- **URL that works:** `https://query2.finance.yahoo.com/v8/finance/chart/<sym>?period1=0&period2=<now>&interval=1d`, with a browser User-Agent and 3 s between requests. Every request returned 200 and none were rate-limited.
- **`range=max&interval=1d` does not give daily bars.** BTC-USD came back as 148 monthly bars (from 2014-10), USDNOK=X as 306 monthly bars (from 2001-07), and ETH/XRP/ADA/SOL as weekly bars. B3's `research/b3_crypto/data.py` already notes this and uses `period1`/`period2`.

| symbol | first daily bar | bars | note |
|---|---|---|---|
| BTC-USD | 2014-09-17 | 4482 | no missing day |
| ETH-USD, XRP-USD, ADA-USD | 2017-11-09 | 3333 each | |
| SOL-USD | 2020-04-10 | 2450 | |
| USDNOK=X | 2001-07-15 | 6444 | weekdays only |

**Short and inverse products found with Yahoo's search** (`/v1/finance/search`):

| symbol | product | first bar | bars |
|---|---|---|---|
| BITI | ProShares Short Bitcoin, -1x | 2022-06-21 | 1134 |
| SBIT | ProShares UltraShort Bitcoin, -2x | 2024-04-02 | 687 |
| BTCZ | T-Rex 2X Inverse Bitcoin | 2024-07-10 | 619 |
| SETH | ProShares Short Ether | 2023-11-02 | 789 |
| ETHD | ProShares UltraShort Ether | 2024-06-07 | 640 |
| BITIX | ProFunds Short Bitcoin (mutual fund) | 2023-05-17 | 905 |
| BITI.TO | BetaPro Inverse Bitcoin ETF, CAD | 2021-04-15 | 1431 |
| BTC3S.SW, ETH3S.SW | Leverage Shares -3x, USD | 2025-11-24 | 270 each |
| LBTC3S.MI | Leverage Shares -3x Bitcoin, EUR | 2026-03-18 | 196 |
| 2SBT.ST | 2x Short Bitcoin ETP by HAN, Stockholm, SEK | 2025-07-07 | 362 |

- BITI-U.TO, BITI.NE, LETH3S.MI and 2SBE.HE (Helsinki) have only 1–16 bars.
- I found no short SOL, XRP or ADA product.
- **Reference series:** BTC=F (CME front month, rolled, from 2017-12-18), ETH=F (from 2021-02-05) and BITO (long Bitcoin futures ETF, from 2021-10-20). MBT=F, SOL=F and XRP=F return only today's bar.

**My rough estimate of ETP drift** (a judgement, not a precise result). I compared each ETP's yearly return with a synthetic short of the same size, rebalanced daily, built from the coin's Yahoo closes. The ETF closes and the coin closes are 3–4 hours apart, so day-to-day correlation is only about 0.9. Results, in percentage points a year (positive means the ETP did better than the synthetic short):

| ETP | drift | years |
|---|---|---|
| BITI | +4.4 | 4.5 |
| SBIT | +5.8 | |
| BTCZ | +1.4 | |
| SETH | +6.7 | |
| ETHD | +4.0 | |
| BITI.TO | +4.0 | |
| BITO (long) | -4.8 | lagged spot |

That fits short futures earning the futures premium (and interest on cash) while long futures pay it. The European ETPs have too short a history to say anything.

## 2. Funding history: what worked and what was blocked (facts)

| source | result | coverage |
|---|---|---|
| Binance API (`fapi.binance.com/fapi/v1/fundingRate`, also `api.binance.com`) | HTTP 451: "Service unavailable from a restricted location according to 'b. Eligibility' in https://www.binance.com/en/terms" | — |
| Binance archive, https://data.binance.vision (listed through the s3-ap-northeast-1 bucket API) | works | USD-margined BTC/ETH 2020-01-01, XRP 2020-01-06, ADA 2020-01-19, SOL 2020-09-13, all to 2026-11-30. No Sept–Dec 2019 and no Dec 2026 yet. Coin-margined 2022-07 to 2026-06 |
| Bybit (`api.bybit.com/v5/market/funding/history`) | HTTP 403: "The Amazon CloudFront distribution is configured to block access from your country" | public.bybit.com is reachable but holds only trades, klines, premium index and spot index, no funding |
| OKX | works: archive files listed by `/api/v5/public/market-data-history?module=3` (10-month windows at most), plus `/api/v5/public/funding-rate-history` for about the last 3 months | 2021-09-01 to 2026-12-24, missing 2021-10-01 to 2022-01-16. The archive returned no files for 2019–2020 |
| BitMEX (`www.bitmex.com/api/v1/funding?symbol=XBTUSD`) | HTTP 403 CloudFront error | public.bitmex.com redirects to bitmex.com, whose meta description says "BitMEX ceased trading on 23 September 2026. All exchange services have ended." Not checked elsewhere. **No 2016–2019 funding obtained** |
| Deribit (`/api/v2/public/get_funding_rate_history`) | works; at most about 744 hourly rows per call | BTC-PERPETUAL and ETH-PERPETUAL from 2019-04-30 (empty before that, though BTC-PERPETUAL was listed 2018-08-14); USDC-settled BTC/ETH/XRP/ADA/SOL from 2022-03. I checked that 8 consecutive `interest_1h` values sum to `interest_8h` |
| Hyperliquid (POST https://api.hyperliquid.xyz/info) | works | BTC/ETH/SOL 2023-05-12, XRP 2023-06-18, ADA 2023-10-22 |
| Kraken Futures (`/derivatives/api/v4/historicalfundingrates`) | works but returns only the last ~12 months (2025-12-17 onward) | PI_ coin-margined contracts end 2026-10-30 and give odd values (PI_XRPUSD +273% a year), so I left them out |
| Coin Metrics community API, funding | HTTP 403, needs credentials | — |
| Gate.io, KuCoin, Bitget, HTX, dYdX indexer, Bitfinex derivatives status, CoinGecko | reachable (200) | not downloaded |

**Data faults:**
- Binance's ADAUSD_PERP file for Nov 2022 repeats rows (1305 rows for 90 funding events). The stats remove duplicates by minute.
- Binance's coin-margined monthly files lack the last day of each month.

## Funding statistics
**Method.** Annualised rate = sum of rates ÷ hours covered × 8760, in % a year, simple (not compounded). Share positive (in brackets) is the share of hours with a positive rate. A positive rate is what a short received; a negative one is what it paid. 2026 runs to 24 Dec, except Binance, which runs to 30 Nov.

| coin | series | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | all |
|---|---|---|---|---|---|---|---|---|---|---|
| BTC | Binance USDT | – | +17.2 (86) | +30.6 (93) | +4.2 (78) | +7.9 (90) | +11.9 (92) | +5.1 (87) | +3.4 (76) | +11.6 (86) |
| BTC | Deribit coin-margined | +14.6 (62), from 30 Apr | +9.2 (65) | +16.5 (73) | -2.3 (30) | +6.9 (66) | +10.3 (78) | +5.4 (68) | +1.4 (54) | +7.5 (62) |
| BTC | OKX USDT | | | | +1.6 (61) | +6.0 (68) | +11.5 (82) | +4.9 (82) | +3.6 (77) | |
| BTC | Hyperliquid | | | | | +15.1 (77), from May | +24.1 (96) | +10.6 (91) | +5.7 (80) | |
| ETH | Binance USDT | – | +27.4 (97) | +37.5 (96) | +0.8 (66) | +8.3 (91) | +13.0 (96) | +4.9 (84) | +2.2 (71) | +13.6 (86) |
| ETH | Deribit coin-margined | +9.9 (54) | +6.3 (59) | +17.3 (63) | -6.1 (27) | +7.9 (70) | +8.4 (74) | +1.0 (47) | +1.1 (49) | +5.6 (55) |
| XRP | Binance USDT | – | +24.6 (95) | +48.1 (96) | +0.0 (60) | +8.2 (84) | +14.2 (93) | +3.5 (71) | +0.6 (56) | +14.3 (80) |
| ADA | Binance USDT | – | +26.2 (94) | +39.9 (93) | -1.0 (59) | +7.2 (83) | +13.9 (92) | +4.1 (76) | +1.4 (61) | +13.2 (80) |
| SOL | Binance USDT | – | -12.5 (75), from Sept | +28.6 (95) | -38.0 (57) | +1.3 (72) | +13.6 (90) | +0.3 (60) | -0.3 (56) | +0.3 (72) |
| SOL | Deribit USDC | | | | -47.7 (17) | +3.2 (62) | +23.0 (78) | +3.4 (52) | +2.8 (55) | |
| SOL | OKX USDT | | | | -41.1 (39) | -0.1 (56) | +14.9 (80) | +0.4 (58) | +0.6 (58) | |

**By trend state.** Funding when the coin's previous close was below its 200-day average, versus above it, in % a year (share positive):

| coin | Binance USDT | Deribit | OKX | Hyperliquid |
|---|---|---|---|---|
| BTC | +3.4 (75) vs +17.4 (94) | -0.8 vs +13.3 | +2.0 vs +8.8 | +5.0 vs +19.3 |
| ETH | +2.9 vs +21.6 | -3.5 vs +12.7 | +0.1 vs +9.5 | +5.7 vs +22.2 |
| XRP | +6.5 vs +22.4 | -0.9 vs +12.3 | +1.4 vs +9.0 | +3.5 vs +14.2 |
| ADA | +2.4 vs +26.3 | +4.5 vs +43.1 | -0.1 vs +11.9 | +0.6 vs +19.9 |
| SOL | -16.4 vs +15.7 | -15.5 vs +18.7 | -15.0 vs +10.6 | -0.2 vs +22.9 |

**Since 6 Oct 2026**, in % a year:

| venue | BTC | ETH | XRP | ADA | SOL |
|---|---|---|---|---|---|
| Binance (to 30 Nov) | +5.5 | +3.2 | +4.4 | +0.6 | +3.4 |
| OKX | +4.4 | +2.2 | +3.3 | +0.5 | +3.0 |
| Hyperliquid | +7.7 | +5.9 | +3.6 | -6.4 | +4.6 |
| Deribit | -0.7 | +0.1 | +2.3 | -4.8 | +3.2 |

## 4. Other useful data
- **Coin Metrics community CSVs** (https://raw.githubusercontent.com/coinmetrics/data/master/csv/<asset>.csv, the source B3 used for its 2010–2018 Bitcoin holdout). `PriceUSD` runs: BTC 2010-07-18, ETH 2015-08-08, XRP 2014-08-15, ADA 2017-12-01. **All end 2026-05-23**, and the SOL file has no price column. So these CSVs can't price anything after 23 May 2026; the 2026-10 to 12 period needs Yahoo.
- **Bitfinex borrow rates** (https://api-pub.bitfinex.com/v2/candles/trade:1D:f<COIN>:p2/hist), mean of the daily closing rate × 365, in % a year:

| year | BTC | ETH | SOL | USD |
|---|---|---|---|---|
| 2016 (from Jul) | 7.8 | 6.6 | – | 19.2 |
| 2017 | 15.9 | 7.0 | – | 29.8 |
| 2018 | 5.7 | 4.7 | – | 9.4 |
| 2019 | 2.5 | 1.5 | – | 13.1 |
| 2020 | 4.1 | 2.1 | – | 13.5 |
| 2021 | 0.9 | 2.6 | 16.3 | 7.7 |
| 2022 | 0.4 | 2.8 | 18.9 | 6.9 |
| 2023 to 2026 | 0.0–0.1 | 0.5–2.0 | 2.2–7.9 | 6–8 |

These rates are thin: many days close at 0, so treat them as low-confidence.

## Judgement (not fact)
1. A short backtest for 2019/2020–2026 can use real funding: Binance's archive as the main series, and Deribit for BTC/ETH from 30 Apr 2019. For 2010–2018 there is no funding series from here. A holdout would need an assumed carry, for example a 0.01% per 8 h baseline (about 11% a year), or Bitfinex borrow rates as a cost for a margin short.
2. Shorts were paid well mainly in bull markets (2020–21, 2024). Below the 200-day average, which is when the trend book is in cash, funding is small for BTC/ETH/XRP/ADA and negative for SOL. So funding income won't rescue a trend short; its result depends almost entirely on price.
3. Venues differ by several points a year. Binance, OKX and Hyperliquid include a fixed interest part (0.01% per 8 h) that Deribit's formula doesn't, as far as I recall. I'm moderately sure of that and did not fetch the exchanges' documentation. A backtest should state which venue it assumes and test at least two.
4. The US inverse ETFs (BITI and others) give 2–4 years of real after-cost history of holding a short. For SOL, XRP and ADA there is no such product on Yahoo.

## Sources
- Yahoo chart and search APIs: https://query2.finance.yahoo.com/v8/finance/chart/ and https://query2.finance.yahoo.com/v1/finance/search
- Binance archive: https://data.binance.vision/ (bucket listing https://s3-ap-northeast-1.amazonaws.com/data.binance.vision); Binance terms cited in the 451 reply: https://www.binance.com/en/terms
- Deribit: https://www.deribit.com/api/v2/public/get_funding_rate_history
- OKX: https://www.okx.com/api/v5/public/market-data-history and https://www.okx.com/api/v5/public/funding-rate-history; archive files under https://static.okx.com/cdn/okex/traderecords/swaprates/monthly/
- Hyperliquid: https://api.hyperliquid.xyz/info
- Kraken Futures: https://futures.kraken.com/derivatives/api/v4/historicalfundingrates
- Bitfinex: https://api-pub.bitfinex.com/v2/candles/
- Coin Metrics: https://github.com/coinmetrics/data
- Blocked: https://api.bybit.com, https://www.bitmex.com/api/v1/funding, https://community-api.coinmetrics.io
- Web search lead, not used as data: [BitMEX funding-rate analysis, May 2016–May 2025](https://blog.bitmex.com/2025q2-derivatives-report). It now redirects, and the URL returns 404.
- Other leads from the search, not used: [Tardis.dev BitMEX docs](https://docs.tardis.dev/historical-data-details/bitmex), [historical-funding-rates-fetcher](https://github.com/supervik/historical-funding-rates-fetcher), [bitmex_historical_scraper](https://www.github.com/bmoscon/bitmex_historical_scraper), [CryptoQuant funding-rates API](https://docs.cryptoquant.com/api-reference/btc-market-data/funding-rates).

