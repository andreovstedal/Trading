"""A play-money Nordnet account that trades on the advisor's recommendations, to calibrate them.

Nothing here trades. The account starts with 500 000 NOK and follows the advisor's own rules (up to 12 positions
of at least 20 000 NOK), the way a customer of Nordnet in Norway would trade them on an ASK:

* **When.** Orders are decided in the evening, once both markets have closed and the nightly data is in
  (``decide``), and fill at the opening price of the stock's next trading day: the opening auction, where every
  order gets the same price, so no spread is paid. Oslo Børs trades 09:00-16:25 and Nasdaq Stockholm
  09:00-17:30, Norwegian time. An order fills on the first day its stock traded after the decision, from the
  prices, so a halt or a day without trades waits; one whose stock has not traded within 5 of its market's
  trading days lapses. The markets' calendars (``MARKETS``) count those days and a short-term position's
  holding period, and show on the page whether the markets are open.
* **Fees.** Nordnet's Norwegian price list, class Mini (checked 4 October 2026, the cheapest for trades under
  52 667 NOK): 0.15 % of each trade in Nordic shares, at least 29 NOK. Swedish shares bought from a NOK account
  also pay 0.25 % on each automatic currency exchange, buying and selling.
* **Dividends** are credited on the ex-date, from Yahoo's dividend events; Swedish ones after 15 % withholding
  tax (the tax treaty's rate for a Norwegian resident). An ASK pays no Norwegian tax on them.
* **Splits** (Yahoo's split events, ``advisor.splits``): from the ex-date a holding has numerator / denominator
  shares for each one, at the same cost, as Nordnet's prices fall by that ratio. Nordnet holds whole shares: a
  fraction left over (a reverse split, or 3:2) is paid out in cash at the ex-date's closing price, without fees, and
  takes its part of the cost with it. An order decided before an ex-date and filled on or after it has its shares
  converted the same way. Yahoo's prices and dividends are turned back into the prices as traded each day.
* **Value.** Positions are valued at each day's closing price, as Nordnet's account overview does: the cost of
  selling is paid when a position is sold. While a market is open, and for an hour after, the stocks the account
  holds or has orders for are fetched from Yahoo every half hour (``watched_symbols``): the morning's orders fill at
  the opening price soon after 09:00, and the account is valued at the latest prices, then the closing auction's,
  until Nordnet's evening snapshot replaces them.

The long-term part is rebalanced on the first trading evening of a month: every month for the first account, and
in January, April, July and October for the second (``Version.rebalance_months``). Holdings the advisor still ranks
among the best 2 × 12 eligible stocks stay, the rest are sold, and the best-ranked stocks it does not hold are
bought until it holds 12, at most 3 from one sector (the research report's buy/hold spread: stricter to enter than
to stay, so turnover and courtage stay low). That evening's recommendation is logged like any other, so the track
record measures it too. Every evening's short-term signals are logged (``paper_signals``) and followed on paper
whether bought or not (``paper_signals.record``); the first account also bought them, at most 2 a day and as many
at once as its 50 000 NOK allowed, selling each after 5 trading days.

The rules come in versions (``VERSIONS``), each a fresh account of 500 000 NOK from its first evening; the one
before it stops deciding then and keeps its record. The account is a replay (``account``): the orders are
stored, and the fills, fees, dividends and value are worked out from the prices each time, so late data
corrects the history. A change to the rules is a new version.
"""

from __future__ import annotations

import logging
import math
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import func, insert, select

from ..collectors.base import NORDIC_TZ
from ..collectors.yahoo import EXCHANGE_SUFFIX, yahoo_symbol
from ..store import Store, utcnow
from . import coverage, recommend
from .allocation import MAX_SHORT_POSITIONS, SHORT_HORIZON_DAYS, Policy, short_sleeve
from .features import build_features, trading_day
from .recommend import FX_PAIRS, load_fx
from .scoring import MODEL_VERSION, PARAMS, Scored, score_stocks
from .splits import Split, load_splits, split_factor, yahoo_factor

log = logging.getLogger(__name__)

ORIGIN = "lekepenger"  # recommendations.origin of the account's rebalance recommendations
START = 500_000.0  # NOK


@dataclass(frozen=True)
class Version:
    """One set of the account's rules, run as its own account from ``first_evening`` until the next version's."""
    name: str  # paper_orders.account and paper_days.account
    first_evening: date
    policy: dict[str, Any]
    hold_rank: int = 2  # long-term holdings stay while ranked among the best hold_rank × positions
    rebalance_months: tuple[int, ...] | None = None  # the months the long-term part is rebalanced; None: every month
    about: str = ""


VERSIONS = (
    Version("lekepenger-1", date(2026, 10, 5),
            {"long_pct": 90.0, "short_pct": 10.0, "cash_pct": 0.0, "max_positions": 12, "min_position": 20_000.0,
             "short_paper_only": False, "ask_only": False, "countries": ("NO", "SE")},
            about="90 % langsiktig og 10 % i kortsiktige signaler, modell v2 til v4"),
    # The backtests (research/RESULTS-2026-10.md): no short-term signal earned its costs, so they are only
    # followed on paper; the account holds shares an ASK can hold, as the dividends already assume: on a regulated
    # market only (``Stock.ask_exclusion``). From income year 2027 an ASK may also hold shares on a multilateral
    # trading facility; the account keeps the narrower rule, so its rules stay as they started. B4
    # (research/b4_turnover/): checking the long-term part quarterly kept the return and cut the costs.
    Version("lekepenger-2", date(2026, 11, 2),
            {"long_pct": 100.0, "short_pct": 0.0, "cash_pct": 0.0, "max_positions": 12, "min_position": 20_000.0,
             "short_paper_only": True, "ask_only": True, "countries": ("NO", "SE")},
            rebalance_months=(1, 4, 7, 10),
            about="hele beløpet langsiktig, modell v4, ombalansert hvert kvartal, kortsiktige signaler bare på papir"),
)


def version_on(day: date) -> Version:
    """The version deciding on the evening of ``day``: the latest to have started (the first, before any had)."""
    started = [v for v in VERSIONS if v.first_evening <= day]
    return started[-1] if started else VERSIONS[0]


def named(name: str, now: datetime | None = None) -> Version | None:
    """The version called ``name``, if it has started by the evening of ``now``."""
    started = evening_of(now or utcnow())
    return next((v for v in VERSIONS if v.name == name and v.first_evening <= started), None)


def _next(version: Version) -> Version | None:
    later = [v for v in VERSIONS if v.first_evening > version.first_evening]
    return later[0] if later else None

# Nordnet Norway, class Mini, Nordic shares; automatic currency exchange (nordnet.no/kundeservice/prisliste).
COURTAGE = 0.0015
COURTAGE_MIN = 29.0  # NOK
FX_SPREAD = 0.0025  # on each exchange
SE_DIVIDEND_TAX = 0.15

SHORT_HOLD = SHORT_HORIZON_DAYS  # trading days a short-term position is held
MAX_NEW_SHORT = 2  # new short-term trades an evening
ORDER_DAYS = 5  # an order lapses if its stock has not traded within this many of its market's trading days
# A buy the cash at the opening cuts to less than this share of its shares, and below the smallest position,
# lapses; a small cut, from a higher opening price, leaves a position about the size the evening planned.
CUT_KEEPS = 0.9
AFTER_CLOSE = time(18, 0)  # Norwegian time: a snapshot from then on has the day's closing prices
EVENING = time(21, 0)  # UTC: the account decides after the nightly collection and MFN's press releases
EVENING_ENDS = time(6, 0)  # Norwegian time: until then, a decision belongs to the evening before
WATCH_AFTER_CLOSE = timedelta(hours=1)  # the stocks are fetched until this long after a market closes
INTRADAY = timedelta(minutes=30)  # how often the account's stocks are fetched while a market is open
# The yardstick: each market's benchmark index with dividends reinvested, as a Norwegian index fund would hold it.
INDEXES = {"NO": "OSEBX.OL", "SE": "^OMXSBGI"}  # Oslo Børs Benchmark Index_GI, OMX Stockholm Benchmark_GI


@dataclass(frozen=True)
class Market:
    name: str
    opens: time
    closes: time
    holidays: frozenset[date]
    half_days: frozenset[date]
    half_day_closes: time  # when a half day closes: its closing auction's end, as ``closes``


def _dates(text: str) -> frozenset[date]:
    return frozenset(date.fromisoformat(d) for d in text.split())


# Norwegian time; the two markets share a time zone. Holidays and half days from Euronext's calendar for Oslo
# (euronext.com/en/trade/trading-hours-holidays; 2027's checked 30 December 2026, with the half day's 13:10 close
# for shares) and Nasdaq's for Stockholm (nasdaq.com/european-market-activity/trading-hours; 2027's as Cboe Europe's
# holiday table lists them). Yahoo's intraday bars for Stockholm stop at 13:00 on some full days (23 December 2026,
# the day before Midsummer Eve), but its daily bars and Nordnet's closes show them trading until 17:30: not half
# days. Add each new year's dates (a test fails from 1 October until next year's are in).
MARKETS = {
    "NO": Market("Oslo Børs", time(9, 0), time(16, 25),
                 _dates("2026-01-01 2026-04-02 2026-04-03 2026-04-06 2026-05-01 2026-05-14 2026-05-25 2026-12-24"
                        " 2026-12-25 2026-12-31 2027-01-01 2027-03-25 2027-03-26 2027-03-29 2027-05-06 2027-05-17"
                        " 2027-12-24 2027-12-31"),
                 _dates("2026-04-01 2027-03-24"), time(13, 10)),
    "SE": Market("Nasdaq Stockholm", time(9, 0), time(17, 30),
                 _dates("2026-01-01 2026-01-06 2026-04-03 2026-04-06 2026-05-01 2026-05-14 2026-06-19 2026-12-24"
                        " 2026-12-25 2026-12-31 2027-01-01 2027-01-06 2027-03-26 2027-03-29 2027-05-06 2027-06-25"
                        " 2027-12-24 2027-12-31"),
                 _dates("2026-01-05 2026-04-02 2026-04-30 2026-05-13 2026-10-30 2027-01-05 2027-03-25 2027-04-30"
                        " 2027-05-05 2027-11-05"), time(13, 0)),
}


def trading_hours(country: str, day: date) -> tuple[datetime, datetime] | None:
    """When the market trades on ``day``, or None if it is closed."""
    market = MARKETS[country]
    if day.weekday() >= 5 or day in market.holidays:
        return None
    closes = market.half_day_closes if day in market.half_days else market.closes
    return datetime.combine(day, market.opens, NORDIC_TZ), datetime.combine(day, closes, NORDIC_TZ)


def market_status(country: str, now: datetime) -> dict[str, Any]:
    """Whether the market is open now, until when, and when it next opens."""
    local = now.astimezone(NORDIC_TZ)
    hours = trading_hours(country, local.date())
    is_open = hours is not None and hours[0] <= local < hours[1]
    next_open = None
    for ahead in range(15):
        later = trading_hours(country, local.date() + timedelta(days=ahead))
        if later and later[0] > local:
            next_open = later[0]
            break
    return {"country": country, "name": MARKETS[country].name, "open": is_open,
            "closes": hours[1] if is_open else None, "next_open": next_open}


def market_days(country: str, after: date, until: date) -> list[date]:
    """The market's trading days after ``after``, up to and including ``until``."""
    out, day = [], after
    while day < until:
        day += timedelta(days=1)
        if trading_hours(country, day):
            out.append(day)
    return out


def watched_symbols(store: Store, now: datetime | None = None) -> list[str]:
    """Yahoo symbols for the stocks the account holds or has orders waiting for, and SEK/NOK, while a market is open
    and for an hour after it closes (none otherwise): fetched during the day, so an order fills soon after the
    opening and the account is valued at the latest prices, then the closing prices, instead of yesterday's."""
    now = now or utcnow()
    if not any(_watched(country, now) for country in MARKETS):
        return []
    state = account(store, now)
    stocks = {(s["symbol"], s["country"]) for s in (*state["positions"], *state["pending"])}
    symbols = sorted(yahoo_symbol(symbol, country) for symbol, country in stocks
                     if symbol and country in EXCHANGE_SUFFIX)
    return [*symbols, *FX_PAIRS.values(), *INDEXES.values()] if symbols else []


def _watched(country: str, now: datetime) -> bool:
    """From the opening until an hour after the close, so the last fetch has the closing auction's price."""
    hours = trading_hours(country, now.astimezone(NORDIC_TZ).date())
    return hours is not None and hours[0] <= now < hours[1] + WATCH_AFTER_CLOSE


def evening_of(now: datetime) -> date:
    """The trading day whose evening ``now`` is in: a decision retried after midnight (behind the nightly price
    job) still belongs to the evening before."""
    local = now.astimezone(NORDIC_TZ)
    return local.date() - timedelta(days=1) if local.time() < EVENING_ENDS else local.date()


def next_evening(now: datetime) -> datetime | None:
    """When the account next decides: the evening of the next day either market trades."""
    for ahead in range(15):
        day = now.astimezone(NORDIC_TZ).date() + timedelta(days=ahead)
        evening = datetime.combine(day, EVENING, timezone.utc)
        if evening > now and any(trading_hours(country, day) for country in MARKETS):
            return evening
    return None


def next_opening(country: str, after: date) -> datetime | None:
    """When an order decided on the evening of ``after`` meets the market: its next opening."""
    days = market_days(country, after, after + timedelta(days=14))
    return trading_hours(country, days[0])[0] if days else None


def costs(value_nok: float, currency: str | None) -> tuple[float, float]:
    """Courtage and the currency exchange's cost of one trade, in NOK."""
    exchange = FX_SPREAD * value_nok if currency not in (None, "NOK") else 0.0
    return max(COURTAGE_MIN, COURTAGE * value_nok), exchange


def buy_room(currency: str | None) -> float:
    """What a buy costs per NOK of shares, above the minimum courtage: so the fees fit in the money set aside."""
    return 1 + COURTAGE + (FX_SPREAD if currency not in (None, "NOK") else 0.0)


# The account, worked out from the orders and the prices

@dataclass
class Lot:
    order: dict[str, Any]
    shares: int
    cost: float  # NOK, including courtage and currency exchange
    opened_on: date


def account(store: Store, now: datetime | None = None, version: Version | None = None) -> dict[str, Any]:
    """Every order filled at its opening price in turn, dividends credited, and the value at each day's close; for
    ``version``, or the one deciding on the evening of ``now``. A version the next one has taken over from ends at
    the close of its last trading day before that."""
    tonight = evening_of(now or utcnow())
    version = version or version_on(tonight)
    later = _next(version)
    ends = later.first_evening if later is not None and later.first_evening <= tonight else None
    orders = _orders(store, version.name)
    if not orders:
        return _summary(version, START, {}, [], [], [], [], [], [], _closes({}), {}, [])
    since = min(o["decided_on"] for o in orders)
    stocks = {o["instrument_id"]: o for o in orders}
    splits = _splits(store, stocks, since)
    prices = _prices(store, stocks, since, splits=splits)
    if ends is not None:
        prices = {i: {d: p for d, p in series.items() if d < ends} for i, series in prices.items()}
    close = _closes(prices, splits)
    latest = max((d for series in prices.values() for d in series), default=since)
    fx = _fx(store)
    dividends = _dividends(store, stocks, since, splits=splits)
    # A day's splits before its dividends: a dividend with the split's ex-date is paid on the new shares (Yahoo's
    # amount for it is on their basis, ``_dividends``).
    actions = sorted([*((s.ex_date, 0, i, s) for i, events in splits.items() for s in events),
                      *((ex_date, 1, i, (amount, currency)) for ex_date, i, amount, currency in dividends)],
                     key=lambda a: a[:2])

    by_day: dict[date, list[dict[str, Any]]] = defaultdict(list)
    pending, lapsed = [], []
    for o in orders:
        traded = sorted(d for d in prices.get(o["instrument_id"], {}) if d > o["decided_on"])
        window = market_days(o["country"], o["decided_on"], latest)[:ORDER_DAYS]
        if traded and (len(window) < ORDER_DAYS or traded[0] <= window[-1]):
            by_day[traded[0]].append(o)
        elif len(window) == ORDER_DAYS:
            lapsed.append({**o, "status": f"Bortfalt: aksjen ble ikke handlet på {ORDER_DAYS} handelsdager"})
        else:
            pending.append(o)

    cash, holdings, trades, received, adjusted, history = START, {}, [], [], [], []
    paid_through: date = since
    yardstick = _Yardstick(_indexes(store), fx, since)
    for day in sorted({d for series in prices.values() for d in series if d > since}):
        for ex_date, kind, instrument_id, event in actions:
            lot = holdings.get(instrument_id)
            if not paid_through < ex_date <= day or lot is None:
                continue
            if kind == 0:  # a split
                unit = close(instrument_id, ex_date) * (_rate(fx, lot.order["currency"], ex_date) or 0.0)
                adjusted.append(_split(lot, event, ex_date, unit))
                cash += adjusted[-1]["nok"]
                if lot.shares == 0:  # a reverse split left less than a share: all of it paid out
                    del holdings[instrument_id]
                continue
            amount, currency = event
            gross = lot.shares * amount * (_rate(fx, currency, day) or 0.0)
            tax = gross * SE_DIVIDEND_TAX if lot.order["country"] == "SE" else 0.0
            cash += gross - tax
            received.append({"day": ex_date, "instrument_id": instrument_id, "name": lot.order["name"],
                             "symbol": lot.order["symbol"], "shares": lot.shares, "per_share": amount,
                             "currency": currency, "nok": gross - tax, "tax": tax})
        paid_through = day
        for o in sorted(by_day.get(day, []), key=_turn):
            opening, closing = prices[o["instrument_id"]][day]
            price = opening or closing
            rate = _rate(fx, o["currency"], day)
            if rate is None:
                lapsed.append({**o, "status": f"Ikke utført: mangler valutakurs for {o['currency']}"})
                continue
            planned = _planned(o, splits.get(o["instrument_id"]), day)
            if o["side"] == "sell":
                lot = holdings.pop(o["instrument_id"], None)
                if lot is None:
                    lapsed.append({**o, "status": "Ikke solgt: aksjen var ikke i beholdningen"})
                    continue
                value = lot.shares * price * rate
                courtage, exchange = costs(value, o["currency"])
                cash += value - courtage - exchange
                yardstick.sold(o["country"], yardstick.held_value(lot, close, day))
                trades.append(_trade(o, day, lot.shares, price, rate, value, courtage, exchange, opening is None,
                                     result=value - courtage - exchange - lot.cost, lot=lot, planned=planned))
            elif o["instrument_id"] in holdings:
                lapsed.append({**o, "status": "Ikke kjøpt: aksjen var allerede i beholdningen"})
            else:
                shares = _affordable(planned, price * rate, o["currency"], cash)
                if shares == 0:
                    lapsed.append({**o, "status": "Ikke kjøpt: ikke nok penger"})
                    continue
                if shares < CUT_KEEPS * planned and shares * price * rate < version.policy["min_position"]:
                    smallest = f"{version.policy['min_position']:,.0f}".replace(",", " ")
                    lapsed.append({**o, "status": f"Ikke kjøpt: pengene som var igjen ved åpningen, ga en posisjon "
                                                  f"under {smallest} NOK"})
                    continue
                value = shares * price * rate
                courtage, exchange = costs(value, o["currency"])
                cash -= value + courtage + exchange
                yardstick.bought(o["country"], value + courtage + exchange)
                holdings[o["instrument_id"]] = Lot(o, shares, value + courtage + exchange, day)
                trades.append(_trade(o, day, shares, price, rate, value, courtage, exchange, opening is None,
                                     planned=planned))
        worth = sum(lot.shares * close(i, day) * (_rate(fx, lot.order["currency"], day) or 0.0)
                    for i, lot in holdings.items())
        history.append((day, cash + worth, cash))
        yardstick.close(day, holdings, close, cash + worth)
    return _summary(version, cash, holdings, trades, received, history, pending, lapsed, orders, close, fx,
                    yardstick.history, adjusted)


def _split(lot: Lot, split: Split, day: date, unit: float) -> dict[str, Any]:
    """Applies ``split`` to ``lot`` on its ex-date ``day``: numerator / denominator shares for each, at the same cost.
    Nordnet holds whole shares, so a fraction left over is paid out in cash at ``unit`` (NOK per new share: the
    ex-date's closing price) and takes its part of the cost with it. Returns what happened, for the record."""
    before, exact = lot.shares, lot.shares * split.ratio
    whole = math.floor(exact + 1e-9)
    fraction = exact - whole if exact - whole > 1e-9 else 0.0
    if fraction:
        lot.cost *= whole / exact
    lot.shares = whole
    o = lot.order
    return {"day": day, "instrument_id": o["instrument_id"], "name": o["name"], "symbol": o["symbol"],
            "ratio": split.ratio, "shares_before": before, "shares": whole, "fraction": fraction,
            "nok": fraction * unit}


def _planned(o: dict[str, Any], splits: list[Split] | None, day: date) -> int:
    """The shares an order planned, on the basis of ``day``, when it fills: one decided before a split's ex-date
    and filled on or after it planned its shares at the price before the split."""
    if not splits:
        return o["shares"]
    ratio = split_factor(splits, o["decided_on"], day)
    return o["shares"] if ratio == 1.0 else math.floor(o["shares"] * ratio + 1e-9)


def _turn(o: dict[str, Any]) -> tuple:
    """The order a day's orders fill in. Sales first, so their money is there for the day's purchases (Nordnet
    lends against unsettled sales). Then the short-term buys, near the smallest position, so if higher opening
    prices leave too little for all, a long-term buy, about twice their size, is the one cut."""
    return o["side"] != "sell", o["sleeve"] != "short", o["decided_at"], o["id"]


def _summary(version: Version, cash: float, holdings: dict[int, Lot], trades: list, received: list, history: list,
             pending: list, lapsed: list, orders: list, close: Callable[..., float], fx: dict,
             yardstick: list[tuple[date, float]], adjusted: list | None = None) -> dict[str, Any]:
    latest = history[-1][0] if history else None
    positions = []
    for instrument_id, lot in holdings.items():
        o = lot.order
        price = close(instrument_id, latest) if latest else None
        rate = _rate(fx, o["currency"], latest) if latest else None
        value = lot.shares * price * rate if price and rate else 0.0
        held = 1 + len(market_days(o["country"], lot.opened_on, latest)) if latest else 0  # the buying day is day 1
        positions.append({**o, "shares": lot.shares, "cost": lot.cost, "opened_on": lot.opened_on, "price": price,
                          "rate": rate, "value": value, "result": value - lot.cost,
                          "result_pct": value / lot.cost - 1 if lot.cost else None, "held_days": held})
    worth = sum(p["value"] for p in positions)
    equity = cash + worth
    sales = [t for t in trades if t["side"] == "sell"]
    return {
        "account": version.name, "version": version, "start": START, "cash": cash, "positions_value": worth,
        "equity": equity,
        "result": equity / START - 1, "valued_on": latest,
        "positions": sorted(positions, key=lambda p: (p["sleeve"] != "long", -p["value"])),
        "trades": trades, "dividends": received, "splits": adjusted or [], "pending": pending, "lapsed": lapsed,
        "orders": orders,
        "history": history,
        "courtage": sum(t["courtage"] for t in trades), "exchange": sum(t["exchange"] for t in trades),
        "dividends_nok": sum(d["nok"] for d in received),
        "sales": len(sales), "won": sum(t["result"] > 0 for t in sales),
        "started_on": min((o["decided_on"] for o in orders), default=None),
        "yardstick": _versus(yardstick, history),
    }


def _versus(yardstick: list[tuple[date, float]], history: list, until: date | None = None) -> dict[str, Any] | None:
    """The yardstick at its latest day (up to ``until``), and the account against it on that day."""
    yardstick = [(d, v) for d, v in yardstick if until is None or d <= until]
    if not yardstick:
        return None
    day, value = yardstick[-1]
    equity = next(e for d, e, _ in history if d == day)
    return {"valued_on": day, "equity": value, "result": value / START - 1, "account_result": equity / START - 1,
            "excess": (equity - value) / START, "history": yardstick}


class _Yardstick:
    """The same money in the indexes (``INDEXES``), at the same times as the account: what it held at a close earns
    its market's index from that close, what it bought at an opening from that opening, and what it sold at an
    opening the index's move up to it. Each market in its own index, in NOK; cash earns nothing, as in the account.
    A trading day with a market's index missing is left out, its trades counted as made at the last close: the next
    day measures every market from that last valued close, so neither market's move on the left-out day is lost.
    Before the first close the last close is the evening of the account's first decision (``since``), so a left-out
    first day of trading loses neither market's move either."""

    def __init__(self, indexes: dict[str, dict[date, tuple[float | None, float]]],
                 fx: dict[str, list[tuple[date, float]]], since: date):
        self.indexes, self.fx = indexes, fx
        self.value, self.equity = START, START  # the yardstick, and the account, at the last close
        self.exposure: dict[str, float] = {}  # NOK per market at the last close
        self.sales: dict[str, float] = defaultdict(float)  # today's sales, at the last close's value
        self.purchases: dict[str, float] = defaultdict(float)  # today's purchases, NOK spent
        self.last = since  # the last close: the first decision's evening until a day is valued
        self.history: list[tuple[date, float]] = []

    def held_value(self, lot: Lot, close: Callable[..., float], day: date) -> float:
        """What ``lot``, sold on ``day``, was worth at the last close: its last closing price on ``day``'s basis, so a
        split in between does not move it."""
        return lot.shares * close(lot.order["instrument_id"], self.last, day) * (
            _rate(self.fx, lot.order["currency"], self.last) or 0.0)

    def sold(self, country: str, value: float) -> None:
        self.sales[country] += value

    def bought(self, country: str, spent: float) -> None:
        self.purchases[country] += spent

    def close(self, day: date, holdings: dict[int, Lot], close: Callable[..., float], equity: float) -> None:
        moves = {c: self._moves(c, day) for c in {*self.exposure, *self.purchases} if c in INDEXES}
        if not self.indexes or any(m is None for m in moves.values()):
            # Left out: the yardstick keeps its last close's split, with the day's trades in it, until the next
            # day its indexes have prices.
            for country, spent in self.purchases.items():
                self.exposure[country] = self.exposure.get(country, 0.0) + spent
            for country, value in self.sales.items():
                self.exposure[country] = self.exposure.get(country, 0.0) - value
            self.sales, self.purchases = defaultdict(float), defaultdict(float)
            return
        gain = 0.0
        for country, (since_close, to_open, from_open) in moves.items():
            held = self.exposure.get(country, 0.0) - self.sales[country]
            gain += held * since_close + self.sales[country] * to_open + self.purchases[country] * from_open
        self.value *= 1 + gain / self.equity
        self.history.append((day, self.value))
        exposure: dict[str, float] = defaultdict(float)
        for i, lot in holdings.items():
            exposure[lot.order["country"]] += lot.shares * close(i, day) * (
                _rate(self.fx, lot.order["currency"], day) or 0.0)
        self.exposure, self.equity, self.last = dict(exposure), equity, day
        self.sales, self.purchases = defaultdict(float), defaultdict(float)

    def _moves(self, country: str, day: date) -> tuple[float, float, float] | None:
        """The index's move in NOK from the last close to today's close, to today's opening, and from the opening
        to the close; nothing moved on a day its market was shut; None if a trading day's index is missing. The last
        close is the one the yardstick was last valued at, not the index's own previous bar: after a day left out
        for the other market's missing index, that bar would leave out this market's move on the day."""
        series = self.indexes.get(country, {})
        today = series.get(day)
        if today is None:
            return (0.0, 0.0, 0.0) if trading_hours(country, day) is None else None
        currency = "SEK" if country == "SE" else "NOK"
        rate = 1.0 if currency == "NOK" else _rate(self.fx, currency, day)
        before = [d for d in series if d < day]
        if rate is None or not before:
            return None
        # The index's level at the last valued close (before the first, the first decision's evening), with the rate
        # of its day; for an index whose history starts after it, its previous bar.
        valued = [d for d in before if d <= self.last]
        then = max(valued or before)
        then_rate = 1.0 if currency == "NOK" else _rate(self.fx, currency, then)
        if then_rate is None:
            return None
        base = series[then][1] * then_rate
        opening = today[0] or series[max(before)][1]  # no opening price: as if it opened where it last closed
        return today[1] * rate / base - 1, opening * rate / base - 1, today[1] / opening - 1


def _indexes(store: Store) -> dict[str, dict[date, tuple[float | None, float]]]:
    """(opening, closing) level per trading day of each market's index. Yahoo sometimes answers for an index from
    another feed that stamps today's bar at the time of the last trade; such a row keeps a level from mid-session
    that no later fetch overwrites. So of a day's rows the one seen last wins: the bar every fetch refreshes."""
    bars = store.table("price_bars")
    out: dict[str, dict[date, tuple[float | None, float]]] = {}
    for country, symbol in INDEXES.items():
        rows = store.query(select(bars.c.ts, bars.c.open, bars.c.close)
                           .where(bars.c.symbol == symbol, bars.c.interval == "1d", bars.c.close > 0)
                           .order_by(bars.c.last_seen_at, bars.c.ts))
        series = {datetime.fromtimestamp(r["ts"], NORDIC_TZ).date(): (r["open"] or None, r["close"]) for r in rows}
        if series:
            out[country] = series
    return out


def _trade(o: dict[str, Any], day: date, shares: int, price: float, rate: float, value: float, courtage: float,
           exchange: float, at_close: bool, *, result: float | None = None, lot: Lot | None = None,
           planned: int | None = None) -> dict[str, Any]:
    total = value - courtage - exchange if o["side"] == "sell" else -(value + courtage + exchange)
    opens = MARKETS[o["country"]].opens if o["country"] in MARKETS else time(9, 0)
    return {"order_id": o["id"], "day": day, "at": datetime.combine(day, opens, NORDIC_TZ), "side": o["side"],
            "planned": o["shares"] if planned is None else planned,  # after a split since the evening, converted
            "sleeve": o["sleeve"], "instrument_id": o["instrument_id"], "symbol": o["symbol"], "name": o["name"],
            "country": o["country"], "currency": o["currency"], "shares": shares, "price": price, "fx_rate": rate,
            "value": value, "courtage": courtage, "exchange": exchange, "cash": total, "reason": o["reason"],
            "signal_type": o["signal_type"], "at_close": at_close, "result": result,
            "bought_on": lot.opened_on if lot else None, "cost": lot.cost if lot else None,
            "result_pct": result / lot.cost if lot and lot.cost and result is not None else None}


def _affordable(shares: int, unit: float, currency: str | None, cash: float) -> int:
    """As many of ``shares`` as the cash pays for, fees included."""
    def total(n: int) -> float:
        value = n * unit
        return value + sum(costs(value, currency))
    if unit <= 0:
        return 0
    n = min(shares, math.floor(cash / (unit * buy_room(currency))))
    while n > 0 and total(n) > cash + 1e-9:  # the minimum courtage can make the estimate too high
        n -= 1
    return max(n, 0)


def _closes(prices: dict[int, dict[date, tuple]],
            splits: dict[int, list[Split]] | None = None) -> Callable[..., float]:
    """A stock's latest closing price on or before a day: one that did not trade kept its price. It is on the basis of
    ``basis`` (that day by default): a split after the price's day, up to ``basis``, divides it by its ratio, and
    one after ``basis``, up to the price's day, multiplies it."""
    index = {i: (sorted(series), [series[d][1] for d in sorted(series)]) for i, series in prices.items()}
    splits = splits or {}

    def close(instrument_id: int, day: date, basis: date | None = None) -> float:
        days, values = index.get(instrument_id, ([], []))
        k = bisect_right(days, day)
        if not k:
            return 0.0
        events = splits.get(instrument_id)
        return values[k - 1] / split_factor(events, days[k - 1], basis or day) if events else values[k - 1]
    return close


def _rate(fx: dict[str, list[tuple[date, float]]], currency: str | None, day: date) -> float | None:
    """NOK per unit of ``currency`` at the latest daily close on or before ``day`` (the first one, before that)."""
    if currency in (None, "NOK"):
        return 1.0
    series = fx.get(currency) or []
    i = bisect_right(series, (day, math.inf))
    return series[i - 1][1] if i else (series[0][1] if series else None)


# Reading the stored data

def _orders(store: Store, name: str) -> list[dict[str, Any]]:
    t = store.table("paper_orders")
    return [{**r, "decided_at": _utc(r["decided_at"])}
            for r in store.query(select(t).where(t.c.account == name).order_by(t.c.decided_at, t.c.id))]


def finished(store: Store, now: datetime | None = None) -> list[dict[str, Any]]:
    """The versions before the current one, each at the close of its last trading day: value, and the yardstick."""
    now = now or utcnow()
    current = version_on(evening_of(now))
    out = []
    for version in VERSIONS:
        later = _next(version)
        if version is current or later is None or later.first_evening > current.first_evening:
            continue
        state = account(store, now, version)  # it ends at the close before the next version's first evening
        if not state["history"]:
            continue
        day, equity, _ = state["history"][-1]
        out.append({"name": version.name, "about": version.about, "first_evening": version.first_evening,
                    "until": day, "equity": equity, "result": equity / START - 1,
                    "yardstick": _versus((state["yardstick"] or {}).get("history", []), state["history"], day)})
    return out


def _prices(store: Store, stocks: dict[int, dict[str, Any]], since: date, until: date | None = None, *,
            splits: dict[int, list[Split]] | None = None) -> dict[int, dict[date, tuple]]:
    """(opening, closing) price per stock and trading day, as traded that day: Nordnet's snapshots after the close,
    as the advisor uses, with Yahoo's daily bars for days without one (a missed evening) and for a missing opening
    price. Yahoo's are adjusted for the splits it knew of when they were fetched, and are turned back
    (``splits.yahoo_factor``; the stocks' ``splits`` since ``since``, read if not given). From ``since``, and up to
    about ``until`` if given (a day or two more may come along)."""
    splits = _splits(store, stocks, since) if splits is None else splits
    out: dict[int, dict[date, tuple]] = defaultdict(dict)
    t = store.table("nordnet_observations")
    start = datetime.combine(since, time(0), NORDIC_TZ)
    end = datetime.combine(until + timedelta(days=2), time(0), NORDIC_TZ) if until else None
    snapshots = [t.c.instrument_id.in_(list(stocks)), t.c.observed_at >= start, t.c.last > 0]
    if end is not None:  # a day's snapshot can be taken after midnight
        snapshots.append(t.c.observed_at < end)
    for r in store.query(select(t.c.instrument_id, t.c.observed_at, t.c.tick_at, t.c.open, t.c.last)
                         .where(*snapshots).order_by(t.c.observed_at)):
        day = trading_day(r["tick_at"], r["observed_at"])
        observed = _utc(r["observed_at"]).astimezone(NORDIC_TZ)
        if observed.date() > day or observed.time() >= AFTER_CLOSE:
            out[r["instrument_id"]][day] = (r["open"] or None, r["last"])
    symbols = {yahoo_symbol(s["symbol"], s["country"]): i for i, s in stocks.items()
               if s["symbol"] and s["country"] in EXCHANGE_SUFFIX}
    bars = store.table("price_bars")
    daily = [bars.c.symbol.in_(list(symbols)), bars.c.interval == "1d", bars.c.ts >= int(start.timestamp())]
    if end is not None:
        daily.append(bars.c.ts < int(end.timestamp()))
    yahoo: dict[tuple[int, date], tuple] = {}
    for r in store.query(select(bars.c.symbol, bars.c.ts, bars.c.open, bars.c.close, bars.c.last_seen_at)
                         .where(*daily).order_by(bars.c.last_seen_at, bars.c.ts)):  # of a day's rows, the one seen last
        if r["close"]:
            instrument_id, day = symbols[r["symbol"]], datetime.fromtimestamp(r["ts"], NORDIC_TZ).date()
            raw = yahoo_factor(splits.get(instrument_id, ()), day, r["last_seen_at"])
            yahoo[instrument_id, day] = ((r["open"], r["close"]) if raw == 1.0
                                         else (r["open"] and r["open"] * raw, r["close"] * raw))
    for (instrument_id, day), (opening, closing) in yahoo.items():
        seen = out[instrument_id].get(day)
        if seen is None:
            out[instrument_id][day] = (opening or None, closing)
        elif seen[0] is None and opening:
            out[instrument_id][day] = (opening, seen[1])
    return out


def _fx(store: Store) -> dict[str, list[tuple[date, float]]]:
    """NOK per unit, one rate a day: the rate an evening's decision saw (``paper_days.fx``), or else Yahoo's daily
    bar stamped last that day."""
    bars, d = store.table("price_bars"), store.table("paper_days")
    evenings: dict[date, dict[str, float]] = {}
    for r in store.query(select(d.c.decided_on, d.c.fx).where(d.c.fx.is_not(None)).order_by(d.c.decided_at)):
        evenings[r["decided_on"]] = r["fx"]
    out = {}
    for currency, symbol in FX_PAIRS.items():
        rows = store.query(select(bars.c.ts, bars.c.close).where(bars.c.symbol == symbol, bars.c.interval == "1d")
                           .order_by(bars.c.ts))
        # Yahoo stamps currency bars at midnight in London, which is the right day in Norwegian time too.
        by_day = {datetime.fromtimestamp(r["ts"], NORDIC_TZ).date(): r["close"] for r in rows if r["close"]}
        by_day.update({day: rates[currency] for day, rates in evenings.items() if (rates or {}).get(currency)})
        out[currency] = sorted(by_day.items())
    return out


SAME_DIVIDEND = timedelta(days=10)  # a dividend Yahoo re-dates is stored again under its new date


def _dividends(store: Store, stocks: dict[int, dict[str, Any]], since: date, *,
               splits: dict[int, list[Split]] | None = None) -> list[tuple[date, int, float, str]]:
    """The stocks' dividends since ``since``, per share as traded on the ex-date: Yahoo adjusts an amount for a later
    split once it knows of it, as it does its prices (``_prices``). An event Yahoo moved to another date is stored
    twice: of two within ``SAME_DIVIDEND`` of each other with about the same amount, the one seen last counts."""
    symbols = {yahoo_symbol(s["symbol"], s["country"]): (i, s["currency"]) for i, s in stocks.items()
               if s["symbol"] and s["country"] in EXCHANGE_SUFFIX}
    splits = _splits(store, stocks, since) if splits is None else splits
    d = store.table("dividends")
    rows = [{**r, "amount": r["amount"] * yahoo_factor(splits.get(symbols[r["symbol"]][0], ()), r["ex_date"],
                                                       r["last_seen_at"])}
            for r in store.query(select(d.c.symbol, d.c.ex_date, d.c.amount, d.c.currency, d.c.last_seen_at)
                                 .where(d.c.symbol.in_(list(symbols)), d.c.ex_date > since, d.c.amount > 0)
                                 .order_by(d.c.last_seen_at.desc(), d.c.ts.desc()))]
    kept: list[dict[str, Any]] = []
    for r in rows:
        if not any(k["symbol"] == r["symbol"] and abs(k["ex_date"] - r["ex_date"]) <= SAME_DIVIDEND
                   and abs(k["amount"] - r["amount"]) <= 0.1 * max(k["amount"], r["amount"]) for k in kept):
            kept.append(r)
    return sorted((r["ex_date"], symbols[r["symbol"]][0], r["amount"], r["currency"] or symbols[r["symbol"]][1])
                  for r in kept)


def _splits(store: Store, stocks: dict[int, dict[str, Any]], since: date) -> dict[int, list[Split]]:
    """The stocks' splits with an ex-date after ``since``, oldest first (``splits.load_splits``)."""
    return load_splits(store, {yahoo_symbol(s["symbol"], s["country"]): i for i, s in stocks.items()
                               if s["symbol"] and s["country"] in EXCHANGE_SUFFIX}, since)


# The evening's decisions

@dataclass
class Pick:
    """A stock as the advisor saw it tonight."""
    instrument_id: int
    symbol: str
    name: str
    country: str
    currency: str | None
    price: float | None  # tonight's closing price, in the stock's currency
    fx: float | None  # NOK per unit of that currency
    eligible: bool = True
    rank: int | None = None
    score: float | None = None
    exclusion: str | None = None
    signal_type: str | None = None
    reason: str | None = None
    sector: str | None = None  # Yahoo's, for the cap on one sector


@dataclass
class Scan:
    recommendation_id: int | None
    picks: list[Pick]  # every stock considered: the long-term ranking (rebalance evenings only)
    signals: list[Pick]  # short-term buy candidates, best first


Scanner = Callable[[Store, Policy, bool], Scan]


def scan(store: Store, policy: Policy, rebalance: bool) -> Scan:
    """What the advisor says tonight. On a rebalance evening it is a whole recommendation, logged like any other,
    so the track record measures it; on the others only the short-term signals are worked out, and not stored."""
    if not rebalance:
        asof = utcnow()
        stocks = build_features(store, asof, policy.countries)
        scored = score_stocks(stocks, load_fx(store, asof), target_position=policy.target_position,
                              ask_only=policy.ask_only)
        signals, _ = short_sleeve(scored, policy)
        return Scan(None, [], [Pick(s.stock.instrument_id, s.stock.symbol, s.stock.name, s.stock.country,
                                    s.stock.currency, s.stock.price, s.scored.fx, score=s.scored.score,
                                    rank=s.scored.rank, signal_type=s.signal, reason=s.description,
                                    sector=s.stock.features.get("sector"))
                               for s in signals if s.direction > 0])
    rec_id = recommend.create(store, policy, origin=ORIGIN)
    recommend.run(store, rec_id)
    rec = store.get("recommendations", id=rec_id)
    if rec["status"] != "done":
        raise RuntimeError(f"anbefaling {rec_id} feilet: {rec['error']}")
    s, sig = store.table("scores"), store.table("short_signals")
    picks = {r["instrument_id"]: Pick(r["instrument_id"], r["symbol"], r["name"], r["country"], r["currency"],
                                      r["ref_price"], r["fx_rate"], bool(r["eligible"]), r["rank"], r["score"],
                                      r["exclusion"], sector=(r["features"] or {}).get("sector"))
             for r in store.query(select(s).where(s.c.recommendation_id == rec_id))}
    signals = [replace(picks[r["instrument_id"]], signal_type=r["signal_type"], reason=r["description"])
               for r in store.query(select(sig).where(sig.c.recommendation_id == rec_id, sig.c.direction > 0))
               if r["instrument_id"] in picks]
    # As the advisor ranks them: new buyback programmes first, then the long-term score.
    signals.sort(key=lambda p: (p.signal_type != "buyback_start", -(p.score or 0)))
    return Scan(rec_id, list(picks.values()), signals)


def decide(store: Store, now: datetime | None = None, *, scanner: Scanner = scan) -> dict[str, Any]:
    """The evening's orders, for the next opening. Returns what happened; "ok" is False if it should be tried
    again later (tonight's closing prices are not in yet)."""
    now = now or utcnow()
    today = evening_of(now)
    version = version_on(today)
    if store.get("paper_days", account=version.name, decided_on=today):
        return {"ok": True, "note": "Allerede bestemt i kveld"}
    if not any(trading_hours(country, today) for country in MARKETS):
        return {"ok": True, "note": "Børsene var stengt i dag"}
    if not _closed_today(store, today):
        return {"ok": False, "note": "Mangler sluttkurser fra i dag"}
    state = account(store, now, version)
    rebalance = _rebalance_due(store, today, version)
    policy = Policy(account_value=state["equity"], **version.policy)
    tonight = scanner(store, policy, rebalance)
    later = _next(version)
    # A short-term trade needs SHORT_HOLD trading days and an evening after to sell, so near the end its signals are
    # only followed on paper.
    left = _days_left(version, today)
    orders, notes = _plan(state, policy, tonight, rebalance, version.hold_rank,
                          short_ends=left is not None and left <= SHORT_HOLD)
    if left == 0:
        # Its orders would fill after the next version took over, when this account no longer counts.
        orders, notes = [], [f"Siste kveld for {version.name}: {later.name} tar over fra neste handelsdag, så "
                                 f"ingen ordrer ble lagt inn. Signalene er ført opp på papiret."]
    if rebalance and tonight.recommendation_id is not None:
        notes = notes + _coverage_notes(store, version, today, rec_id=tonight.recommendation_id)
    _save(store, version, today, now, rebalance, tonight, state, orders, notes)
    return {"ok": True, "account": version.name, "rebalance": rebalance, "orders": len(orders),
            "recommendation_id": tonight.recommendation_id, "notes": notes}


def preview(store: Store, now: datetime | None = None, version: Version | None = None) -> dict[str, Any]:
    """The rebalance the account (``version``, or the one deciding tonight) would make if it decided now: the
    advisor's ranking as of now, planned by the same code as ``decide``, with the theme notes such an evening gets.
    It reads only: no recommendation, order or evening is stored, so it can be looked at any time before a quarterly
    decision (``/api/coverage``)."""
    now = now or utcnow()
    today = evening_of(now)
    version = version or version_on(today)
    state = account(store, now, version)
    policy = Policy(account_value=state["equity"], **version.policy)
    # Scored as recommend.run scores it for scan(), and read as scan() reads the stored lines back.
    scored = score_stocks(build_features(store, now, policy.countries), load_fx(store, now),
                          target_position=policy.target_position, ask_only=policy.ask_only)
    picks = {s.stock.instrument_id: _pick(s) for s in scored}
    signals, _ = short_sleeve(scored, policy)
    candidates = sorted((replace(picks[s.stock.instrument_id], signal_type=s.signal, reason=s.description)
                         for s in signals if s.direction > 0),
                        key=lambda p: (p.signal_type != "buyback_start", -(p.score or 0)))
    left = _days_left(version, today)
    orders, notes = _plan(state, policy, Scan(None, list(picks.values()), candidates), True, version.hold_rank,
                          short_ends=left is not None and left <= SHORT_HOLD)
    if left == 0:  # as in decide: orders would fill after the next version took over
        orders = []
    covered = coverage.describe(scored, coverage.history(store, scored, now))
    last = _last_rebalance(store, version, today)
    selling = {o["instrument_id"] for o in orders if o["side"] == "sell"}
    return {
        "account": version.name, "asof": now, "rebalance_due_tonight": _rebalance_due(store, today, version),
        "equity": state["equity"], "positions": policy.position_count, "target_position": policy.target_position,
        "countries": list(policy.countries), "ask_only": policy.ask_only,
        "coverage": covered,
        "last_rebalance": None if last is None else {
            **last, "coverage": coverage.stored(store, last["recommendation_id"])},
        "notes": _coverage_notes(store, version, today, current=covered),
        "orders": [{k: o[k] for k in ("side", "sleeve", "symbol", "name", "country", "shares", "rank", "score",
                                      "reason")} for o in orders],
        "plan_notes": notes,
        "holdings": [{"symbol": p["symbol"], "name": p["name"],
                      "rank": picks[p["instrument_id"]].rank if p["instrument_id"] in picks else None,
                      "sold": p["instrument_id"] in selling}
                     for p in state["positions"] if p["sleeve"] == "long"],
    }


def _pick(item: Scored) -> Pick:
    """A scored stock as ``scan`` reads it back from the stored recommendation."""
    s = item.stock
    return Pick(s.instrument_id, s.symbol, s.name, s.country, s.currency, s.price, item.fx, item.eligible, item.rank,
                item.score, item.exclusion, sector=s.features.get("sector"))


def _days_left(version: Version, today: date) -> int | None:
    """The trading days left before the next version takes over, or None if none is planned."""
    later = _next(version)
    return None if later is None else max(len(market_days(c, today, later.first_evening - timedelta(days=1)))
                                          for c in MARKETS)


def _coverage_notes(store: Store, version: Version, today: date, *, rec_id: int | None = None,
                    current: coverage.Coverage | None = None) -> list[str]:
    """A rebalance evening's notes on the themes: which counted in each country (recommendation ``rec_id``'s, or
    ``current``), and what changed since the account's last rebalance, so the record can be split where the data,
    not the stocks, moved the ranking (low volatility in Sweden, between 2 Nov 2026 and January 2027). A note must
    never stop the evening's orders: if it fails, it is left out and the error logged."""
    try:
        current = current if current is not None else coverage.stored(store, rec_id)
        if not current:
            return []
        notes = [coverage.summary_note(current)]
        last = _last_rebalance(store, version, today)
        if last is not None:
            change = coverage.change_note(coverage.stored(store, last["recommendation_id"]), current,
                                          last["decided_on"], last["recommendation_id"])
            if change:
                notes.append(change)
        return notes
    except Exception:
        log.exception("the theme notes for %s on %s failed", version.name, today)
        return []


def _last_rebalance(store: Store, version: Version, before: date) -> dict[str, Any] | None:
    """The account's latest rebalance evening before ``before`` with a recommendation, or None."""
    d = store.table("paper_days")
    rows = store.query(select(d.c.decided_on, d.c.recommendation_id)
                       .where(d.c.account == version.name, d.c.rebalance.is_(True), d.c.decided_on < before,
                              d.c.recommendation_id.is_not(None))
                       .order_by(d.c.decided_on.desc()).limit(1))
    return dict(rows[0]) if rows else None


def _plan(state: dict[str, Any], policy: Policy, tonight: Scan, rebalance: bool,
          hold_rank: int = VERSIONS[0].hold_rank, short_ends: bool = False) -> tuple[list[dict[str, Any]], list[str]]:
    # Orders still waiting for their opening (a market holiday, a stock that did not trade) are counted as done:
    # their sales are not ordered again, their money is spoken for, and their short-term buys take their slots.
    selling_already = {o["instrument_id"] for o in state["pending"] if o["side"] == "sell"}
    held = {p["instrument_id"]: p for p in state["positions"] if p["instrument_id"] not in selling_already}
    taken = set(held) | {o["instrument_id"] for o in state["pending"]}
    orders: list[dict[str, Any]] = []
    notes: list[str] = []
    cash, pending_short, pending_long, short_spoken_for = state["cash"], 0, 0, 0.0
    for o in state["pending"]:
        value = o["shares"] * (o["ref_price"] or 0) * (o["fx_rate"] or 0)
        if o["side"] == "sell":
            cash += value - sum(costs(value, o["currency"]))
            continue
        cash -= value * buy_room(o["currency"])
        if o["sleeve"] == "short":
            pending_short, short_spoken_for = pending_short + 1, short_spoken_for + value * buy_room(o["currency"])
        else:
            pending_long += 1

    def sell(position: dict[str, Any], reason: str, pick: Pick | None = None) -> None:
        nonlocal cash
        value = position["value"]
        cash += value - sum(costs(value, position["currency"]))
        orders.append({**{k: position[k] for k in ("instrument_id", "symbol", "name", "country", "currency")},
                       "side": "sell", "shares": position["shares"], "sleeve": position["sleeve"], "reason": reason,
                       "rank": pick.rank if pick else None, "score": pick.score if pick else None,
                       "ref_price": position["price"], "fx_rate": position["rate"],
                       "signal_type": position["signal_type"]})

    def buy(pick: Pick, sleeve: str, amount: float, reason: str) -> bool:
        nonlocal cash
        unit, room = (pick.price or 0) * (pick.fx or 0), buy_room(pick.currency)
        if cash < min(amount, policy.min_position):  # too little left for a position of the smallest size
            return False
        shares = math.floor(min(amount, cash) / (unit * room)) if unit > 0 else 0
        if shares == 0:
            return False
        cash -= shares * unit * room
        orders.append({"instrument_id": pick.instrument_id, "symbol": pick.symbol, "name": pick.name,
                       "country": pick.country, "currency": pick.currency, "side": "buy", "shares": shares,
                       "sleeve": sleeve, "reason": reason, "rank": pick.rank, "score": pick.score,
                       "ref_price": pick.price, "fx_rate": pick.fx, "signal_type": pick.signal_type})
        taken.add(pick.instrument_id)
        return True

    short_held = [p for p in held.values() if p["sleeve"] == "short"]
    for p in short_held:
        if p["held_days"] >= SHORT_HOLD:
            sell(p, f"Holdt i {SHORT_HOLD} handelsdager")
    selling = {o["instrument_id"] for o in orders}
    short_kept = [p for p in short_held if p["instrument_id"] not in selling]

    if rebalance:
        n = policy.position_count
        ranked = {p.instrument_id: p for p in tonight.picks}
        eligible = sorted((p for p in tonight.picks if p.eligible and p.rank), key=lambda p: p.rank)
        kept = pending_long
        sectors: dict[str, int] = defaultdict(int)  # the long-term positions' sectors, for the cap
        for o in state["pending"]:
            if o["side"] == "buy" and o["sleeve"] == "long" and (pick := ranked.get(o["instrument_id"])) \
                    and pick.sector:
                sectors[pick.sector] += 1
        for p in (p for p in held.values() if p["sleeve"] == "long"):
            pick = ranked.get(p["instrument_id"])
            if pick and pick.eligible and pick.rank and pick.rank <= hold_rank * n:
                kept += 1
                if pick.sector:
                    sectors[pick.sector] += 1
            elif pick and pick.eligible and pick.rank:
                sell(p, f"Falt til plass {pick.rank}; beholdes bare til og med plass {hold_rank * n}", pick)
            else:
                sell(p, f"Ikke lenger kvalifisert: {pick.exclusion}" if pick and pick.exclusion
                     else "Ikke med i rådgiverens univers", pick)
        # The short-term part's money stays free for its own trades (its waiting buys' is already taken out).
        reserve = max(0.0, policy.short_capital - sum(p["value"] for p in short_kept) - short_spoken_for)
        cash -= reserve
        capped = 0
        for pick in eligible:
            if kept >= n:
                break
            if pick.instrument_id in taken:
                continue
            if pick.sector and sectors[pick.sector] >= PARAMS["max_per_sector"]:
                capped += 1
                continue
            if buy(pick, "long", policy.target_position, f"Plass {pick.rank} av {len(eligible)} i rangeringen"):
                kept += 1
                if pick.sector:
                    sectors[pick.sector] += 1
        if capped:
            notes.append(f"{capped} høyere rangerte aksjer ble hoppet over: sektoren deres hadde allerede "
                         f"{PARAMS['max_per_sector']} av de langsiktige posisjonene.")
        cash += reserve
        if kept < n:
            notes.append(f"{kept} av {n} langsiktige posisjoner: for lite penger eller for få kvalifiserte aksjer.")

    slots = min(MAX_SHORT_POSITIONS, math.floor(policy.short_capital / policy.min_position))
    free, new = (0 if short_ends else slots - len(short_kept) - pending_short), 0
    for pick in tonight.signals:
        if free <= 0 or new >= MAX_NEW_SHORT:
            break
        if pick.instrument_id not in taken and buy(pick, "short", policy.short_capital / slots,
                                                   pick.reason or "Kortsiktig signal"):
            free, new = free - 1, new + 1
    skipped = [p for p in tonight.signals if p.instrument_id not in taken]
    if skipped and slots == 0:
        notes.append(f"{_signals(len(skipped))} ført opp på papir.")
    elif skipped and short_ends:
        notes.append(f"{_signals(len(skipped))} ført opp på papir: kontoen avsluttes før de rekker "
                     f"{SHORT_HOLD} handelsdager.")
    elif skipped:
        notes.append(f"{_signals(len(skipped))} ble ikke kjøpt: ingen ledig plass eller for lite penger.")
    return orders, notes


def _signals(n: int) -> str:
    return "1 kortsiktig signal" if n == 1 else f"{n} kortsiktige signaler"


def _save(store: Store, version: Version, today: date, now: datetime, rebalance: bool, tonight: Scan,
          state: dict[str, Any], orders: list[dict[str, Any]], notes: list[str]) -> None:
    bought = {o["instrument_id"] for o in orders if o["side"] == "buy" and o["sleeve"] == "short"}
    rates = _fx(store)
    fx = {c: rate for c in FX_PAIRS if (rate := _rate(rates, c, today)) is not None}
    with store.engine.begin() as conn:
        conn.execute(insert(store.table("paper_days")).values(
            account=version.name, decided_on=today, decided_at=now, rebalance=rebalance,
            recommendation_id=tonight.recommendation_id, model_version=MODEL_VERSION, equity=state["equity"],
            cash=state["cash"], orders=len(orders), notes=notes, fx=fx or None))
        if orders:
            conn.execute(insert(store.table("paper_orders")), [
                {**o, "account": version.name, "decided_on": today, "decided_at": now,
                 "recommendation_id": tonight.recommendation_id} for o in orders])
        signals = {(p.instrument_id, p.signal_type): p for p in tonight.signals if p.signal_type}
        if signals:  # every one, bought or not, so the short-term signals keep a record of their own
            conn.execute(insert(store.table("paper_signals")), [
                {"account": version.name, "decided_on": today, "decided_at": now, "instrument_id": p.instrument_id,
                 "signal_type": p.signal_type, "symbol": p.symbol, "name": p.name, "country": p.country,
                 "currency": p.currency, "ref_price": p.price, "fx_rate": p.fx, "score": p.score, "rank": p.rank,
                 "reason": p.reason, "model_version": MODEL_VERSION, "bought": p.instrument_id in bought}
                for p in signals.values()])


COMPLETE = 0.9  # tonight's snapshots must cover this share of the stocks the last evening's did, in each market


def _closed_today(store: Store, today: date) -> bool:
    """Whether Nordnet snapshots taken after today's close show trades from today, for every market that was open,
    and cover nearly all the stocks the market's last evening did: a collection cut off partway through, after the
    Oslo pages or within Stockholm's, does not pass."""
    t, i = store.table("nordnet_observations"), store.table("instruments")
    after = datetime.combine(today, AFTER_CLOSE, NORDIC_TZ)
    ticks = {r["country"]: r["tick"] for r in store.query(
        select(i.c.exchange_country.label("country"), func.max(t.c.tick_at).label("tick"))
        .join(i, i.c.instrument_id == t.c.instrument_id)
        .where(t.c.observed_at >= after).group_by(i.c.exchange_country))}
    open_today = [country for country in MARKETS if trading_hours(country, today)]
    if not all(ticks.get(c) is not None and trading_day(ticks[c], after) == today for c in open_today):
        return False
    tonight = _evening_counts(store, today)
    for country in open_today:
        before = next((n for days in range(1, 8) if trading_hours(country, today - timedelta(days=days))
                       and (n := _evening_counts(store, today - timedelta(days=days)).get(country))), None)
        if before and tonight.get(country, 0) < COMPLETE * before:
            return False
    return True


def _evening_counts(store: Store, day: date) -> dict[str, int]:
    """How many stocks of each market have a snapshot from the evening of ``day`` (after its close, before the
    next morning)."""
    t, i = store.table("nordnet_observations"), store.table("instruments")
    after = datetime.combine(day, AFTER_CLOSE, NORDIC_TZ)
    return {r["country"]: r["n"] for r in store.query(
        select(i.c.exchange_country.label("country"), func.count(func.distinct(t.c.instrument_id)).label("n"))
        .join(i, i.c.instrument_id == t.c.instrument_id)
        .where(t.c.observed_at >= after, t.c.observed_at < after + timedelta(hours=14))
        .group_by(i.c.exchange_country))}


def _rebalance_due(store: Store, today: date, version: Version) -> bool:
    """A new version starts with a rebalance; then the first trading evening of each month it rebalances in."""
    d = store.table("paper_days")
    last = store.scalar(select(func.max(d.c.decided_on))
                        .where(d.c.account == version.name, d.c.rebalance.is_(True)))
    if last is None:
        return True
    if (last.year, last.month) == (today.year, today.month):
        return False
    return version.rebalance_months is None or today.month in version.rebalance_months


def days(store: Store, limit: int | None = 30, version: Version | None = None) -> list[dict[str, Any]]:
    """The latest evenings' decisions, newest first, of ``version`` (the one deciding tonight by default)."""
    version = version or version_on(evening_of(utcnow()))
    d = store.table("paper_days")
    return [dict(r) for r in store.query(select(d).where(d.c.account == version.name)
                                         .order_by(d.c.decided_on.desc()).limit(limit))]


def _utc(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt
