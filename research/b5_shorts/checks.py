"""Checks that run with every B5 run (``b5.main`` keeps them in results.json under ``checks``), and the book as it was
before the check of 26 December 2026 (``BeforeCheck``), to measure what the fixes changed (``after_the_check``).

``Traced`` is the long/short book with its bookkeeping checked from outside, day by day:

* **funding**: on every day a short is held, what it booked against the raw events stamped that UTC day (Binance's
  archive to 30 November 2026, OKX's after), each event's rate times the size at the close before (pay only: the
  negative rates only);
* **liquidations**: every one at 1.95 times the close at which the short was last sized, on a day whose high reached
  it; and no day a short was held whose high reached that level without one;
* **resets**: after every decision on the first of the month, each short within 20 % of its collateral;
* **sides**: a long coin has no short part and a short coin no coins;
* **transfers**: the cost of moving money is 0.5 % of all that moved, both ways;
* **first closes**: what a coin held after the decision at its first close, against its target;
* **round trips**: on the first of the month, what the rebalance sold of a coin that had just turned long, or cut of
  a short just opened, in the same decision.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "b3_crypto"))
sys.path.insert(0, str(HERE))

import engine  # noqa: E402  (B3's)

import shortbook  # noqa: E402


class BeforeCheck(shortbook.ShortBook):
    """The long/short book as first run, before the check: a coin's first close bought from Firi's cash alone (about
    nothing in a long/short book, so SOL was not held from 13 to 30 April 2020), and on the first of the month a coin
    turning long bought with all of its money, the rebalance then selling what was above its target. ``old`` names
    the behaviours kept: "first_close" and "month_long"."""

    old: tuple[str, ...] = ("first_close", "month_long")

    def _first_close(self, c: str, target: float, kind: str) -> None:
        if "first_close" not in self.old:
            super()._first_close(c, target, kind)
        elif kind != "month":
            self._buy(c, min(target, self.cash), self.px)

    def _turn_long(self, c: str, kind: str) -> None:
        if "month_long" not in self.old:
            super()._turn_long(c, kind)
        else:
            self._go_long(c)


def before_class(old: tuple[str, ...]) -> type[shortbook.ShortBook]:
    return type("BeforeCheck", (BeforeCheck,), {"old": old})


VARIANTS = {"before the check": ("first_close", "month_long"), "first close fixed only": ("month_long",),
            "month fixed only": ("first_close",), "after the check": ()}


def effects(series: dict, highs: dict, funding: dict, weights: dict, spreads: dict, rules: tuple, periods: dict,
            end: date) -> dict:
    """Net return a year in the four readings and before tax (as paid) for each rule and period, with the book as it
    was before the check, with each fix alone, and after both."""
    out: dict = {}
    for rule in rules:
        row: dict = {}
        for label, start in periods.items():
            cell = {}
            for variant, old in VARIANTS.items():
                book = before_class(old) if old else shortbook.ShortBook
                sink: list[dict] = []
                traced = type("Traced", (Traced, book), {"events": {}, "sink": sink})  # for its round trips
                net = {f"{losses}/{mode}": shortbook.run(rule, series, weights, spreads, start, end, highs=highs,
                                                         funding=funding, mode=mode, losses=losses,
                                                         book_class=book).cagr()
                       for mode in ("as paid", "pay only") for losses in ("refund", "carry")}
                pre = shortbook.run(rule, series, weights, spreads, start, end, highs=highs, funding=funding,
                                    tax=False, book_class=traced).cagr(after_tax=False)
                cell[variant] = {"net_cagr": net, "pre_tax_cagr": pre, "round_trips": sink[0]["round_trips"]}
            row[label] = cell
        out[rule.name] = row
    return out


class Traced(shortbook.ShortBook):
    """The long/short book with its bookkeeping checked (see the module's docstring). ``events`` are the raw funding
    rates by coin and UTC day; each book adds its ``trace`` to ``sink``."""

    events: dict[str, dict[date, list[float]]] = {}
    sink: list[dict] = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.trace = {"funding_days": 0, "funding_expected": 0.0, "funding_booked": 0.0, "funding_max_error": 0.0,
                      "funding_max_error_of_size": 0.0,
                      "liquidations": 0, "liquidation_errors": [], "missed_liquidations": [], "month_shorts": 0,
                      "outside_band": [], "side_errors": [], "moved": 0.0, "first_closes": [],
                      "round_trips": {"long": 0.0, "short": 0.0, "count": 0}}
        self.sized_at: dict[str, float] = {}
        self.turned: dict[str, set[str]] = {"long": set(), "short": set()}  # in the decision being carried out
        self.rebalancing = False
        self.sink.append(self.trace)

    def _size(self, c: str) -> None:
        sized = self.shorts[c].equity(self.upx[c]) > 0  # else nothing is traded and the old level stands
        super()._size(c)
        if sized:
            self.sized_at[c] = self.upx[c]

    def overnight(self, day: date, before: dict[str, float]) -> None:
        held = {c: (s.units, s.cash) for c, s in self.shorts.items() if s.units > 0}
        n = len(self.liquidations)
        super().overnight(day, before)
        gone = {x["coin"]: x for x in self.liquidations[n:]}
        t = self.trace
        for c, (units, cash) in held.items():
            level = shortbook.LIQUIDATION * self.sized_at[c]
            high = (self.highs[c].get(day) if self.highs else None) or self.usd[c].close(day)
            if c in gone:
                t["liquidations"] += 1
                x = gone[c]
                if not (high >= level and x["price"] == level and x["sized"] == self.sized_at[c]):
                    t["liquidation_errors"].append({"day": day.isoformat(), "coin": c})
                continue
            if high >= level:
                t["missed_liquidations"].append({"day": day.isoformat(), "coin": c})
            size = units * self.usd[c].close(day - timedelta(days=1))
            rates = self.events.get(c, {}).get(day, [])
            expected = sum(r * size for r in rates if r < 0 or self.mode == "as paid") - self.carry / 365 * size
            booked = self.shorts[c].cash - cash
            t["funding_days"] += 1
            t["funding_expected"] += expected
            t["funding_booked"] += booked
            t["funding_max_error"] = max(t["funding_max_error"], abs(booked - expected))
            if size > 0:
                t["funding_max_error_of_size"] = max(t["funding_max_error_of_size"], abs(booked - expected) / size)

    def decide(self, decided: date, kind: str, close: dict[str, float] | None = None,
               series: dict[str, engine.Series] | None = None) -> None:
        self.turned = {"long": set(), "short": set()}
        super().decide(decided, kind)
        self.rebalancing = False
        t = self.trace
        for c, d in self.direction.items():
            s = self.shorts[c]
            if d == "long" and (s.units or s.cash or s.parked) or d == "short" and self.coins[c].units:
                t["side_errors"].append({"day": decided.isoformat(), "coin": c})
            if kind == "month" and d == "short" and s.units > 0:
                p, e = self.upx[c], s.equity(self.upx[c])
                t["month_shorts"] += 1
                if abs(s.units * p - e) > shortbook.RESET * e:
                    t["outside_band"].append({"day": decided.isoformat(), "coin": c, "size": s.units * p, "equity": e})

    def _first_close(self, c: str, target: float, kind: str) -> None:
        super()._first_close(c, target, kind)
        if kind != "month":
            self.trace["first_closes"].append({"day": self.today.isoformat(), "coin": c, "target": target,
                                               "held": self.coins[c].units * self.px[c]})

    def _turn_long(self, c: str, kind: str) -> None:
        self.turned["long"].add(c)
        super()._turn_long(c, kind)

    def _go_short(self, c: str, amount: float) -> None:
        if not self.rebalancing:
            self.turned["short"].add(c)
        super()._go_short(c, amount)

    def _rebalance(self, w: dict[str, float], switched: set[str]) -> None:
        self.rebalancing = True
        super()._rebalance(w, switched)

    def _sell(self, c: str, amount: float, everything: bool, close: dict[str, float]) -> float:
        units = self.coins[c].units
        got = super()._sell(c, amount, everything, close)
        if self.rebalancing and c in self.turned["long"]:
            self.trace["round_trips"]["long"] += (units - self.coins[c].units) * self.px[c]
            self.trace["round_trips"]["count"] += 1
        return got

    def _cut(self, c: str, share: float) -> None:
        if self.rebalancing and c in self.turned["short"] and share > 0:
            self.trace["round_trips"]["short"] += min(1.0, share) * self.part(c)
            self.trace["round_trips"]["count"] += 1
        super()._cut(c, share)

    def _to_kraken(self, c: str, amount: float) -> None:
        cash, parked = self.cash, self.shorts[c].parked
        super()._to_kraken(c, amount)
        self.trace["moved"] += (cash - self.cash) - (self.shorts[c].parked - parked)

    def _from_kraken(self, c: str, usd: float) -> None:
        cash = self.shorts[c].cash
        super()._from_kraken(c, usd)
        self.trace["moved"] += (cash - self.shorts[c].cash) * self.fx


def raw_events(binance: dict, okx: dict, binance_last: date) -> dict[str, dict[date, list[float]]]:
    """Every funding event's rate, by coin and UTC day: Binance's to ``binance_last``, OKX's after."""
    out: dict[str, dict[date, list[float]]] = {}
    for coin in set(binance) | set(okx):
        days: dict[date, list[float]] = {}
        for t, r in [e for e in binance.get(coin, []) if e[0].date() <= binance_last] + okx.get(coin, []):
            days.setdefault(t.date(), []).append(r)
        out[coin] = days
    return out


def run(series: dict, highs: dict | None, events: dict, funding: dict, weights: dict, spreads: dict, rules: tuple,
        start: date, end: date, carry: float = 0.0) -> dict:
    """The traced book for each rule from ``start``, before tax, in both funding readings (one with a ``carry``, the
    holdout's); and a summary."""
    out: dict = {"start": start.isoformat(), "end": end.isoformat(), "books": {}}
    for rule in rules:
        for mode in ("as paid",) if carry else ("as paid", "pay only"):
            sink: list[dict] = []
            cls = type("Traced", (Traced,), {"events": events, "sink": sink})
            r = shortbook.run(rule, series, weights, spreads, start, end, highs=highs, funding=funding, mode=mode,
                              carry=carry, tax=False, book_class=cls)
            t = sink[0]
            t["transfers"] = r.transfers
            t["transfer_error"] = abs(r.transfers - shortbook.TRANSFER * t["moved"])
            out["books"][f"{rule.name}/{mode}"] = t
    books = out["books"].values()
    firsts = [f for t in books for f in t["first_closes"]]
    out["summary"] = {
        "funding_days": sum(t["funding_days"] for t in books),
        "funding_max_error": max(t["funding_max_error"] for t in books),
        "funding_max_error_of_size": max(t["funding_max_error_of_size"] for t in books),
        "liquidations": sum(t["liquidations"] for t in books),
        "liquidation_errors": sum(len(t["liquidation_errors"]) for t in books),
        "missed_liquidations": sum(len(t["missed_liquidations"]) for t in books),
        "month_shorts": sum(t["month_shorts"] for t in books),
        "outside_band": sum(len(t["outside_band"]) for t in books),
        "side_errors": sum(len(t["side_errors"]) for t in books),
        "transfer_max_relative_error": max(t["transfer_error"] / t["transfers"] for t in books if t["transfers"]),
        "round_trips_long": sum(t["round_trips"]["long"] for t in books),
        "round_trips_short": sum(t["round_trips"]["short"] for t in books),
        "first_closes": len(firsts),
        "first_close_held_vs_target_min": min((f["held"] / f["target"] for f in firsts), default=None),
    }
    s = out["summary"]
    s["ok"] = (s["funding_max_error_of_size"] < 1e-12 and not s["liquidation_errors"] and not s["missed_liquidations"]
               and not s["outside_band"] and not s["side_errors"] and s["transfer_max_relative_error"] < 1e-9)
    return out


class CollateralFirst(shortbook.ShortBook):
    """Exploratory: a tax bill larger than Firi's cash paid from the short parts first (pro rata), as B3 pays it from
    cash first, and only then from the coins; B5 pays it pro rata from the coins and the short parts at once."""

    def pay_tax(self, close: dict[str, float] | None = None) -> None:
        due = self.due(self.today.year, book=self.value())
        self.cash -= due
        if self.cash >= 0:
            return
        net = {c: self.cut_net(c) for c, s in self.shorts.items() if s.units or s.cash or s.parked}
        if net and sum(net.values()) > 0:
            share = min(1.0, -self.cash / sum(net.values()))
            for c in net:
                self._cut(c, share)
        coins = {c: h.units * self.px[c] * (1 - self.spreads[c]) * (1 - engine.FEE)
                 for c, h in self.coins.items() if h.units}
        if self.cash >= -engine.MIN_TRADE or not coins:  # paid (to the cent: what the cuts bring is linear)
            return
        share = min(1.0, -self.cash / sum(coins.values()))
        for c in coins:
            self._sell_units(c, self.coins[c].units * share, self.px)


class MondayCapped(shortbook.ShortBook):
    """Exploratory: a coin turning long on a Monday buys at most its target (its weight times the book's value at the
    decision), as B3's twin caps a purchase at its cash; the rest stays on Firi until the first of the month. B5
    buys with all of the coin's money."""

    def decide(self, decided: date, kind: str, close: dict[str, float] | None = None,
               series: dict[str, engine.Series] | None = None) -> None:
        self.at_decision = (engine.targets(engine.HOLD, self.series, self.weights, decided), self.value())
        super().decide(decided, kind)

    def _go_long(self, c: str) -> None:
        w, value = self.at_decision
        before = self.cash
        self._cut(c, 1.0)
        self._buy(c, min(self.cash - before, w[c] * value), self.px)


def alternatives(series: dict, highs: dict, funding: dict, weights: dict, spreads: dict, rules: tuple,
                 periods: dict, end: date) -> dict:
    """Exploratory: net return a year (refund, as paid) of each long/short rule with each alternative to two of B5's
    choices, beside B5's own."""
    out: dict = {}
    for rule in rules:
        out[rule.name] = {label: {name: shortbook.run(rule, series, weights, spreads, start, end, highs=highs,
                                                       funding=funding, book_class=cls).cagr()
                                  for name, cls in (("B5", None), ("tax from the collateral first", CollateralFirst),
                                                    ("Monday purchase capped at target", MondayCapped))}
                          for label, start in periods.items()}
    return out
