# Nordic signals

A personal web app for Nordnet-tradable Norwegian and Swedish shares. It gathers insider trades, company announcements, short positions, prices and other public data. When you enter an account value, it suggests how to split the account between a long-term value sleeve and a short-term trading sleeve. It never places trades. Every input and recommendation is logged, so the formula can be scored against outcomes and improved over time.

The app speaks Norwegian (bokmål), with Norwegian number and date formats. The code, logs and this README are in English.

## Status

| Part | State |
|---|---|
| Research | Done: [`reports/Nordic stock signal data sources.md`](reports/Nordic%20stock%20signal%20data%20sources.md) covers sources, evidence per sleeve, allocation rules and the logging design. The per-topic notes are in `research_notes/` |
| Collectors | Done for the six core sources (see below), deployable on Railway with PostgreSQL |
| Features, scoring and allocation | Model v4 (`src/nordic_signals/advisor/`) |
| Prediction and outcome log | Done: every recommendation stores every stock's score and inputs; outcomes are added nightly |
| Web app | Done (`src/nordic_signals/web/`) |

## Setup

Python 3.11 or newer.

```sh
uv venv && uv pip install -e ".[dev]"
# or: python -m venv .venv && .venv/bin/pip install -e ".[dev]"
```

## The web app

```sh
nordic-signals web                     # http://127.0.0.1:8000, or --host/--port; uses $PORT when set
```

| Page | What it does |
|---|---|
| **Råd** (`/`) | Enter the account value and the split between the long-term sleeve and the short-term sleeve (90 / 10 by default), then press **Hent data og foreslå fordeling**. With **Oppdater data først** ticked it refreshes prices, announcements and insider trades first (about 30 seconds). The result lists whole-share positions, runners-up, short-term signals, an avoid list and the reasons behind each pick, and can be downloaded as CSV (semicolons and decimal commas, for Excel with Norwegian settings). |
| **Signaler** | Fresh events from the last four days: Swedish insider purchases, Norwegian insider notices, new buyback programmes and rising short interest. |
| **Resultater** | The track record: excess return, hit rate and rank IC per model version and horizon, and per short-term signal type. |
| **Lekepenger** | A play-money Nordnet account that trades on the advice by itself, with Nordnet's fees and the exchanges' opening hours: its value day by day, holdings, orders waiting for the opening, trades and each evening's decisions, with the whole log to download. See [Lekepenger](#lekepenger-a-play-money-account). |
| **Krypto** | A play-money crypto account on Firi: 50 % in Bitcoin and Ether, 30 % in XRP, Cardano and Solana, 20 % on pump.fun, held, beside the same coins on a trend rule. It has the pump.fun page's neon look and updates itself. See [Krypto](#krypto-a-play-money-crypto-account). |
| pump.fun (`/pumpfun`) | The pump-and-dump filter's measurement, and the fake accounts that trade it: the detail page of Krypto's pump.fun part, reached from there (it has no tab of its own). See [pump.fun measurement](#pumpfun-measurement). |
| **Data** | When each source last ran, row counts, and buttons for a manual refresh and the one-off history load (**Hent historikk**). A stale source is marked **⚠ Utdatert** with the reason (see [Scheduling](#scheduling)), and the pump.fun row shows when the newest launch it has found was created. |

Each stock links to a page with its score, themes, key figures, announcements, insider trades and open short positions.

How a recommendation is made (model v4, explained in the app under **Slik ble dette beregnet**): every stock gets a percentile rank within its own country on momentum, value, quality and low volatility; small capped adjustments are added for Norwegian insider notices, Swedish insider selling and short interest. Filters remove unprofitable, illiquid and very small companies, penny stocks and duplicate share classes, and the top-ranked stocks get equal weights in whole shares. Since v2 the filters also remove windfalls: a P/E below 4 (usually a one-off gain, changes in the value of holdings, or a short-lived peak) and a rise of more than 300 % in 12 months (an event, not momentum). Low volatility needs at least 41 daily closes from Yahoo in the last 100 days, and the theme counts in a country only when at least half its eligible stocks have them; a stock without one is scored on the other themes. The one-off history load (**Hent historikk**) gives a year, and the nightly prices fetch a year for any share whose history is still too short (see [Scheduling](#scheduling)). Every recommendation stores which themes counted in each country and how many eligible stocks had each (`summary.coverage`). Since v3 a buyback counts as new only when the notice announces a programme: most buyback notices are the weekly reports of programmes already running ("transactions in week 40", "status etter uke 40"), and v2 counted those as new too. v4 follows the published evidence and our own backtests (`research/RESULTS-2026-10.md`) where they exist. Only the score's price half, momentum and low volatility, has been backtested (B2), and it showed no edge after costs: +0.7 % ± 2.7 % a year against the indexes. Value, quality and the overlays are untested priors.
- **Value** is sales/price (two thirds) and book/price (one third). Earnings yield has earned little in Norwegian large caps since 2009 and dividend yield lost money in Norway in 2010–25; earnings now count once, in quality (return on equity, earnings over book), so a cyclical company at peak earnings no longer scores high on value and quality at once.
- **No bonus for buybacks or Swedish insider buying:** the event study found none after costs, at 5, 20 or 250 days.
- **At most 3 of the long-term positions from one sector**, Yahoo's sector for each stock (collected monthly, `yahoo-sektor`). A stock whose sector is not known yet is not capped; a lookup that finds no sector keeps the one already known. The cap is a risk preference, not a tested rule: B2's exploratory book with the cap did worse than the one without, 12.5 % a year against 14.3 % (about 2 points less), with a deeper worst fall (−23 % against −18 %).

The short-term sleeve follows new buyback programmes on paper by default: the event study found no gain after costs over 5 days, so they are followed, not funded. Several Swedish insiders buying at once was a signal until v4; it lost 0.84 % a trade after costs.

Set `APP_PASSWORD` to require a login, and `SECRET_KEY` so sessions survive restarts. On Railway the app refuses to serve pages until `APP_PASSWORD` is set.

Set `API_TOKEN` (a long random string, for example from `openssl rand -hex 32`) to let a program, such as Claude in a cloud session, read the app without the login: every GET request with the header `Authorization: Bearer <API_TOKEN>` is served, and anything else with that header is refused, so the token can read but never change anything. Without `API_TOKEN` a token opens nothing. `/api/status` lists the downloads (each Lekepenger account's, Krypto's, pump.fun's) and every data source's last run, with its errors and whether its data is stale (`stale`: the reason, or null; pump.fun also has `newest_launch`). `/api/coverage` shows, for the play-money account deciding tonight, each country's eligible stocks and the share of them with each theme as it would score them now, the stocks without a volatility and their price history, the same for its last rebalance, and the rebalance it would make if it decided now: its orders, notes and each holding's rank. It reads only and stores nothing, so it can be checked before a quarterly decision without adding a recommendation to the track record. To give a Claude session access, save the token as a network secret for the app's host when the session asks for it, never in the chat.

The same advice is available from the command line:

```sh
nordic-signals recommend --account-value 300000 [--long 90 --short 10] [--max-positions 12]
                         [--min-position 20000] [--ask] [--trade-short] [--refresh]
nordic-signals evaluate                        # score past recommendations against later closing prices
```

## Lekepenger: a play-money account

The **Lekepenger** page runs the advice the way a Nordnet customer in Norway would trade it, with 500,000 NOK of play money, so the mechanics (prices, fees, openings, data) are tested on realistic trades before any real money is involved. It cannot measure the model's edge: a 12-stock book strays about ±12 percentage points a year from the indexes (one standard deviation), so a few points of skill take decades to show. `lekepenger-2`'s lead over the indexes in its first two months (about 4.6 points by late December 2026) is well within that noise. The backtests have not answered the question either: only the score's price half (momentum and low volatility) has been backtested, and it showed no edge after costs (+0.7 % ± 2.7 % a year, B2 in `research/b2_prices/`). Value, quality and the overlays are untested priors, and no bar for real money has been set for the stock model. The page shows the usual stray for the days so far beside the difference. Nothing is traded. Code: `src/nordic_signals/advisor/paper.py`.

The rules come in versions (`VERSIONS`), each a fresh account of 500,000 NOK from its first evening. The one before stops deciding then: its last evening orders nothing, since those orders would fill after the switch, and it ends at the close of its last trading day, holdings and all. The page shows its result then, against the indexes, and links to its own page (`/lekepenger?konto=lekepenger-1`) and logs.

| Version | From | Rules |
|---|---|---|
| `lekepenger-1` | 5 October 2026 | 90 % long-term and 10 % in the short-term signals, model v2 to v4 |
| `lekepenger-2` | 2 November 2026 | all of it long-term, model v4, only shares an ASK can hold, on a regulated market (in a company resident in the EEA by its ISIN; no depository receipts). From income year 2027 an ASK may also hold shares on multilateral trading facilities such as Euronext Growth and First North (LOV-2026-12-21-95); the account keeps the narrower rule, so its rules stay as they started. Rebalanced quarterly (January, April, July, October; B4 in `research/b4_turnover/`); the short-term signals followed on paper only |

What it follows: at most 12 positions of at least 20,000 NOK, no cash part.
- **Long-term part.** Rebalanced on the first trading evening of the month, every month in `lekepenger-1` and in January, April, July and October in `lekepenger-2`, from that evening's recommendation, which is logged like any other so the track record measures it too:
  - Holdings the advisor still ranks among the best 24 eligible stocks stay.
  - The rest are sold.
  - The best-ranked stocks it doesn't hold are bought until it holds 12.

  This is the research report's buy/hold spread: stricter to enter than to stay, which keeps turnover and courtage down.
  - At most 3 from one sector (an untested risk preference, see above).
  - The evening's notes say which themes counted in each country, how many eligible stocks had a volatility, and what changed since the account's last rebalance: a theme switched on or off in a country, or its coverage moved by 10 points or more. A stock without a theme is scored on the others, so such a change moves the ranking for a data reason, not because the stocks changed. `lekepenger-2`'s first book (2 November 2026) was chosen mostly without low volatility: an interrupted one-year history load had left 8 of its 12 stocks without enough closes. The nightly prices have added about two months of closes since, so part of the January 2027 rebalance will likely come from the theme arriving; that evening's notes will say if it does. A note that fails is left out; it never stops the orders.
- **Short-term part** (`lekepenger-1` only). Every evening it bought the advisor's event signals:
  - at most 2 new ones an evening
  - as many at once as its 50,000 NOK allowed (two slots of 25,000)
  - each sold after 5 trading days, the signals' horizon
- **Signals on paper.** Every evening's short-term signals from 9 October 2026 are logged (`paper_signals`), bought or not, and followed on paper (`advisor/paper_signals.py`): bought at the opening of the stock's next trading day and sold at the close of its market's 5th trading day, with any dividend in between (Swedish after withholding tax), after Nordnet's costs for 25,000 NOK, against the market's index over the same days. Only days whose close is in count, so an event finishes after 18:00 on its last day, once the index has that close too. The same stock and signal within 7 days of its first evening is one event, ordered if the account ordered it on any of those evenings. The page shows each and the average; the export has them all. A new buyback programme is read from NewsWeb's own-shares category, as in B1, and from MFN releases tagged as repurchases, which B1 did not test. MFN covers only companies that publish through it: about half the Swedish names, and few of the largest, which mostly publish through Cision. A programme announced only in another category is missed. From 29 October 2026, a NewsWeb notice whose first 700 characters refer, in one sentence, to an earlier announcement of the buyback itself, and announce nothing new, is not a new start: it commences, ends or changes a programme announced before (Entra's "Commencement" on 27 October). The rule takes 8 of B1's 261 start notices: 7 such continuations, and XXL's 2017 programme for employees' share units, the kind the title rule already leaves out. A reference to an announcement about something else (Europris's acquisition in 2018, Nordic Semiconductor's in 2025) does not count. MFN releases are judged on their titles only.

How it trades:
- **Timing.** Orders are decided in the evening, after both markets have closed and the nightly data is in (from 21:00 UTC, after MFN's Swedish releases, so about 21:15). The decision waits until that evening's Nordnet prices show trades from today in each open market and cover at least 90 % of the stocks the market's previous evening did; a Nordnet list cut short fails, so the nightly set is collected again first. An account's short-term trades stop when fewer than 6 trading days remain before the next version takes over, since a trade needs 5 days and an evening to sell; its signals are then followed on paper only. They fill at the opening price of the stock's next trading day, in the opening auction, where every order gets the same price, so no spread is paid.
  - Oslo's notices are read from NewsWeb every 15 minutes until 18:59 UTC and once more by the nightly set from 20:30, so a notice published after that run and before the decision is seen the next evening. B1 assumed every notice up to its 20:45 decision was seen; few fall in between.
  - The evening's decision waits until Nordnet's evening snapshot has that day's closing prices from both Oslo and Stockholm. A decision retried after midnight, behind the nightly price job, still belongs to that evening.
  - An order waits while its stock doesn't trade, and lapses after 5 of its market's trading days.
  - Oslo Børs trades 09:00–16:25 and Nasdaq Stockholm 09:00–17:30, Norwegian time.
  - Holidays and half days come from Euronext's and Nasdaq's calendars (2026–2027; add each new year's dates to `MARKETS`, and a test fails from 1 October until next year's are in). A half day closes at 13:10 in Oslo and 13:00 in Stockholm.
- **Fees.** Nordnet's Norwegian price list, class Mini, checked 4 October 2026: 0.15 % of each trade in Nordic shares, at least 29 NOK. Swedish shares bought from a NOK account also pay 0.25 % on each automatic currency exchange. A buy is cut to the cash there is at the opening, and sales come before the day's buys, so their money can pay for them. Short-term buys come before long-term ones: a long-term position is about twice the size, so if higher opening prices leave too little for all, a long-term buy takes the cut and stays above the smallest position.
  - The evening orders no buy smaller than the smallest position (20,000 NOK) for want of cash.
  - A buy cut to the cash at the opening shows as `delvis utført` in the log. If the cut leaves less than 90 % of its shares and less than the smallest position, the buy lapses instead; a smaller cut, from a higher opening price, is kept.
- **Dividends** are credited on the ex-date, from Yahoo's dividend events. Stockholm-listed shares' dividends are paid after 15 % Swedish withholding tax; other countries' withholding tax is not modelled (Belgium's 30 % on the dividend part of CMB.TECH's October distribution, about 116 NOK, is missing). As on an ASK, there is no Norwegian tax. Yahoo converts a dividend declared in another currency at the rate when it is fetched, so its amount is kept as stored two weeks after the ex-date; a dividend Yahoo moves to another date counts once.
- **Exchange rate.** Each evening's decision stores the SEK/NOK rate it saw, and the replay values that day (and that day's fills) at it; during the day, the latest rate. Before 29 October 2026 it is Yahoo's daily bar stamped last that day: an evening quote (about 20:30 UTC) for 6–26 October, when Yahoo stamped its live quote apart in summer time, and Yahoo's finished close, about the day's start, for 27–28 October.
- **Value.** The account is valued at each day's closing price, as Nordnet shows an account; the cost of selling is paid when a position is sold.
- **Yardstick.** The same money in Oslo Børs Benchmark Index and OMX Stockholm Benchmark, both with dividends reinvested (Yahoo's `OSEBX.OL` and `^OMXSBGI`, collected with SEK/NOK), split between Oslo and Stockholm as the account is and at the same times: what it held at a close follows its market's index from that close, what it bought at an opening from that opening, and what it sold at an opening the index's move up to it. A trading day with one market's index missing is left out, and the next day measures both markets from the last valued close (before the first, the evening of the account's first decision), so neither market's move is lost. No fees or fund costs, so the difference is what the stock picking and the costs gave, plus a lot of chance. The page shows it as a grey line and a tile, in percentage points.
- **During the day.** While Oslo or Stockholm is open, and for an hour after, the stocks the account holds or has orders for, SEK/NOK and the yardstick's two indexes are fetched from Yahoo every 30 minutes. The morning's orders then show as filled at the opening price soon after 09:00, and the account is valued at the latest prices, then at the closing auction's, until Nordnet's evening snapshot replaces them. Swedish trades use that day's evening SEK/NOK rate, not the rate at the opening (about 0.1 % apart on the first day).
- **Orders still waiting** for their opening, after a holiday on one exchange or a day the stock did not trade, are counted as done the next evening: a sale is not ordered again, their money is spoken for, and a buy takes its place among the 12 long-term or the short-term slots.
- **Splits** are applied from the ex-date, from Yahoo's split events (the `splits` table, `advisor/splits.py`). A holding gets numerator/denominator shares for each old one, at the same cost, as Nordnet's price falls by that ratio, so a split books no gain or loss. Nordnet holds whole shares: a fraction left over (a reverse split, or 3:2) is paid out in cash at the ex-date's closing price, without fees. An order decided before an ex-date and filled on or after it is converted the same way. Yahoo divides its earlier prices and dividends by the ratio once it knows of a split; the replay turns them back into prices as traded. When a Yahoo fetch meets a split not stored before, it fetches that share's year of daily bars again in the same run, so the bars the volatility reads are all on one basis. If that request fails, the run warns and goes on, and the share's next run fetches the year: any share with a split in the last 100 days and a bar before it not seen since the split was stored gets one (so do splits stored before December 2026). The signals on paper and the track record (`evaluate`) count splits the same way; an outcome stored before December 2026 keeps the value it was stored with. A split Yahoo does not report is not applied.
- **Not modelled:** a large order moving the price; the delay between seeing a signal and trading; and other corporate actions: Swedish redemption programmes (inlösen), spin-offs, rights issues and cash takeovers. In a takeover the stock stops trading, so its sale lapses after 5 trading days, the position stays at its last price and is ordered sold again at each rebalance, and the yardstick keeps counting the money as invested. None has hit the accounts yet. The orders are small next to the stocks' turnover, since the advisor only picks liquid stocks.

The account is a replay: only the orders are stored (`paper_orders`, and each evening's decision in `paper_days`). Fills, fees, dividends and the daily value are worked out from the prices every time, so late data corrects the history. A change to the rules is a new entry in `VERSIONS`, and a new account that starts from scratch.

The page has two downloads, for the account it shows (`?konto=` picks an earlier one; the file name says which):
- `/lekepenger/export.json`: everything, for analysis. It has each evening's decisions, the orders and what became of them, the trades, holdings, dividends and the daily value; and every account's signals on paper, and the finished accounts' results.
- `/lekepenger/export.csv`: the trades, for Excel with Norwegian settings.

## Krypto: a play-money crypto account

The **Krypto** page runs a crypto strategy with 100,000 NOK of play money on Firi, the Norwegian exchange that trades crypto against NOK, with Firi's fees and spreads. Nothing is traded. Code: `src/nordic_signals/crypto.py`, prices from `src/nordic_signals/collectors/crypto.py`.

The parts:
- **Big coins, 50 %:** Bitcoin and Ether, 25 % each.
- **Smaller coins, 30 %:** XRP, Cardano and Solana, 10 % each. Firi also trades Polkadot, Litecoin and BNB against NOK, but with wider spreads (Polkadot's was almost 5 %).
- **pump.fun, 20 %:** SOL in a wallet that follows the [pump.fun page's](#pumpfun-measurement) main fake account up and down, as a share of it would, and the price of SOL. SOL is bought on Firi and sent to the wallet for 0.05 SOL (Firi's fee from 1 December 2026; 0.045 before); sending it back is free. A new filter version or a new name for the main account (`pumpfun.MAIN_ACCOUNT`) carries on from the level where the last one ended, so a change is never booked as a gain or a loss; a last reading far from the old one's last hour is replaced by that hour's median. Renaming the account does not restart it: the replay always starts from the filter version's first token. On 5 November 2026 the replay was corrected (a token that left DexScreener had counted as a total loss, and tokens scored together were bought in no fixed order, so the account's value flipped between states) and the account renamed (`take_profit_100_b`, then `take_profit_100_c` once a sale after 24 hours was dated when its price was seen), so the pump.fun page's account chart starts that day. The main fake account had lost about 99 % in October under the old replay; it buys 0.1 SOL a token, so with little cash left one position can be most of it. With less than one stake (0.1 SOL) in cash and nothing open it can never buy again, since only a sale adds cash (`pumpfun.can_trade`), so the account can freeze for good. The main account `take_profit_100_c` did so on 1 December 2026, with about 0.057 SOL; since then the pump.fun part has been plain SOL. The page and the exports mark the part **står stille**, with the reasons, while the account cannot trade or while pump.fun discovery has found no new launch for 6 hours.

Two accounts make the same start:
- **The main account holds every coin all the time** (buy and hold), chosen by the backtest below.
- **Beside it, the same coins on a trend rule.** Every Monday at 00:00 UTC, on Sunday's close, a coin is held only while its price is above its average over the last 200 days. Below it, the coin is sold and its share waits in NOK until a later Monday finds it above again. A coin with less than 200 days of closes is held.

Both rebalance on the first of each month at 00:00 UTC: every coin the account holds, and the pump.fun part, go back to their share of the account, unless they are already within a fifth of it. When those trades need more money than is spare, the parts above their share pay for it; money left over goes to the coins below theirs, then to the pump.fun part, so none sits idle (but SOL is only sent to the wallet when the 0.05 SOL fee is at most 5 % of it). The kroner of the coins the trend rule has sold count as a part of their own, with those coins' share as its target, and pay their own selling costs. That night's check also applies the trend rule.

From the monthly rebalancing on 1 January 2027 (`crypto.PUMP_PAUSE_FROM`, decided at 00:00 UTC), a pump.fun part whose account cannot trade at the decision gets no top-up: the month buys nothing for it and sells nothing to pay for it, and the money stays where it is. In the buy-and-hold book the coins that would have paid are not sold; a coin's own band sale still happens, its money goes to the coins below their share, and what would have gone to pump.fun stays in NOK. In the trend book the money stays in its kroner or coins. Selling from the pump.fun part is unchanged, and the top-ups come back once the account can trade. Each skipped top-up the month would have bought (SOL is only sent for at least 1 SOL) is noted on its check (`note`, `pumpfun_held_back`, in the JSON export); the page shows the latest for each account under **Sjekkene**, and the trend rule's check table marks each one. Earlier months, the 1 November and 1 December 2026 top-ups included, replay as before.

How it trades:
- **Fees.** Firi's price list, checked 5 October 2026: 0.7 % of each trade.
- **Prices.** A trade is a market order at the first prices collected after the decision: it buys at the best ask and sells at the best bid of Firi's NOK order book, so the spread is paid too. In the first days it was about 0.3 % for Bitcoin, 0.6–1.2 % for Cardano, XRP and Solana and 1–2.3 % for Ether, each way, at any hour: Firi's market maker moves its quotes every few minutes, so a fill's spread is partly luck. 25,000 NOK filled at the best price in all five books. A purchase spends the money set for it, fees and spread included, so each part pays its own costs. Starting the account on 6 October cost 1.9 % (fee 0.7 %, spread 1.15 %, sending SOL 0.06 %).
- **XRP's book barely moves:** Firi showed the same best bid and ask for XRP for a whole day, so XRP is valued at a price that can lag the market.
- **Value.** Coins are valued at the middle of Firi's best bid and ask, and the pump.fun part at its SOL's value. The cost of selling is paid when something is sold.
- **Not modelled:** tax (22 % on gains), and a large order moving the price in Firi's thin order books.

Why buy and hold? A backtest written down before it ran (`research/PREREGISTRATION.md`) set the bar a trading rule had to clear: beat holding after Firi's fee, the account's spreads (Bitcoin 0.33 %, Ether 1.5 %, XRP 1 %, Cardano 0.7 %, Solana 1.1 % each way) and Norway's 22 % tax on realised gains, from July 2018, from November 2020, in the median 3-year window, and on Bitcoin alone in 2010–18. None of the eight rules did (`research/b3_crypto/results.md`). Net a year after costs and tax, on prices to 7 October 2026:

| Rule | From Jul 2018 | From Nov 2020 | Median 3 years | Worst fall, from 2018 |
|---|---|---|---|---|
| **Buy and hold** | 40.3 % | 51.7 % | 62.3 % | −81 % |
| 200-day average, weekly | 37.9 % | 44.6 % | 41.3 % | −58 % |
| 150-day average, weekly | 40.5 % | 42.1 % | 37.2 % | −55 % |
| 250-day average, weekly | 38.1 % | 47.2 % | 37.6 % | −64 % |

The average rules cut the worst fall, but cost 6.6–16.5 % of the account a year in fees and spreads against 1.6 % for holding, and pay tax every year where holding pays once. No difference reaches two standard errors, and the coins are today's survivors, which favours holding (a coin that died would have cost holding its whole share). The first two columns swing with the end date. On prices to 23 December 2026 (B5's re-run), holding made 32.3 % a year from July 2018, and the 50-, 150-, 200- and 250-day rules beat it (34.1–36.5 %); the 250-day rule beat it from November 2020 too (41.7 % against 39.6 %). The choice rests on the other two tests, which every rule still fails widely: the median 3-year window (holding 60.5 %, the average rules 16.5–33.9 %) and Bitcoin alone in 2010–18. So buy and hold is the main account, and the 200-day rule stays beside it to show what the insurance against big falls costs as it happens. An earlier, exploratory version of this test (not written down first) had chosen the 200-day rule. A second pre-registered test, B5 ([`research/b5_shorts/results.md`](research/b5_shorts/results.md)), asked whether the trend rules would earn more by going short below their average, through 1x perpetual futures on Kraken, instead of waiting in cash: none of the six cleared its bar (from July 2018 each trailed its cash twin by 10–23 points a year after costs, funding and tax), so the trend book stays long/cash.

The account is a replay: only the prices are stored. Firi's best bid and ask are kept every 15 minutes (`crypto_quotes`, thinned to the first complete run of each hour after a week), and the coins' daily closes are in `price_bars`. Trades, fees and value are worked out from them every time, so late prices correct the history. Change `ACCOUNT` and `STARTED_AT` when the rules change, and the account starts again. It starts on 6 October 2026 at 00:00 UTC.

The page has the pump.fun page's look: the hero, a ticker tape with each coin's move over the last 24 hours, and a card per coin with its result after costs, its value, a chart of its price since the account started, its share of the account against the target and its distance to the 200-day average. The pump.fun part's card and the comparison link to the pump.fun page, which no longer has a tab of its own. Like that page, it updates itself while open: it checks `/krypto/version` every 15 seconds and swaps in the parts that changed, so new prices from Firi (every 15 minutes) and the pump.fun account's value (every 5 minutes) show up without a reload.

The page has two downloads:
- `/krypto/export.json`: everything, for analysis. It has both accounts' trades, every check with the trend rule's view of each coin, the holdings, and the value at every price collection. A pump.fun trade says whether the part stood still at its decision (`pumpfun_stale`), a check whose top-up was skipped has `note` and `pumpfun_held_back`, and `summary.pumpfun` has `stale`, `stale_reasons`, `can_trade` and `newest_launch`.
- `/krypto/export.csv`: both accounts' trades, for Excel with Norwegian settings. Its last column, `pump.fun-delen sto stille`, is `ja` or `nei` on pump.fun trades. Like `pumpfun_stale`, it reads the followed account and discovery as they were at the decision, so before 5 November 2026 it comes from the old replay, which could flip between states: the 1 November top-up says `ja`. The 1 December top-up says `nei`: at 00:00 the account still had one near-worthless position open, and it froze at 07:11 that day.

## pump.fun measurement

An experiment on the **pump.fun** page (`/pumpfun`, reached from Krypto, whose pump.fun part follows its main account): can a filter tell pump.fun's pump-and-dump launches apart from the rest, well enough that the tokens it lets through mostly don't collapse? Nothing is traded. It only measures, so the answer exists before any money is involved.

Every 5 minutes the web service's schedule (see [Scheduling](#scheduling)):

1. **Discovers launches:** it reads GeckoTerminal's list of the newest Solana pools (`api.geckoterminal.com/api/v2/networks/solana/new_pools`, pages 1 and 2, 15 seconds apart, no key needed). About three in four new pools are pump.fun launches. The ones on pump.fun's bonding curve (`pump-fun`) quoted in SOL are taken, by token address only, and each one not seen before is looked up on pump.fun (`frontend-api-v3.pump.fun/coins-v3/{mint}`, half a second apart) for its creator, launch time, market values, links and whether it is a Mayhem launch; page 1's launches are looked up before page 2 is read. Every launch whose lookup answered is stored, so creators who launch token after token can be recognised, and every new one is scored (`collect pumpfun --sample N` limits that to a random sample).
   - **Fewer launches than before.** Two pages hold about 27 new launches a run (14–31 in a test of 12 runs), out of some 125–150 launched in 5 minutes. pump.fun's own list gave up to 50, about 36 a run on average. So a creator's other tokens are seen less often than before, and the "serial" warning sign fires less often. GeckoTerminal lists a launch about 1–2 minutes after it was created, later than the old list did (within about 1.5 minutes), and it misses a few percent of launches, apparently at random, because it adds some pools to its list late.
   - **Compare figures from before and after the switch with care.** Besides the coverage:
     - A launch is scored at its age when found plus 10 minutes, so at about 11.5–13 minutes instead of a median of 10.9 (`features.age_min`, or `discovered_at` − `created_at`). `peak_before`, pump.fun's all-time high when the launch is found, covers a longer start too, which makes "dumped" likelier.
     - Only pools on pump.fun's bonding curve quoted in SOL are taken. That is a new rule: the old list had no such filter, and the launches it carried that were quoted in another token (about one pump.fun pool in ten now) were stored but never priced, so they ended as "Mangler kursdata" (`missing`). The missing share is therefore not comparable across the switch. Old rows keep pump.fun's `launch.program`, to check whether the old list also carried other launchpads' coins.
     - A launch is stored only if pump.fun's lookup of it answered, a step the old list didn't have. Each run's counts (launches listed, new, found, failed lookups by reason, skipped) are in `runs.summary.discovery`, which `/api/status` shows for the latest run, and failed lookups give a warning on the Data page.
     - At least a fifth of the launches GeckoTerminal lists are pump.fun's Mayhem launches. They start at the standard launch value, but their price can then fall far below it, which a standard bonding curve's cannot, so the launch-price floor that version 3's rules lean on doesn't hold for them. From the switch on, their mode is stored (`launch.mayhem`, and `mayhem` in the analysis export). Their share in the old data is unknown, because it was never recorded.
     - For tokens created within 24 hours after a gap in discovery (the switch itself, or a stretch of failed runs), "serial" undercounts, because the creator's launches in the gap were never seen. Gaps show in `created_at`; flag or leave out those tokens.
     - The analysis export's funnel splits by `discovery`: `old_list` for launches created before 3 December 2026, `new_pools` after. The page's version-3 results pool both.
   - **The switch.** pump.fun's list answered HTTP 404 from 2 December 2026, when pump.fun removed it, so no launch was found until GeckoTerminal's list found one. Until 30 December 2026 the runs were logged as successes with a warning, which is how the outage went unnoticed; since then a failed discovery fails the run. Launches found since have `discovered_via` (`"geckoterminal"`, or `"coingecko"` with a key) and `discovery_pages` (the pages read that run) among their launch fields in the full JSON export, and `discovered_via` in the analysis export. The earliest of them marks the end of the gap, which lasts as long as pump.fun's lookup refuses Railway (see below).
   - **A CoinGecko key (optional).** GeckoTerminal's keyless limit is about 5 calls a minute, shared by everyone on the same IP address, Railway's included, and CoinGecko says keyless use is not meant for scheduled polling. With a free CoinGecko Demo key in the Railway variable `COINGECKO_API_KEY`, the same list comes from CoinGecko's API (`api.coingecko.com/api/v3/onchain/networks/solana/new_pools`, key in the `x-cg-demo-api-key` header), one page a run: 12 runs an hour is 8,928 calls in a 31-day month, within the Demo plan's 10,000. That gives about 14 launches a run, half as many as without a key, so "serial" fires less often still; whether to set it while version 3 is being measured is the owner's call. Put the key only in the Railway variable, never in the chat or the code; it is never written to a message, a log or the database. A key that isn't plain letters, digits, `-` and `_` (a stray line break from pasting, say) is not sent, and a refused key (HTTP 401 or 403) fails discovery, naming the variable; the keyless list is never used in its place.
   - **If discovery fails,** the run still follows the open positions, records exits and takes the accounts' snapshot, and is then logged as failed with the reason, for example `DiscoveryFailed: no new launches: GET https://api.geckoterminal.com/api/v2/networks/solana/new_pools?page=1 -> HTTP 404`. It fails when:
     - page 1 gives an HTTP error, no answer, or an answer that is not JSON or holds no list of pools;
     - page 1 holds no pump.fun launch quoted in SOL, which means the API or its format has changed, because pump.fun launches a token every few seconds;
     - the CoinGecko key is refused or not sent;
     - pump.fun's lookup fails for the first 3 new launches in a row, which means pump.fun has locked it. The rest are not tried, and the reason names pump.fun's answer, such as `HTTP 403`. If all 3 were refused (HTTP 401 or 403), pump.fun has turned this client away, and a client turned away should not knock every 5 minutes: discovery asks again only an hour after the last try (`LOCK_PAUSE`), and the runs in between fail with "discovery is paused until …", making no request. The run's summary keeps the record (`discovery.locked`: since when, the last try, and its answers) until a lookup is answered again. Other failures (timeouts, 5xx: pump.fun may be down) are tried again at the next run; or
     - anything else goes wrong in discovery, such as an answer of a shape nobody foresaw.
   - **Rate limits are skipped runs, not failures.** An HTTP 429 from GeckoTerminal on page 1 skips that run's discovery with a warning on the Data page, because the shared limit says nothing about whether the source works. Page 2 failing, a 429 from pump.fun, and, once one lookup was answered, 3 lookups failing in a row or 3 unanswered in all (each of these stops the lookups and the paging for that run), and lookups failing for only some launches (which are skipped) also give a warning. Nothing in discovery is retried or redirected within a run, and each request has a short timeout (20 seconds for a page, 10 for a lookup), so a slow source holds up the jobs that share its lane for well under a minute; the next try is the next 5-minute slot (after pump.fun has refused the lookup, an hour later; see above). A run takes about half a minute longer than with the old list: page 2 comes 15 seconds after page 1, and each lookup half a second after the last.
   - pump.fun counts as stale when the newest launch it has found was created more than 6 hours ago (`pumpfun.STALE_AFTER`): its runs can succeed with nothing new, and rate limits that last show up this way. The page then says that discovery has stopped, and it says when the main account can no longer buy.
   - **pump.fun's lookup may be refused.** It is unofficial and undocumented. On 30 December 2026 it answered 20 of 20 lookups at about 01:25 UTC; from 04:27 UTC it answered every lookup with HTTP 403, "Client not allowed", most of them served from Cloudflare's cache (refusals made for earlier requests to the same address, by whichever client). Whether it refuses Railway too is not known: after a deploy, check the first runs on the Data page, where `HTTP 403` in the reason means it does. Until pump.fun lets it through, every run fails, and pump.fun and GeckoTerminal are asked once an hour; without pump.fun's record there is no creator, so no launch could be scored as fully checked. Nothing is done to get around the refusal.
2. **Scores each token** about 10 minutes after launch, on warning signs from rug-pull research:
   - the creator has launched other tokens in the last day
   - the creator's wallet is less than a day old, or behaves like a bot
   - the ten largest holders own more than 30 % (needs `SOLANA_RPC_URL`; production has not had it, so this sign has never been counted there, and the page says so)
   - the price has already fallen below half its peak
   - the whole bonding curve was bought within minutes

   One more sign comes from this measurement itself (from `pf3`, see below):
   - the price has already doubled since launch, which takes about 12 SOL of net buying

   Only tokens with real money in them are measured:
   - they traded in the 5 minutes before scoring, and
   - their market value is at least 10 % above pump.fun's launch value of about 27.96 SOL, which takes roughly 1.5 SOL of net buying.

   On the bonding curve the price only rises as SOL is paid in. A token still at its launch price has had no net buying, its few trades are usually bots buying and selling back, and its price can't fall. It would neither collapse nor earn anything, so counting it would make the filter look better than it is.

   A measured token with no warning signs passes.
3. **Follows the price of each measured token on DexScreener for 24 hours:** every 5 minutes for the first 6 hours, then every 30 minutes. Other scored tokens are not followed.

A token counts as *collapsed* at 1, 6 or 24 hours after scoring if its price then is at most 10 % of its peak since scoring. It counts as *quiet* if nobody traded it since scoring. For each horizon the page shows:
- how often measured launches collapse, and how many went quiet
- the share of collapses the filter caught, and the share of survivors it let through
- how many of the tokens that passed still collapsed
- the returns after pump.fun's 1.25 % fee on each trade
- how well each warning sign separates collapses from survivors

The 1-hour figures come about an hour after collection starts. The decision on real money uses the 24-hour figures.

The page also runs the filter with fake money, in three accounts that buy by the same rule:
- Each starts with 10 SOL. Every token that passes is bought for 0.1 SOL at its price when scored, while the cash lasts.
- Fees are charged on both trades, and a token that disappears from DexScreener (12 checks in a row without a price) is sold at the last price seen: on the bonding curve it can always be sold, and never below the launch price. Until 5 November 2026 it counted as a total loss, and the misses were counted over a token's life rather than in a row. Cash from sales goes into new buys, tokens scored in the same run in the order of their addresses.
- **The main account** sells a position as soon as it is worth twice its cost after fees (+100 %), and otherwise after 24 hours.
  - The sale is credited at exactly +100 %, even when the price jumped past the line between two looks, so the account never gets a lucky price.
  - It has run since 4 October 2026. In `pf2`'s day, 20 of the 149 tokens that passed reached +100 % within 24 hours, and held instead they ended at a median of −2 %. On the full log's minute-by-minute prices, this rule would have left that account at 8.25 SOL instead of 7.03.
- **The 24-hour account** holds every position for exactly 24 hours. It's the yardstick the other two are compared with.
- **The trailing account** also waits until a position is worth twice its cost after fees, but then lets it run. It sells once the price has fallen 25 % below its highest since buying, at the price seen, and otherwise after 24 hours.
  - It tests whether letting winners run beats taking +100 %. In `pf3`'s first day, 9 of the 10 positions sold at +100 % were below that line again the next afternoon, but one went on to 65 times its buy price.
  - Prices are seen a minute or more apart, so a token that falls straight through the line is sold lower, as it would be in real trading.
  - It has run since 4 October 2026, and replaced the stup account, which sold at half the buy price. On pump.fun's bonding curve a token's price can't fall below its launch price, so since `pf3` buys only below twice the launch price, nothing it buys should halve before it graduates. In its first 18 hours none of 84 did, against 198 of the 473 tokens it measured but stopped. Over the longer log it does happen: by 29 December 2026, 37 of the 2,178 tokens that passed had fallen to half their buy price within 24 hours, 31 of them not marked as graduated, so DexScreener's price or the graduated flag is wrong for some tokens. The halving is still recorded per token, for the log.
- The main account's value is recorded every 5 minutes for the chart. Between collector runs the open positions' prices are fetched every minute, so the accounts and the positions move while the page is open.
- The page shows the three accounts side by side, and marks the main account's sales at +100 %.

Slippage is not included, so real results would be worse.

The page is live: it checks for new data every 15 seconds and updates itself, with no reload. New positions slide in, changed numbers flash, and a ticker tape runs along the top. Each open position has its own card with a chart of its result since it was bought, and each sale has a small chart from purchase to sale.

To look for patterns as the data grows:
- **Mønstre i galskapen** splits the measured tokens into quarters by each feature seen at scoring (market value, trades, buy share, the creator wallet's age and activity, holder concentration). For each quarter it shows how often the tokens collapsed and their median return. The features whose quarters differ most come first, which is where the filter's next rule may be. It covers all tokens with trades and, separately, only those that passed.

  A hype table compares groups by:
  - the social links the creator added at launch (X, Telegram, a website)
  - whether the token had a paid DexScreener profile or boosts when scored

  X and Telegram can't be read without paid access or breaking their terms, and pump.fun no longer serves its comment threads.
- **Last ned loggen** downloads everything measured:
  - `/pumpfun/export-analyse.json`, the small one, made to send on, about 1 MB a day. It has every measured token without pump.fun's launch fields, the counts of all the other tokens, the three fake accounts' trades and the main account's value.
    - It also has the price paths of the current version's tokens that passed, as seconds after scoring and price, for the last 7 days. While a fake account holds a token, its price is fetched every minute and stored when it changed. That's enough to try other exit rules on, for a few hundred kB a day.
  - `/pumpfun/export.csv`: one row per token, for Excel with Norwegian settings.
  - `/pumpfun/export.json`: the same, plus every fake trade, the account value over time and the price paths. About 15 MB a day, because it lists every launch, including the ones never followed.

  Price paths are kept for 7 days (`pf_prices`). The 1-, 6- and 24-hour prices in `pf_tokens` are kept for good. With about 98 % of launches ending as pump-and-dumps, the filter has to catch well over 99 % of them before what passes is mostly honest.

Sources:
- GeckoTerminal's documented API (`api.geckoterminal.com`, or CoinGecko's `api.coingecko.com` with a key), for the newest launches. The page credits it beside the launch figures, as its terms require: "Nye lanseringer finnes via GeckoTerminal. Powered by Coingecko API.", with links. Only each launch's token address is taken from it.
- pump.fun's unofficial API (`frontend-api-v3.pump.fun/coins-v3/{mint}`), for each new launch's record: creator, launch time, market values, social links
- DexScreener's documented token API, for prices and trades
- Solana JSON-RPC, for the creator wallet's history and the largest holders. The public node refuses the holders call, so set `SOLANA_RPC_URL` to a private node (for example a free Helius key) to measure concentration.

**Reading the log from GitHub.** The web service can push the small log to a branch every hour, so it can be read straight from the repository:
1. On GitHub, create a fine-grained personal access token (Settings → Developer settings → Fine-grained tokens):
   - Repository access: only this repository.
   - Repository permissions: Contents, Read and write.
2. On the Railway web service, set these variables:
   - `GITHUB_TOKEN` to the token
   - `LOG_REPO` to `andreovstedal/Trading`
   - optionally `LOG_BRANCH` (default `pumpfun-logg`)
3. Within the hour, the branch `pumpfun-logg` appears, holding `pumpfun-analyse.json.gz`. Read it with:

   ```sh
   git fetch origin pumpfun-logg
   git show origin/pumpfun-logg:pumpfun-analyse.json.gz | gunzip > pumpfun-analyse.json
   ```

The branch is replaced each time, so it only holds the latest copy and the repository doesn't grow. Railway deploys the code branch, not this one, so the pushes don't trigger a deploy.

The screen is versioned, and only the current version's results and fake portfolio are shown.
- `pf1` (from 2 October 2026) counted any token with a trade as active. Its first export showed that most tokens it passed were still at their launch price.
- `pf2` added the real-money rule and scores every new launch.
- `pf3` (from late on 3 October 2026) also stops tokens whose price has already doubled since launch. In `pf2`'s first day, 528 measured tokens had reached 6 hours:
  - Tokens at twice the launch price or more had a median of −68 % after 6 hours in the first half of the day and −74 % in the second, with about a third collapsed.
  - The rest had −15 % and −16 %, with 1 % collapsed.
  - The rest still lost money, so only `pf3`'s own results, on tokens it hasn't seen, show whether the rule is worth anything.

Scoring every launch stores about 8,000 tokens a day without a CoinGecko key and about 4,000 with one, roughly 10 MB and 5 MB (pump.fun's old list gave up to 14,000 a day, roughly 20 MB). Code: `src/nordic_signals/pumpfun.py` (screen and results) and `src/nordic_signals/collectors/pumpfun.py` (collection).

## Collecting data

```sh
nordic-signals collect nordnet                 # tradable universe, Nordnet owner counts, key ratios (NO + SE)
nordic-signals collect newsweb --days 2        # Oslo Børs announcements, full text for key categories
nordic-signals collect fi-insider --days 3     # Swedish insider trades
nordic-signals collect fi-short                # Swedish short positions (named + aggregate)
nordic-signals collect no-short                # Norwegian short positions
nordic-signals collect mfn --slug nibe-industrier --days 30
nordic-signals collect yahoo --symbol EQNR.OL --symbol VOLV-B.ST --range 1y
nordic-signals collect yahoo-sektor --universe NO --universe SE [--limit 200]   # each share's sector, monthly
nordic-signals collect intraday                # today's NewsWeb announcements and FI insider trades
nordic-signals collect daily                   # nordnet, newsweb, fi-insider, fi-short, no-short, SEK/NOK rate, OSEBX and OMX Stockholm Benchmark
nordic-signals collect backfill                # one-off history load for a new database (1-2 hours)
nordic-signals collect pumpfun                 # pump.fun launches for the pump-and-dump measurement
nordic-signals collect krypto                  # Firi order books and daily closes for the play-money crypto account
nordic-signals nightly                         # the daily set, then evaluate past recommendations
nordic-signals status                          # row counts and the latest run per source
```

The database is `--db` if given, else the `DATABASE_URL` environment variable (PostgreSQL, as on Railway), else a local SQLite file at `data/signals.sqlite` (git-ignored). Use `--start`/`--end` for backfills, for example `collect fi-insider --start 2016-07-01`. MFN and Yahoo need a watchlist: pass `--slug`/`--symbol`, or `--universe SE` to derive one from the stored Nordnet universe. Universe-wide Yahoo runs are slow by design, at about 4 s per symbol.

| Source | Collector | Endpoint | Tables |
|---|---|---|---|
| Euronext Oslo Børs NewsWeb | `newsweb` | `api3.oslo.oslobors.no/v1/newsreader` (the API behind newsweb.oslobors.no) | `newsweb_messages`, `newsweb_bodies`, `newsweb_attachments`, `newsweb_categories` |
| Finansinspektionen insider register | `fi-insider` | `marknadssok.fi.se` CSV export | `se_insider_trades` |
| Finansinspektionen short register | `fi-short` | `www.fi.se/BlankningsRegister/*` (.ods) | `se_short_positions`, `se_short_aggregate` |
| Finanstilsynet short-sale register | `no-short` | `ssr.finanstilsynet.no/api/v2/instruments` | `no_short_totals`, `no_short_positions` |
| MFN press releases | `mfn` | `feed.mfn.se/v1/feed/{entity}` (entity IDs read from `mfn.se/all/a/{slug}`) | `mfn_items`, `mfn_entities` |
| Yahoo Finance | `yahoo` | `query1.finance.yahoo.com/v8/finance/chart/{symbol}` | `price_bars`, `dividends`, `splits` |
| Yahoo Finance search | `yahoo-sektor` | `query2.finance.yahoo.com/v1/finance/search?q={symbol}` | `sectors` |
| Nordnet stock list | `nordnet` | `www.nordnet.no/api/2/instrument_search/query/stocklist` | `instruments`, `nordnet_observations` |
| Firi order books, and Yahoo daily closes for the coins | `krypto` | `api.firi.com/v2/markets/{market}/depth`, Yahoo's chart API | `crypto_quotes`, `price_bars` |

All endpoints were checked against the live sites on 2026-10-02; each collector's module docstring records the details.

### Scheduling

The web service runs the collection itself, in two background threads (`src/nordic_signals/scheduler.py`), so no cron services are needed. Some registers keep no history: Norway's short register keeps two years, FI's aggregate short file keeps only the latest value, and Nordnet owner counts are a daily snapshot. Collection should therefore run every weekday from the start.

| Job | Equivalent command | When (UTC) |
|---|---|---|
| pump.fun | `nordic-signals collect pumpfun` | every 5 minutes, around the clock. A run whose discovery failed is logged as failed and tried again at the next slot, except after pump.fun has refused its lookup: then it is asked again only an hour later, and the runs in between fail without asking (see [pump.fun measurement](#pumpfun-measurement)). The pump.fun quotes and krypto jobs still run. |
| pump.fun quotes | none; `PumpFunCollector.quote` | every minute, around the clock: the open fake-money positions' prices, for the live page. Not logged in `runs`. |
| pump.fun log | none; `logpush.push` | every hour, once `GITHUB_TOKEN` and `LOG_REPO` are set: the small log to the `pumpfun-logg` branch |
| krypto | `nordic-signals collect krypto` | every 15 minutes, around the clock: Firi's order books, and each coin's daily close once the day is over (midnight UTC) |
| intraday | `nordic-signals collect intraday` | every 15 minutes, 05:00–18:59 on weekdays (07:00–20:59 Oslo summer time) |
| nightly | `nordic-signals nightly` | from 20:30 on weekdays: after both closes and the evening owner-count update; then scores past recommendations |
| MFN | `nordic-signals collect mfn --universe SE --days 3 --max-pages 1` | from 21:00 on weekdays |
| lekepenger | none; `advisor.paper.decide` | from 21:00 on weekdays, after the nightly set and MFN, so a Swedish buyback start published that day is seen that evening: the play-money account's orders for the next opening. If that evening's closing prices are not all in, tried again an hour later, which in the one lane means after prices and sektorer, about 23:15. |
| lekepenger prices | `nordic-signals collect yahoo --symbol ...` for `advisor.paper.watched_symbols` | every 30 minutes, 07:00–17:59 on weekdays, while Oslo or Stockholm is open and for an hour after: the account's stocks, SEK/NOK and the two indexes, so its orders fill at the opening price during the day. Logged as `lekepenger-kurser`. |
| prices | `nordic-signals collect yahoo --universe NO --universe SE --range 5d` | from 21:30 on weekdays: about 90 minutes at 4 s per symbol. A share whose stored history is too short for the volatility (fewer than 41 closes in the last 100 days, and nothing older) gets a year instead of 5 days, still one request, so a gap left by an interrupted history load, or a share new to the universe, closes in one night instead of about eight weeks (only the schedule does this; the command fetches 5 days for every share). Shares a play-money account has ordered or logged a signal for keep the 5 days, so their past bars and dividends, which the replays read, are not rewritten. |
| sektorer | `nordic-signals collect yahoo-sektor --universe NO --universe SE --limit 200` | right after the prices, on weekdays: each share's sector and industry, up to 200 a night not looked up in the last 30 days (about 13 minutes; the first fill takes 7 weeknights) |

How it behaves:
- **Nothing runs twice.** A job is due when the `runs` log shows it hasn't run recently. Whatever already ran, from the schedule, a button on the Data page or a separate cron service, is not repeated.
- **Missed jobs catch up.** A job missed while the service was down runs once it is back, the same evening for the daily jobs.
- **Failures retry.** A daily job that failed is retried after an hour.
- **Stale sources are flagged.** A core source (nordnet, newsweb, fi-insider, fi-short, no-short) is stale after 4 days without a successful run. pump.fun is stale when the newest launch it has found was created more than 6 hours ago, because its runs can succeed with nothing new. The Data page marks them **⚠ Utdatert** with the reason, `/api/status` gives it as `stale`, and the Råd page lists them in a warning.
- **Web-page jobs come first.** The Nordic jobs wait while a job started from the web page runs. The crypto jobs (pump.fun and krypto) don't wait.
- **Restarts are cleaned up.** Runs cut off by a restart are marked as interrupted.

The scheduler is on by default on Railway and off elsewhere. Set `SCHEDULER=off` or `SCHEDULER=on` to override. The commands still work on their own, for example as Railway cron services; the schedule skips what they have already done. The times are in UTC and hold in both summer (UTC+2) and winter (UTC+1) Nordic time.

## Deploying on Railway

The project needs two things: PostgreSQL and the web service, which also runs the data collection (see [Scheduling](#scheduling)). Railway builds the web service from the `Dockerfile` automatically. The Nordic data is small, under 1 GB a year. The pump.fun measurement adds about 10 MB a day while it runs.

### In the dashboard

1. In the project, choose **+ New → Database → PostgreSQL**.
2. Add the web app: **+ New → GitHub Repo**, this repository.
   - **Variables:** `DATABASE_URL` = `${{Postgres.DATABASE_URL}}` (a reference to the database's private URL), `APP_PASSWORD` = a password of your choice, `SECRET_KEY` = a long random string (for example from `openssl rand -hex 32`), and optionally `API_TOKEN` = another long random string, for reading the app from a program.
   - **Settings → Deploy:** set **Healthcheck Path** to `/health`. The start command comes from the `Dockerfile`.
   - **Settings → Networking:** choose **Generate Domain** to get the app's address.
3. Under **Settings → Source**, pick the branch to deploy from.
4. Open the app, sign in, and press **Hent historikk** on the **Data** page once. It loads the history the model needs (a year of prices, insider trades, announcements and short positions) in one to two hours; the app stays usable meanwhile. After that, the schedule keeps the data current. If the load is cut short, the nightly prices fetch the missing year share by share (see [Scheduling](#scheduling)); `/api/coverage` shows how many eligible stocks have enough history for the volatility.

Optional variables on the web service: `SOLANA_RPC_URL`, a private Solana RPC node (for example with a free Helius key), for the pump.fun measurement's holder concentration; `COINGECKO_API_KEY`, a free CoinGecko Demo key, for the pump.fun measurement's list of new launches (see [pump.fun measurement](#pumpfun-measurement); set it only here, never in the chat or the code); and `SCHEDULER=off` to stop the automatic collection. Cron services from an earlier setup can be deleted, or left: the schedule skips what they have already done.

Without `DATABASE_URL`, a command on Railway stops with an error rather than writing to a throwaway SQLite file. If you deploy with `railway up` instead of GitHub, pull the latest commit first so the `Dockerfile` is included.

### As code

[`.railway/railway.ts`](.railway/railway.ts) describes the same setup (Postgres and the web app) for Railway's infrastructure-as-code tooling (Railway CLI 5.42.1 or newer):

```sh
npm install --prefix .railway    # installs the "railway" SDK the file imports
railway link                     # choose the project and environment
railway config plan              # preview
railway config apply             # create or update the services
```

The file describes the whole project: anything not listed in it is proposed for deletion. Either start from an empty project or read the plan carefully. The name in `project("nordic-signals", ...)` and the repository in `REPO` should match yours. Set `APP_PASSWORD` and `SECRET_KEY` (and optionally `SCHEDULER` and `SOLANA_RPC_URL`) on the web service in the dashboard; the file keeps whatever values are there. Generating the domain and the first history load are still done by hand, as in steps 2 and 4 above.

## How data is stored

- **Raw layer, append-only.** `fetches` logs every request (source, URL, status, time, SHA-256), and `blobs` keeps each distinct response body once, compressed. Parsers can be improved and re-run over old payloads.
- **Parsed tables.** These hold one row per natural key, with `first_seen_at`/`last_seen_at` and the fetch IDs. Backtests filter on `first_seen_at` to see only what was known at the time. Columns that legitimately change, such as a NewsWeb correction link or a short position's size, are refreshed; everything else keeps its first value.
- **`runs`** records each collector run with its counts, warnings and errors.

Production runs on PostgreSQL, with typed columns: timestamps with time zone, dates, numbers, booleans and JSONB lists. Local development and tests can use SQLite with the same schema. Tables are created automatically on first run; there are no migrations yet, so a schema change to an existing table needs Alembic or a manual `ALTER TABLE`.

## Terms of use and privacy

This is for personal, non-commercial use, and the collectors poll slowly and identify themselves.

- **Yahoo:** personal use only.
- **Nordnet:** the stock-list endpoint is unofficial. Nordnet's customer terms may restrict automated collection, so run it at most once a day.
- **MFN:** read only through `feed.mfn.se`. mfn.se's robots.txt disallows its JSON/RSS URLs, and this package never requests them.
- **Finansinspektionen:** data may be reused with attribution.
- **Personal data:** the insider and short registers contain names, so keep the database private.
- **Sharing:** if the app's advice is ever shared with other people, it likely becomes licensable investment advice. See the report's allocation section.
- **pump.fun, GeckoTerminal and DexScreener:**
  - GeckoTerminal's keyless API is limited to about 5 calls a minute per IP address, and CoinGecko says it is not meant for scheduled polling in production; a free Demo key (`COINGECKO_API_KEY`) is the intended way. The job makes at most 2 calls a run, 15 seconds apart, never retries them, and takes only each launch's token address. CoinGecko's terms require the credit "Powered by Coingecko" where its data is shown, and the pump.fun page shows it.
  - pump.fun's API is unofficial. Its terms allow automated access only where pump.fun expressly permits it, and it has permitted none for this API, which was as true of the old list. The job looks up only each run's new launches, at most two a second, with its own User-Agent, and stops for the run on a 429, after 3 failures in a row, or once the lookup is clearly locked. After a refusal (HTTP 401 or 403 to the first 3 lookups of a run) it asks again only an hour later.
  - DexScreener's API is documented, with a limit of 300 requests a minute; the job stays well under it.
  - These responses (pump.fun, GeckoTerminal, DexScreener and Solana RPC) are not stored in the raw layer; at this frequency they would add gigabytes a year.
- **Firi:** the public market-data API needs no key. Its order books are read every 15 minutes and kept only as best bid and ask, not in the raw layer.

## Tests

```sh
.venv/bin/pytest                                                   # SQLite
TEST_DATABASE_URL=postgresql://localhost/signals_test .venv/bin/pytest   # SQLite and PostgreSQL
```

The tests run offline against trimmed copies of real responses in `tests/fixtures/`, with personal names anonymised. `TEST_DATABASE_URL` must point at a scratch database, because its tables are dropped between tests.
