"""A play-money crypto account: half in the big coins, 30 % in smaller ones and 20 % on pump.fun, to calibrate a
crypto strategy before any real money is used.

Nothing here trades. The account starts with 100 000 NOK on Firi, the Norwegian exchange that trades crypto
against NOK, and is a replay (``account``): its trades, fees and value are worked out from the stored prices each
time, so only the prices are stored (``collectors.crypto``), and late prices correct the history.

* **The parts.** Bitcoin and Ether get 25 % each (the big coins); XRP, Cardano and Solana 10 % each (the smaller
  ones); and 20 % is SOL in a wallet trading on pump.fun, which follows the pump.fun page's main fake account
  (``pumpfun.MAIN_ACCOUNT``) up and down, as a share of it would.
* **Buy and hold** (the main account) holds every coin all the time. A backtest decided this before the result was
  known (``research/PREREGISTRATION.md``, ``research/RESULTS-2026-10.md``): none of eight trading rules beat holding
  after Firi's costs and tax.
* **The trend rule** (its comparison). Every Monday at 00:00 UTC, on Sunday's close, a coin is held only while its
  price is above its average over the last 200 days; below it, its share waits in NOK until a later Monday finds it
  above again. A coin with less than 200 days of closes is held. In the backtest (B3, prices to 7 October 2026) it
  cut the worst fall from -81 % to -58 %, but after costs and tax it earned less than holding: 37.9 % a year against
  40.3 % from July 2018, 44.6 % against 51.7 % from November 2020. That comparison swings with the end date: on
  prices to 23 December 2026 (B5) the rule made 34.1 % a year from July 2018 against holding's 32.3 %. Holding rests
  on the backtest's other two tests, which every rule still fails widely: the median 3-year window and Bitcoin's
  2010-18 holdout.
* **Rebalancing.** On the first of each month at 00:00 UTC, every coin the rule holds and the pump.fun part go back
  to their share of the account, unless they are already within a fifth of it (``TOLERANCE``): that keeps the
  50/30/20 split without paying for small trades. When those trades need more money than there is, the parts above
  their share pay for it; money left over goes to the coins below theirs, then to the pump.fun part. The cash of
  the coins the rule does not hold counts as a part of its own, with their share as its target. That night's check
  also applies the trend rule.
* **A pump.fun part that cannot trade** gets no top-up. From 1 January 2027 (``PUMP_PAUSE_FROM``), while the account
  it follows cannot buy at the decision (``pumpfun.can_trade``: cash below one stake and nothing open, so it never
  will again), the month buys nothing for the part and sells nothing to pay for it: the coins that would have paid
  stay as they are, and money that was spare stays in cash. The check says so (``note``) when the month would have
  bought the top-up: SOL is only sent for at least 1 SOL (``WITHDRAWAL_SHARE``). Selling from the part is
  unchanged, and the top-ups come back once the account can trade. Earlier months bought as before. The page and
  the export mark the part stale while the account cannot trade, or while discovery has found no new launch for
  ``pumpfun.STALE_AFTER`` (``pump_stale``).
* **Prices and fees.** Firi's price list (checked 5 October 2026): 0.7 % of each trade. A trade is a market order
  at the first prices collected after the decision, buying at the best ask and selling at the best bid of Firi's
  NOK order book, so the spread is paid too: in the first days about 0.3 % for Bitcoin, 0.6-1.2 % for the smaller
  coins and 1-2.3 % for Ether, each way, at any hour. A purchase spends the money set for it, fees and spread
  included, so each part pays its own costs. The pump.fun part's
  SOL is bought on Firi and sent to a wallet for 0.05 SOL (``SOL_WITHDRAWAL``, Firi's fee from 1 December 2026;
  0.045 before), so it is only bought when that is at most 5 % of it; sending it back is free.
* **Value.** Coins at the middle of Firi's best bid and ask, the pump.fun part at its SOL's value; the cost of
  selling is paid when something is sold.

``accounts`` gives the main account (buy and hold) and the trend rule beside it; both rebalance the same way, and
give the pump.fun part the same 20 % share, valued by the same index. Each holds its own SOL in it.

Change ``ACCOUNT`` and ``STARTED_AT`` when the rules change, and the account starts again from scratch.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from statistics import fmean, median
from typing import Any

from sqlalchemy import func, select

from . import pumpfun, text
from .store import Store, utcnow

ACCOUNT = "krypto-1"  # a new name starts a new account; move STARTED_AT with it
START = 100_000.0  # NOK
STARTED_AT = datetime(2026, 10, 6, tzinfo=timezone.utc)  # the first trades: the first prices collected after this


@dataclass(frozen=True)
class Coin:
    symbol: str
    name: str
    part: str  # "big" or "small"
    weight: float  # its share of the account
    market: str  # Firi's NOK market
    yahoo: str  # its daily closes, in USD


COINS = (
    Coin("BTC", "Bitcoin", "big", 0.25, "BTCNOK", "BTC-USD"),
    Coin("ETH", "Ether", "big", 0.25, "ETHNOK", "ETH-USD"),
    Coin("XRP", "XRP", "small", 0.10, "XRPNOK", "XRP-USD"),
    Coin("ADA", "Cardano", "small", 0.10, "ADANOK", "ADA-USD"),
    Coin("SOL", "Solana", "small", 0.10, "SOLNOK", "SOL-USD"),
)
COIN = {c.symbol: c for c in COINS}
PUMPFUN = 0.20  # the pump.fun part's share
SOL = "SOLNOK"  # where the pump.fun part's SOL is bought, sold and valued
PARTS = {"big": "Store mynter", "small": "Mindre mynter", "pumpfun": "pump.fun"}

FEE = 0.007  # Firi, on each trade (firi.com/no/priser, checked 5 October 2026)
SOL_WITHDRAWAL = 0.05  # SOL, to send SOL from Firi to a wallet
TREND_DAYS = 200
TOLERANCE = 0.2  # the monthly rebalancing leaves a holding that is within this share of its target
CARRY_READINGS = 12  # the flipping replay's last hour (a reading every 5 minutes), whose median carries on
FLIPPING = {("pf3", "take_profit_100")}  # until 5 Nov 2026 its readings could flip between states
DECIDE_AT = time(0, 0)  # UTC: the day before has closed
MIN_TRADE = 10.0  # NOK: smaller trades are left out
CASH = "NOK"  # the monthly rebalancing's key for the cash of the coins the trend rule does not hold
WITHDRAWAL_SHARE = 0.05  # SOL is bought for the pump.fun part only if sending it costs at most this share
# Monthly rebalancings decided from then on skip the top-up of a pump.fun part whose account cannot trade. Earlier
# ones replay as they were: 1 November 2026 topped up an account that could not buy at the decision (a state of the
# old replay, which flipped until 5 November), and 1 December one left with 0.057 SOL and a single near-worthless
# position, so it could still trade at the decision; it froze at 07:11 that day.
PUMP_PAUSE_FROM = datetime(2027, 1, 1, tzinfo=timezone.utc)


# The prices

@dataclass
class Prices:
    """What the replay needs: Firi's best bid and ask at each collector run that got every market, the coins' daily
    closes, and the pump.fun main account's value over time as an index, with its cash and open positions at each
    reading."""
    runs: list[tuple[datetime, dict[str, tuple[float, float]]]]
    closes: dict[str, tuple[list[date], list[float]]]
    pump_times: list[datetime] = field(default_factory=list)
    pump_index: list[float] = field(default_factory=list)
    pump_states: list[tuple[float, int]] = field(default_factory=list)

    def pump(self, at: datetime) -> float:
        k = bisect.bisect_right(self.pump_times, at)
        if k:
            return self.pump_index[k - 1]
        return self.pump_index[0] if self.pump_index else 1.0

    def pump_state(self, at: datetime) -> tuple[float, int] | None:
        """The followed account's cash (SOL) and open positions at its latest reading by ``at``; None before any.
        Each reading was recorded when it was taken, so this is what was known then."""
        k = bisect.bisect_right(self.pump_times, at)
        return self.pump_states[k - 1] if k and self.pump_states else None

    def pump_trading(self, at: datetime) -> bool | None:
        """Whether the followed account could still trade at ``at`` (``pumpfun.can_trade``); None before any reading."""
        state = self.pump_state(at)
        return None if state is None else pumpfun.can_trade(*state)

    def latest(self, now: datetime) -> tuple[datetime, dict[str, tuple[float, float]]] | None:
        k = bisect.bisect_right([at for at, _ in self.runs], now)
        return self.runs[k - 1] if k else None


def load(store: Store) -> Prices:
    q = store.table("crypto_quotes")
    markets = {c.market for c in COINS}
    runs: dict[datetime, dict[str, tuple[float, float]]] = {}
    for r in store.query(select(q).where(q.c.at >= STARTED_AT - timedelta(days=2)).order_by(q.c.at)):
        runs.setdefault(_aware(r["at"]), {})[r["market"]] = (r["bid"], r["ask"])
    bars = store.table("price_bars")
    symbols = {c.yahoo: c.symbol for c in COINS}
    closes: dict[str, tuple[list[date], list[float]]] = {}
    for r in store.query(select(bars.c.symbol, bars.c.ts, bars.c.close)
                         .where(bars.c.symbol.in_(list(symbols)), bars.c.interval == "1d", bars.c.close > 0)
                         .order_by(bars.c.ts)):
        days, values = closes.setdefault(symbols[r["symbol"]], ([], []))
        days.append(datetime.fromtimestamp(r["ts"], timezone.utc).date())
        values.append(r["close"])
    times, index, states = _pump_index(store, STARTED_AT - timedelta(days=1))
    return Prices([(at, books) for at, books in runs.items() if markets <= books.keys()], closes, times, index, states)


def freshness(store: Store) -> tuple[str, datetime | None]:
    """A stamp that changes whenever the account's data does (new prices from Firi, a new value of the pump.fun
    account), and when it last changed: what the page polls to stay live."""
    quoted = _aware(store.scalar(select(func.max(store.table("crypto_quotes").c.at))))
    pumped = _aware(store.scalar(select(func.max(store.table("pf_equity").c.at))))
    stamp = ".".join(str(int(t.timestamp() * 1000)) if t else "0" for t in (quoted, pumped))
    return stamp, max((t for t in (quoted, pumped) if t), default=None)


def _pump_index(store: Store, since: datetime) -> tuple[list[datetime], list[float], list[tuple[float, int]]]:
    """The pump.fun main account's value from ``since`` as an index starting at 1, and its cash and open positions
    at each reading. It moves with the account's
    value in SOL; a new screen version or account name (``pumpfun.MAIN_ACCOUNT``, for new rules or a corrected
    replay) carries on from the level where the last one ended, so a change is never booked as a gain or a loss, and
    one that has been replaced never counts again (a deploy overlap, a rollback). The old replay could flip between
    states from one reading to the next (``FLIPPING``), so where it ended its last hour's median carries on."""
    e = store.table("pf_equity")
    times: list[datetime] = []
    index: list[float] = []
    states: list[tuple[float, int]] = []
    level, last, recent, ended = 1.0, None, [], set()
    for r in store.query(select(e.c.at, e.c.equity, e.c.cash, e.c.open_positions, e.c.screen_version, e.c.account)
                         .where(e.c.at >= since).order_by(e.c.at)):
        key = (r["screen_version"], r["account"])
        if key in ended:
            continue
        if last is not None and last[0] == key:
            if last[1] > 0:
                level *= r["equity"] / last[1]
        elif last is not None:  # a new version or name carries on
            if last[0] in FLIPPING:
                level = median(recent)
            ended.add(last[0])
            recent = []
        last = (key, r["equity"])
        recent = [*recent[-(CARRY_READINGS - 1):], level]
        times.append(_aware(r["at"]))
        index.append(level)
        states.append((r["cash"], r["open_positions"]))
    return times, index, states


def pump_stale(prices: Prices, newest_launch: datetime | None, at: datetime) -> list[str]:
    """Why the pump.fun part stands still at ``at``, in plain Norwegian; empty while it can move. The account it
    follows cannot trade (``pumpfun.can_trade``), so the part is only SOL; or discovery has found no launch for
    ``pumpfun.STALE_AFTER`` (``newest_launch`` is the newest created by ``at``), so the account gets nothing new to
    buy."""
    reasons = []
    state = prices.pump_state(at)
    if state is not None and not pumpfun.can_trade(*state):
        reasons.append(f"Kontoen den følger på pump.fun-siden har {text.number(state[0], 3)} SOL, mindre enn "
                       f"innsatsen på {text.number(pumpfun.PAPER_STAKE, 1)} SOL, og ingen åpne posisjoner, så den "
                       "kan ikke kjøpe flere tokens. Delen er bare SOL nå.")
    if pumpfun.discovery_stale(newest_launch, at):
        found = (f"har ikke funnet nye lanseringer siden {text.date_time(newest_launch)}" if newest_launch
                 else "har ikke funnet noen lanseringer ennå")
        reasons.append(f"pump.fun-siden {found}, så hovedkontoen der får ingen nye tokens å kjøpe.")
    return reasons


def trend(closes: tuple[list[date], list[float]] | None, before: date) -> dict[str, Any] | None:
    """The trend rule's view on the closes of the days before ``before``: the latest, its average over TREND_DAYS
    days and whether it is above; None without that much history."""
    if not closes:
        return None
    days, values = closes
    k = bisect.bisect_left(days, before)
    if k < TREND_DAYS:
        return None
    average = fmean(values[k - TREND_DAYS:k])
    close = values[k - 1]
    return {"day": days[k - 1], "close": close, "average": average, "gap": close / average - 1,
            "above": close > average}


# When it decides

def decisions(until: datetime, *, trend: bool) -> list[tuple[datetime, str]]:
    """The account's decisions up to ``until``: the start, each first of the month and, with the trend rule, each
    Monday, at 00:00 UTC. A Monday that is the first is the month's."""
    out = [(STARTED_AT, "start")] if STARTED_AT <= until else []
    day = STARTED_AT.date() + timedelta(days=1)
    while (at := datetime.combine(day, DECIDE_AT, timezone.utc)) <= until:
        if day.day == 1:
            out.append((at, "month"))
        elif trend and day.weekday() == 0:
            out.append((at, "week"))
        day += timedelta(days=1)
    return out


def upcoming(now: datetime) -> dict[str, datetime]:
    """The next start, weekly check and monthly rebalancing after ``now``."""
    if now < STARTED_AT:
        return {"start": STARTED_AT}
    week = month = None
    day = now.date() + timedelta(days=1)
    while week is None or month is None:
        at = datetime.combine(day, DECIDE_AT, timezone.utc)
        if month is None and day.day == 1:
            month = at
        if week is None and day.weekday() == 0 and day.day != 1:
            week = at
        day += timedelta(days=1)
    return {"week": week, "month": month}


# The account, worked out from the prices

@dataclass
class Holding:
    units: float = 0.0  # coins; for the pump.fun part, SOL at an index of 1 (``Prices.pump``)
    cost: float = 0.0  # NOK paid for what is held, fees and spread included (average cost)


class _Book:
    def __init__(self, trend: bool):
        self.trend = trend
        self.cash = START
        self.coins = {c.symbol: Holding() for c in COINS}
        self.pump = Holding()
        self.wanted: dict[str, bool] = {}  # the trend rule's view at the latest check
        self.trades: list[dict[str, Any]] = []
        self.checks: list[dict[str, Any]] = []
        self.history: list[tuple[datetime, float]] = []
        self.started_at: datetime | None = None
        self.fees = self.spread = self.withdrawals = 0.0

    def value(self, books: dict[str, tuple[float, float]], index: float) -> float:
        return (self.cash + sum(self.coins[c.symbol].units * mid_price(books[c.market]) for c in COINS)
                + self.pump.units * index * mid_price(books[SOL]))

    def decide(self, decided: datetime, kind: str, at: datetime, books: dict[str, tuple[float, float]],
               prices: Prices) -> None:
        index = prices.pump(at)
        views = {c.symbol: trend(prices.closes.get(c.symbol), decided.date()) for c in COINS}
        wanted = {s: not self.trend or v is None or v["above"] for s, v in views.items()}
        value = self.value(books, index)
        # Each part: what it holds and should hold, in NOK at the middle price. The pump.fun part's key is None.
        parts: dict[str | None, tuple[float, float, float]] = {
            c.symbol: (self.coins[c.symbol].units * mid_price(books[c.market]),
                       c.weight * value if wanted[c.symbol] else 0.0, c.weight) for c in COINS}
        parts[None] = (self.pump.units * index * mid_price(books[SOL]), PUMPFUN * value, PUMPFUN)
        moves: dict[str | None, tuple[float, str]] = {}  # the change to make, in NOK, and why
        switched = {c.symbol for c in COINS if kind != "start" and wanted[c.symbol] != self.wanted.get(c.symbol)}
        for key, (held, target, weight) in parts.items():
            if kind == "start":
                moves[key] = (target - held, f"Start: {text.percent(weight, 0)} av kontoen")
            elif key in switched:
                view = views[key]
                gap = text.percent(view["gap"], 1, True) if view else "for kort historikk"
                moves[key] = (target - held, f"Over snittet for {TREND_DAYS} dager igjen ({gap})" if wanted[key]
                              else f"Under snittet for {TREND_DAYS} dager ({gap})")
            elif kind == "month" and abs(held - target) > TOLERANCE * target:
                moves[key] = (target - held, f"Månedlig rebalansering fra {text.percent(held / value, 1)} til "
                                             f"{text.percent(weight, 0)}")
        # A pump.fun part whose account cannot trade gets no top-up (from PUMP_PAUSE_FROM): what the month would have
        # bought for it is left where it is, so no coin is sold to pay for it either.
        state = prices.pump_state(decided)
        paused = (kind == "month" and decided >= PUMP_PAUSE_FROM and state is not None
                  and not pumpfun.can_trade(*state))
        held_back = moves.pop(None)[0] if paused and moves.get(None, (0.0, ""))[0] > 0 else 0.0
        # The cash that stays: on the first of the month, the share of the coins the rule does not hold.
        keep, skipped = self._settle(moves, parts, value, switched, paused) if kind == "month" else (0.0, 0.0)
        held_back = held_back or skipped
        before = len(self.trades)
        # Sales first, so their money is there for the purchases.
        for key, (change, reason) in moves.items():
            if change < -MIN_TRADE:
                received = self._sell_part(key, -change, parts[key][1] == 0, books, index, at, decided, kind, reason)
                if kind == "month" and key in switched:  # a coin the rule leaves pays its costs from its own cash
                    keep -= -change - received
        for key, (change, reason) in moves.items():
            if change > MIN_TRADE:
                self._buy_part(key, min(change, self.cash - keep), books, index, at, decided, kind, reason)
        self.wanted = wanted
        self.started_at = self.started_at or at
        self.checks.append({"decided_at": decided, "at": at, "kind": kind, "value": value,
                            "trades": len(self.trades) - before, "wanted": wanted, "views": views})
        # Noted only if the month would have bought it (``_buy_part``): a top-up too small to be worth sending SOL
        # for, or for a part whose index is dead, would have stayed in cash anyway, so nothing was held back.
        if held_back > MIN_TRADE and index > 0 and _worth_sending(held_back, books[SOL]):
            self.checks[-1].update(pumpfun_held_back=held_back, note=(
                f"pump.fun-delen fikk ikke påfyll på {text.nok(held_back)}: kontoen den følger, hadde "
                f"{text.number(state[0], 3)} SOL, mindre enn innsatsen på {text.number(pumpfun.PAPER_STAKE, 1)} SOL, "
                "og ingen åpne posisjoner, så den kan ikke kjøpe flere tokens. Pengene ble der de var."))

    def _settle(self, moves: dict[str | None, tuple[float, str]], parts: dict[str | None, tuple[float, float, float]],
                value: float, switched: set[str], paused: bool = False) -> tuple[float, float]:
        """The month's money in and out, and the cash to keep. The cash of the coins the trend rule does not hold is
        a part too, with their share as its target, once the coins the rule switches have been bought or sold. What
        the parts outside their band need beyond the spare cash is sold from the parts within their band and above
        their target, and what is left over goes to those below it: first the coins, then the pump.fun part, where
        a purchase pays a fixed fee to send the SOL. ``paused``: the pump.fun part gets none of it, and the second
        value returned is what it would have got, which stays in cash."""
        share = max(0.0, value - sum(target for _, target, _ in parts.values()))
        cash = self.cash - sum(change for key, (change, _) in moves.items() if key in switched)
        keep = cash if abs(cash - share) <= TOLERANCE * share else share
        spare = self.cash - keep - sum(change for change, _ in moves.values())
        others = {key: (held, target, weight) for key, (held, target, weight) in parts.items()
                  if key not in moves and target > 0}
        if keep == cash and share > 0:
            others[CASH] = (cash, share, share / value)
        if spare < -MIN_TRADE:
            gaps = {key: held - target for key, (held, target, _) in others.items() if held > target}
            reason = "for å betale for de andre delene"
        elif spare > MIN_TRADE:
            gaps = {key: target - held for key, (held, target, _) in others.items() if held < target and key}
            reason = "med pengene som ble til overs"
        else:
            return keep, 0.0
        total = sum(gaps.values())
        moved = min(abs(spare), total)
        for key, gap in gaps.items():
            held, _, weight = others[key]
            change = moved * gap / total * (1 if spare > 0 else -1)
            if key == CASH:
                keep += change
                continue
            moves[key] = (change, f"Månedlig rebalansering fra {text.percent(held / value, 1)} mot "
                                  f"{text.percent(weight, 0)}, {reason}")
        held, target, weight = others.get(None, (0.0, 0.0, PUMPFUN))
        top_up = min(spare - moved, target - held)
        if spare > 0 and top_up > MIN_TRADE:
            if paused:
                return keep, top_up
            moves[None] = (top_up, f"Månedlig rebalansering fra {text.percent(held / value, 1)} mot "
                                   f"{text.percent(weight, 0)}, {reason}")
        return keep, 0.0

    def _sell_part(self, key: str | None, amount: float, everything: bool, books: dict[str, tuple[float, float]],
                   index: float, at: datetime, decided: datetime, kind: str, reason: str) -> float:
        """Sell ``amount`` NOK of a part at the middle price (all of it when its target is nothing); returns what
        the sale brought in."""
        if key is None:
            if index <= 0:  # the followed account is worth nothing, and so is the part: nothing to sell
                return 0.0
            book = books[SOL]
            sol = min(amount / mid_price(book), self.pump.units * index)
            return self._sell("pump.fun", "pump.fun-delen", "pumpfun", self.pump, sol / index, book, at, decided,
                              kind, f"{reason}: SOL tilbake til Firi og solgt", per_unit=index)["cash"]
        c = COIN[key]
        h, book = self.coins[key], books[c.market]
        units = h.units if everything else min(amount / mid_price(book), h.units)
        return self._sell(c.symbol, c.name, c.part, h, units, book, at, decided, kind, reason)["cash"]

    def _buy_part(self, key: str | None, amount: float, books: dict[str, tuple[float, float]], index: float,
                  at: datetime, decided: datetime, kind: str, reason: str) -> None:
        """Spend ``amount`` NOK on a part, fees and spread included, as far as the cash goes."""
        spend = min(amount, self.cash)
        if spend < MIN_TRADE:
            return
        if key is None:
            book = books[SOL]
            if not _worth_sending(spend, book) or index <= 0:  # too little to be worth sending, or a dead index
                return
            sol = spend / (book[1] * (1 + FEE))
            trade = self._buy("pump.fun", "pump.fun-delen", "pumpfun", self.pump, sol, book, at, decided, kind,
                              f"{reason}: SOL kjøpt og sendt til lommeboken", per_unit=index,
                              units=(sol - SOL_WITHDRAWAL) / index)
            trade["withdrawal"] = SOL_WITHDRAWAL * mid_price(book)
            self.withdrawals += trade["withdrawal"]
            return
        c = COIN[key]
        book = books[c.market]
        self._buy(c.symbol, c.name, c.part, self.coins[key], spend / (book[1] * (1 + FEE)), book, at, decided, kind,
                  reason)

    def _buy(self, asset: str, name: str, part: str, h: Holding, qty: float, book: tuple[float, float],
             at: datetime, decided: datetime, kind: str, reason: str, *, per_unit: float = 1.0,
             units: float | None = None) -> dict[str, Any]:
        """Buy ``qty`` (coins, or SOL for the pump.fun part) at the best ask; ``units`` is what the holding gets."""
        ask, mid = book[1], mid_price(book)
        paid = qty * ask * (1 + FEE)
        self.cash -= paid
        h.units += qty / per_unit if units is None else units
        h.cost += paid
        trade = self._trade(at, decided, kind, "buy", asset, name, part, qty, ask, mid, -paid, reason)
        return trade

    def _sell(self, asset: str, name: str, part: str, h: Holding, units: float, book: tuple[float, float],
              at: datetime, decided: datetime, kind: str, reason: str, *, per_unit: float = 1.0) -> dict[str, Any]:
        """Sell ``units`` of the holding at the best bid: coins, or for the pump.fun part SOL at an index of 1."""
        bid, mid = book[0], mid_price(book)
        share = min(units / h.units, 1.0)
        qty = units * per_unit
        received = qty * bid * (1 - FEE)
        cost = h.cost * share
        self.cash += received
        h.units, h.cost = (0.0, 0.0) if share >= 1 - 1e-9 else (h.units - units, h.cost - cost)
        trade = self._trade(at, decided, kind, "sell", asset, name, part, qty, bid, mid, received, reason)
        trade.update(result=received - cost, result_pct=(received - cost) / cost if cost else None)
        return trade

    def _trade(self, at: datetime, decided: datetime, kind: str, side: str, asset: str, name: str, part: str,
               qty: float, price: float, mid: float, cash: float, reason: str) -> dict[str, Any]:
        fee, spread = qty * price * FEE, qty * abs(price - mid)
        self.fees += fee
        self.spread += spread
        trade = {"at": at, "decided_at": decided, "kind": kind, "side": side, "asset": asset, "name": name,
                 "part": part, "qty": qty, "price": price, "mid": mid, "value": qty * price, "fee": fee,
                 "spread": spread, "withdrawal": 0.0, "cash": cash, "result": None, "result_pct": None,
                 "reason": reason, "pumpfun_stale": None}
        self.trades.append(trade)
        return trade


def account(store: Store | None, now: datetime | None = None, *, trend: bool = True,
            prices: Prices | None = None) -> dict[str, Any]:
    """The account replayed from the start up to ``now``: each decision is carried out at the first prices collected
    after it (a decision without them yet is pending), and the account is valued at each collection.

    ``store`` may be None when ``prices`` is given (``research/b3_crypto/crosscheck.py`` replays its own closes): the
    replay reads nothing else from it. Only the display's discovery lookups need it, so without one a pump.fun
    trade's ``pumpfun_stale`` stays None and the summary knows of no launch."""
    now = now or utcnow()
    prices = prices or load(store)
    book = _Book(trend)
    planned = decisions(now, trend=trend)
    i = 0
    for at, books in prices.runs:
        if at > now:
            break
        while i < len(planned) and planned[i][0] <= at:
            book.decide(*planned[i], at, books, prices)
            i += 1
        if book.started_at is not None:
            book.history.append((at, book.value(books, prices.pump(at))))
    if store is not None:
        for trade in book.trades:  # whether the pump.fun part stood still when its trade was decided
            if trade["part"] == "pumpfun":
                decided = trade["decided_at"]
                trade["pumpfun_stale"] = bool(pump_stale(prices, pumpfun.newest_launch(store, decided), decided))
    return _summary(book, prices, now, planned[i:],
                    pumpfun.newest_launch(store, now) if store is not None else None)


def accounts(store: Store, now: datetime | None = None) -> dict[str, dict[str, Any]]:
    """The main account (buy and hold) and its comparison (the trend rule), from the same prices."""
    now = now or utcnow()
    prices = load(store)
    return {"hold": account(store, now, trend=False, prices=prices),
            "trend": account(store, now, trend=True, prices=prices)}


def _summary(book: _Book, prices: Prices, now: datetime, pending: list[tuple[datetime, str]],
             newest_launch: datetime | None) -> dict[str, Any]:
    latest = prices.latest(now)
    valued_at, books = latest if latest else (None, None)
    index = prices.pump(valued_at) if valued_at else 1.0
    equity = book.value(books, index) if books else book.cash
    coins = []
    for c in COINS:
        h = book.coins[c.symbol]
        bid, ask = books[c.market] if books else (None, None)
        price = mid_price(books[c.market]) if books else None
        value = h.units * price if price else 0.0
        coins.append({"symbol": c.symbol, "name": c.name, "part": c.part, "weight": c.weight, "market": c.market,
                      "units": h.units, "bid": bid, "ask": ask, "price": price, "value": value,
                      "share": value / equity if equity else 0.0, "cost": h.cost,
                      "result": value - h.cost if h.units else None,
                      "result_pct": value / h.cost - 1 if h.units and h.cost else None,
                      "wanted": book.wanted.get(c.symbol),
                      "trend": trend(prices.closes.get(c.symbol), (now + timedelta(days=1)).date())})
    sol_price = mid_price(books[SOL]) if books else None
    pump_sol = book.pump.units * index
    pump_value = pump_sol * sol_price if sol_price else 0.0
    pump = {"sol": pump_sol, "value": pump_value, "share": pump_value / equity if equity else 0.0,
            "weight": PUMPFUN, "cost": book.pump.cost, "sol_price": sol_price,
            "result": pump_value - book.pump.cost if book.pump.units else None,
            "result_pct": pump_value / book.pump.cost - 1 if book.pump.units and book.pump.cost else None}
    reasons = pump_stale(prices, newest_launch, now)
    pump.update(stale=bool(reasons), stale_reasons=reasons, can_trade=prices.pump_trading(now),
                newest_launch=newest_launch)
    parts = []
    for key, name in PARTS.items():
        value = pump_value if key == "pumpfun" else sum(c["value"] for c in coins if c["part"] == key)
        weight = PUMPFUN if key == "pumpfun" else sum(c.weight for c in COINS if c.part == key)
        parts.append({"key": key, "name": name, "weight": weight, "value": value,
                      "share": value / equity if equity else 0.0})
    return {
        "account": ACCOUNT, "trend": book.trend, "start": START, "started_at": book.started_at,
        "valued_at": valued_at, "cash": book.cash, "equity": equity, "result": equity / START - 1,
        "coins": coins, "pumpfun": pump, "parts": parts, "trades": book.trades, "checks": book.checks,
        "history": book.history, "pending": pending,
        "fees": book.fees, "spread": book.spread, "withdrawals": book.withdrawals,
        "costs": book.fees + book.spread + book.withdrawals,
        "upcoming": upcoming(now),
    }


def mid_price(book: tuple[float, float]) -> float:
    """The middle of the best bid and ask."""
    return (book[0] + book[1]) / 2


def _worth_sending(nok: float, book: tuple[float, float]) -> bool:
    """Whether ``nok`` buys enough SOL at Firi's best ask (``book``), fee paid, that sending it to the pump.fun
    part's wallet costs at most ``WITHDRAWAL_SHARE`` of it: from 1 SOL."""
    sol = nok / (book[1] * (1 + FEE))
    return SOL_WITHDRAWAL <= WITHDRAWAL_SHARE * sol


def _aware(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt
