"""B3's book with a short side: where B3's rule holds cash, this book is short (``research/PREREGISTRATION.md``, B5).

Built on B3's ``engine`` (its targets, its ``Book`` for the long side on Firi, its tax settlement and its ``Result``),
adding what the pre-registration describes:

* **Turning short.** The coin is sold on Firi as in B3 (fee and spread). The money becomes USD collateral on Kraken,
  paying ``TRANSFER`` (0.5 %), and a 1x short perpetual of the same size opens at the same close, paying Kraken's
  taker fee and half-spread (``SHORT_FEE``, ``SHORT_SPREAD``): its size after those costs equals the collateral.
  **Turning back** reverses this: the short is bought back, the collateral moves to Firi (0.5 %) and buys the coin.
  On a Monday a coin's money moves with it either way; the band evens it out on the first of the month. On the
  first of the month a coin turning back is bought in the rebalance, to its target, as B3's twin buys it (buying
  it with all of its money first would sell the excess straight back).
* **A coin's first close.** It is held (it has no history for the rule) and bought to its target as in B3, from
  Firi's cash and, for what that lacks, from the short parts pro rata, as a tax bill is paid: in the twin the money
  comes from the cash of the coins it does not hold, which here is the shorts' collateral.
* **The monthly rebalance** is B3's, with the collateral in the place of the twin's cash: the long coins are parts,
  and the short coins' collateral (with the parked cash of a half-short) is one part whose target is the short coins'
  weights, kept if within its 20 % band and otherwise brought to target. Money into or out of it pays the transfer
  cost and is shared among the shorts by how far each is from its own weight; a short grows or shrinks with its
  collateral, so its leverage is kept. Then each short more than 20 % away from its collateral is reset to it.
* **Liquidation.** If a day's high (the close where there are no highs) reaches ``LIQUIDATION`` (1.95) times the price
  at which a short was last sized (opened or reset), it is closed at that price and its collateral is lost.
* **Funding**, by UTC day: the funding events stamped on day D are paid on the size held through that day, valued at
  the close before it (the price at 00:00). *As paid*: the short receives a positive rate and pays a negative one;
  *pay only*: it only pays. ``carry`` is a cost a year on the size (the holdout's 10 %).
* **Tax**, as in B3 (22 % of each year's net realised gain, settled on 1 January, a net loss refunded or carried
  forward), with: a short's gain realised when it is cut or closed, against its average entry price; Kraken's fees
  realised when paid; funding realised when paid; the collateral's cost (what left Firi, transfer cost included) is
  its tax basis, so the transfer costs are realised when the money comes back or the collateral is lost. In the NOK
  run the short's results are taxed at the day's USD/NOK, and the collateral's currency gain when it comes back.
* **At the end** everything is closed: the coins are sold at the bid, the shorts bought back at the ask, the
  collateral moved back to Firi, and the years not yet settled are.

``ratio`` below 1 is the half-short: that share of a short coin's money is collateral for a 1x short, the rest
stays on Firi as cash.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "b3_crypto"))

import engine  # noqa: E402  (B3's)

SHORT_FEE = 0.0005  # Kraken's taker fee, each way
SHORT_SPREAD = 0.0002  # half-spread, each way
TRANSFER = 0.005  # NOK <-> USD between Firi and Kraken, each way
LIQUIDATION = 1.95  # a day's high at this multiple of the sizing price closes the short, collateral lost
RESET = 0.20  # on the first of the month, a short this far from its collateral is reset to it
POOL = "collateral"


@dataclass
class Short:
    units: float = 0.0  # coins short
    entry: float = 0.0  # average entry price, USD
    cash: float = 0.0  # collateral on Kraken, USD: what came in, plus realised results, funding and fees
    basis: float = 0.0  # the collateral's tax cost in the book's currency
    sized: float = 0.0  # the price at which the short was last sized (opened or reset)
    parked: float = 0.0  # a half-short's cash kept on Firi, in the book's currency

    def equity(self, price: float) -> float:
        return self.cash + self.units * (self.entry - price)


@dataclass
class ShortResult(engine.Result):
    funding_received: float = 0.0
    funding_paid: float = 0.0
    short_fees: float = 0.0
    short_spread: float = 0.0
    transfers: float = 0.0
    liquidations: list[dict] = field(default_factory=list)
    by_year: dict[int, dict[str, float]] = field(default_factory=dict)  # funding and costs by calendar year
    short_days: int = 0  # coin-days spent short
    overdrawn: list[dict] = field(default_factory=list)  # a short closed with less than nothing left (expected none)


class ShortBook(engine.Book):
    def __init__(self, rule: engine.Rule, weights: dict[str, float], spreads: dict[str, float], *,
                 series: dict[str, engine.Series], usd: dict[str, engine.Series],
                 highs: dict[str, dict[date, float]] | None, fx: engine.Series | None,
                 funding: dict[str, dict[date, tuple[float, float]]], mode: str, carry: float, ratio: float,
                 tax: bool, losses: str, pooled: bool = True):
        super().__init__(rule, weights, spreads, tax=tax, losses=losses)
        if mode not in ("as paid", "pay only"):
            raise ValueError(mode)
        self.series, self.usd, self.highs, self.fxs = series, usd, highs, fx
        self.funding, self.mode, self.carry, self.ratio = funding, mode, carry, ratio
        self.pooled = pooled  # False (exploratory): each short's money is a part of its own, banded like a coin
        self.shorts = {c: Short() for c in weights}
        self.direction: dict[str, str] = {}
        self.px: dict[str, float] = {}  # today's closes in the book's currency
        self.upx: dict[str, float] = {}  # today's closes in USD
        self.fx = 1.0
        self.funding_received = self.funding_paid = 0.0
        self.short_fees = self.short_spread = self.transfers = 0.0
        self.liquidations: list[dict] = []
        self.overdrawn: list[dict] = []
        self.by_year: dict[int, dict[str, float]] = {}
        self.short_days = 0

    # bookkeeping

    def _year(self, key: str, amount: float) -> None:
        y = self.by_year.setdefault(self.today.year, {})
        y[key] = y.get(key, 0.0) + amount

    def _realise(self, c: str, usd: float) -> None:
        """A result on the short side, in USD: into the collateral and into the year's taxable gains."""
        s = self.shorts[c]
        s.cash += usd
        s.basis += usd * self.fx
        self.gains[self.today.year] = self.gains.get(self.today.year, 0.0) + usd * self.fx

    def part(self, c: str) -> float:
        """A short coin's money in the book's currency: its collateral's equity at the close, and parked cash."""
        s = self.shorts[c]
        return s.parked + s.equity(self.upx[c]) * self.fx

    def value(self, close: dict[str, float] | None = None) -> float:
        v = self.cash + sum(h.units * self.px[c] for c, h in self.coins.items() if h.units)
        return v + sum(self.part(c) for c, s in self.shorts.items() if s.units or s.cash or s.parked)

    # moving money between Firi and Kraken

    def _to_kraken(self, c: str, amount: float) -> None:
        """``amount`` of Firi's cash (book currency) to ``c``'s collateral and parked cash."""
        if amount <= 0:
            return
        s = self.shorts[c]
        self.cash -= amount
        moved = amount * self.ratio
        s.parked += amount - moved
        s.cash += moved * (1 - TRANSFER) / self.fx
        s.basis += moved
        self.transfers += moved * TRANSFER
        self._year("transfers", moved * TRANSFER)

    def _from_kraken(self, c: str, usd: float) -> None:
        """``usd`` of ``c``'s collateral back to Firi; the currency result is realised."""
        s = self.shorts[c]
        usd = min(usd, s.cash)
        if usd <= 0:
            return
        cost = s.basis * usd / s.cash
        received = usd * self.fx * (1 - TRANSFER)
        s.basis -= cost
        s.cash -= usd
        if s.cash <= 1e-9 * max(1.0, usd):
            cost += s.basis
            s.cash = s.basis = 0.0
        self.cash += received
        self.gains[self.today.year] = self.gains.get(self.today.year, 0.0) + received - cost
        self.transfers += usd * self.fx * TRANSFER
        self._year("transfers", usd * self.fx * TRANSFER)

    # trading the perpetual

    def _sell_perp(self, c: str, units: float) -> None:
        if units <= 0:
            return
        s, p = self.shorts[c], self.upx[c]
        bid = p * (1 - SHORT_SPREAD)
        s.entry = (s.units * s.entry + units * bid) / (s.units + units)
        s.units += units
        fee = units * bid * SHORT_FEE
        self._realise(c, -fee)
        self._costs(units * bid * SHORT_FEE, units * (p - bid))

    def _buy_perp(self, c: str, units: float) -> None:
        s, p = self.shorts[c], self.upx[c]
        units = min(units, s.units)
        if units <= 0:
            return
        ask = p * (1 + SHORT_SPREAD)
        self._realise(c, units * (s.entry - ask) - units * ask * SHORT_FEE)
        s.units -= units
        if s.units <= 1e-12 * max(1.0, units):
            s.units, s.entry = 0.0, 0.0
        self._costs(units * ask * SHORT_FEE, units * (ask - p))

    def _costs(self, fee: float, spread: float) -> None:
        self.short_fees += fee * self.fx
        self.short_spread += spread * self.fx
        self._year("short_costs", (fee + spread) * self.fx)

    def _size(self, c: str) -> None:
        """Sets the short to the size of its collateral (1x), its trading costs included."""
        s, p = self.shorts[c], self.upx[c]
        e = s.equity(p)
        if e <= 0:
            return
        gap = e - s.units * p
        if gap > 0:
            self._sell_perp(c, gap / (p * (1 + SHORT_SPREAD + (1 - SHORT_SPREAD) * SHORT_FEE)))
        elif gap < 0:
            self._buy_perp(c, -gap / (p * (1 - SHORT_SPREAD - (1 + SHORT_SPREAD) * SHORT_FEE)))
        s.sized = p

    def _scale(self, c: str, before: float) -> None:
        """After money came into ``c``'s collateral, grows the short with it (the same leverage); a short with no
        position yet, or none left after a liquidation, is opened at 1x."""
        s, p = self.shorts[c], self.upx[c]
        if s.units == 0 or before <= 0:
            self._size(c)
            return
        e = s.equity(p)
        grow = s.units * (e / before - 1)
        if grow > 0:  # sizing costs come out of the collateral, so the leverage ends a hair lower
            self._sell_perp(c, grow)

    def _cut(self, c: str, share: float) -> None:
        """Closes ``share`` of ``c``'s short and brings the same share of its money back to Firi."""
        s, p = self.shorts[c], self.upx[c]
        share = min(1.0, max(0.0, share))
        if share <= 0:
            return
        before = s.equity(p)
        self._buy_perp(c, s.units * share if share < 1 else s.units)
        if s.cash < 0 and s.units == 0:  # more lost than the collateral without a liquidation: none was found
            self.overdrawn.append({"day": self.today.isoformat(), "coin": c, "cash": s.cash})
            self.gains[self.today.year] = self.gains.get(self.today.year, 0.0) - s.basis
            s.cash = s.basis = 0.0
        if share >= 1:
            self._from_kraken(c, s.cash)
        else:
            self._from_kraken(c, max(0.0, s.equity(p) - (1 - share) * before))
        out = s.parked * share
        s.parked -= out
        self.cash += out

    def cut_net(self, c: str) -> float:
        """What closing all of ``c``'s short part would bring to Firi (linear in the share closed)."""
        s, p = self.shorts[c], self.upx[c]
        costs = s.units * p * (SHORT_SPREAD + (1 + SHORT_SPREAD) * SHORT_FEE)
        return max(0.0, s.equity(p) - costs) * self.fx * (1 - TRANSFER) + s.parked

    def _go_short(self, c: str, amount: float) -> None:
        self._to_kraken(c, amount)
        self._size(c)

    def _go_long(self, c: str) -> None:
        before = self.cash
        self._cut(c, 1.0)
        self._buy(c, self.cash - before, self.px)

    def _fund(self, amount: float) -> None:
        """Brings Firi's cash up to ``amount`` if it can, by closing the same share of every short part (what that
        brings is linear in the share, ``cut_net``)."""
        need = amount - self.cash
        if need <= engine.MIN_TRADE:
            return
        net = {c: self.cut_net(c) for c, s in self.shorts.items() if s.units or s.cash or s.parked}
        total = sum(net.values())
        if total <= 0:
            return
        share = min(1.0, need / total)
        for c in net:
            self._cut(c, share)

    # the day

    def overnight(self, day: date, before: dict[str, float]) -> None:
        """What happens to the shorts during ``day`` (from the close before it, ``before``, in USD, to its close):
        a liquidation if the day's high reaches the level, else the day's funding."""
        for c, s in self.shorts.items():
            if s.units <= 0:
                continue
            self.short_days += 1
            high = (self.highs[c].get(day) if self.highs else None) or self.usd[c].close(day)
            if high >= LIQUIDATION * s.sized:
                price = LIQUIDATION * s.sized
                lost = s.equity(before[c]) * self.fx  # the collateral at the close before
                self._realise(c, s.units * (s.entry - price))
                self.liquidations.append({"day": day.isoformat(), "coin": c, "price": price, "sized": s.sized,
                                          "collateral_before": lost, "left_at_close_out": s.cash * self.fx})
                self._year("liquidated", lost)
                self.gains[self.today.year] = self.gains.get(self.today.year, 0.0) - s.basis
                s.units, s.entry, s.cash, s.basis = 0.0, 0.0, 0.0, 0.0
                continue
            pos, neg = self.funding.get(c, {}).get(day, (0.0, 0.0))
            size = s.units * before[c]
            received = pos * size if self.mode == "as paid" else 0.0
            paid = -neg * size + self.carry / 365 * size
            if received or paid:
                self._realise(c, received - paid)
                self.funding_received += received * self.fx
                self.funding_paid += paid * self.fx
                self._year("funding_received", received * self.fx)
                self._year("funding_paid", paid * self.fx)

    def decide(self, decided: date, kind: str, close: dict[str, float] | None = None,
               series: dict[str, engine.Series] | None = None) -> None:
        w = engine.targets(engine.HOLD, self.series, self.weights, decided)
        fractions = engine.targets(self.rule, self.series, self.weights, decided)
        want = {c: "long" if f > 0 else "short" for c, f in fractions.items()}
        value = self.value()
        if kind == "start":
            for c, d in want.items():
                if d == "short":
                    self._go_short(c, w[c] * value)
            for c, d in want.items():
                if d == "long":
                    self._buy(c, min(w[c] * value, self.cash), self.px)
            self.direction = want
            return
        switched = {c for c in want if want[c] != self.direction.get(c)}
        for c in sorted(switched):  # a coin's money moves with it
            if c not in self.direction:
                self._first_close(c, w[c] * value, kind)
            elif want[c] == "short":
                before = self.cash
                self._sell_units(c, self.coins[c].units, self.px)
                self._go_short(c, self.cash - before)
            else:
                self._turn_long(c, kind)
        self.direction = want
        if kind == "month":
            self._rebalance(w, switched)

    def _first_close(self, c: str, target: float, kind: str) -> None:
        """A coin's first close: held (no history for the rule) and bought to its target as in B3, from Firi's cash
        and the short parts (``_fund``); on the first of the month the rebalance buys it."""
        if kind != "month":
            self._fund(target)
            self._buy(c, min(target, self.cash), self.px)

    def _turn_long(self, c: str, kind: str) -> None:
        """On a Monday the short's money comes back and buys the coin; on the first of the month it comes back to
        Firi and the rebalance buys the coin to its target, as B3's twin does."""
        if kind == "month":
            self._cut(c, 1.0)
        else:
            self._go_long(c)

    def _rebalance(self, w: dict[str, float], switched: set[str]) -> None:
        """B3's ``_settle`` with the collateral in the place of the twin's cash."""
        value = self.value()
        longs = [c for c, d in self.direction.items() if d == "long"]
        shorts = [c for c, d in self.direction.items() if d == "short"]
        parts = {c: (self.coins[c].units * self.px[c], w[c] * value) for c in longs}
        if self.pooled:
            share = sum(w[c] for c in shorts) * value
            pool = sum(self.part(c) for c in shorts)
        else:
            parts |= {c: (self.part(c), w[c] * value) for c in shorts}
            share = pool = 0.0
        moves: dict[str, float] = {}
        for c, (held, target) in parts.items():
            if c in switched or abs(held - target) > engine.TOLERANCE * target:
                moves[c] = target - held
        keep = pool if abs(pool - share) <= engine.TOLERANCE * share else share
        spare = self.cash + pool - keep - sum(moves.values())
        others = {c: p for c, p in parts.items() if c not in moves and p[1] > 0}
        if keep == pool and share > 0:
            others[POOL] = (pool, share)
        gaps: dict[str, float] = {}
        if spare < -engine.MIN_TRADE:
            gaps = {k: held - target for k, (held, target) in others.items() if held > target}
        elif spare > engine.MIN_TRADE:
            gaps = {k: target - held for k, (held, target) in others.items() if held < target}
        total = sum(gaps.values())
        if total > 0:
            moved = min(abs(spare), total)
            for k, gap in gaps.items():
                change = moved * gap / total * (1 if spare > 0 else -1)
                if k == POOL:
                    keep += change
                else:
                    moves[k] = change
        for c, change in moves.items():  # sales first, so their money is there for the rest
            if change < -engine.MIN_TRADE:
                if self.direction[c] == "long":
                    self._sell(c, -change, parts[c][1] == 0, self.px)
                else:
                    self._cut(c, -change / parts[c][0])
        flow = keep - pool
        if flow < -engine.MIN_TRADE:
            self._pool_out(-flow, shorts, w, value)
        elif flow > engine.MIN_TRADE:
            self._pool_in(min(flow, self.cash), shorts, w, value)
        for c, change in moves.items():
            if change > engine.MIN_TRADE:
                if self.direction[c] == "long":
                    self._buy(c, min(change, self.cash), self.px)
                else:
                    self._pool_in(min(change, self.cash), [c], w, value)
        for c in shorts:
            s, p = self.shorts[c], self.upx[c]
            e = s.equity(p)
            if e > 0 and abs(s.units * p - e) > RESET * e:
                self._size(c)

    def _pool_out(self, amount: float, shorts: list[str], w: dict[str, float], value: float) -> None:
        held = {c: self.part(c) for c in shorts}
        gaps = {c: held[c] - w[c] * value for c in shorts if held[c] > w[c] * value}
        if not gaps:
            gaps = {c: held[c] for c in shorts if held[c] > 0}
        total = sum(gaps.values())
        for c, gap in gaps.items():
            if held[c] > 0:
                self._cut(c, amount * gap / total / held[c])

    def _pool_in(self, amount: float, shorts: list[str], w: dict[str, float], value: float) -> None:
        held = {c: self.part(c) for c in shorts}
        gaps = {c: w[c] * value - held[c] for c in shorts if held[c] < w[c] * value}
        if not gaps:
            gaps = {c: w[c] for c in shorts}
        total = sum(gaps.values())
        for c, gap in gaps.items():
            s = self.shorts[c]
            before = s.equity(self.upx[c])
            self._to_kraken(c, amount * gap / total)
            self._scale(c, before)

    def pay_tax(self, close: dict[str, float] | None = None) -> None:
        """Last year's tax from Firi's cash; any shortfall pro rata from the long coins and the short parts."""
        due = self.due(self.today.year, book=self.value())
        self.cash -= due
        if self.cash >= 0:
            return
        need = -self.cash
        net = {("long", c): h.units * self.px[c] * (1 - self.spreads[c]) * (1 - engine.FEE)
               for c, h in self.coins.items() if h.units}
        net |= {("short", c): self.cut_net(c) for c, s in self.shorts.items() if s.units or s.cash or s.parked}
        share = min(1.0, need / sum(net.values()))
        for (side, c) in net:
            if side == "long":
                self._sell_units(c, self.coins[c].units * share, self.px)
            else:
                self._cut(c, share)

    def liquidate(self, close: dict[str, float] | None = None) -> float:
        for c, h in self.coins.items():
            if h.units:
                self._sell_units(c, h.units, self.px)
        for c, s in self.shorts.items():
            if s.units or s.cash or s.parked:
                self._cut(c, 1.0)
        return self.cash


def run(rule: engine.Rule, series: dict[str, engine.Series], weights: dict[str, float], spreads: dict[str, float],
        start: date, end: date, *, usd: dict[str, engine.Series] | None = None,
        highs: dict[str, dict[date, float]] | None = None, fx: engine.Series | None = None,
        funding: dict[str, dict[date, tuple[float, float]]] | None = None, mode: str = "as paid",
        carry: float = 0.0, ratio: float = 1.0, tax: bool = True, losses: str = "refund",
        pooled: bool = True, book_class: type[ShortBook] | None = None) -> ShortResult:
    """The long/short book from the decision at 00:00 UTC on ``start`` to the close of ``end``, when everything is
    closed; B3's ``engine.run`` with the short side. ``series`` are the closes in the book's currency (the rules
    decide on them), ``usd`` the same coins in USD (the shorts' prices; ``series`` when omitted) and ``fx`` the book's
    currency per USD (omitted: the book is in USD). ``book_class`` replaces ``ShortBook`` (the checks trace it)."""
    usd = usd or series
    book = (book_class or ShortBook)(rule, weights, spreads, series=series, usd=usd, highs=highs, fx=fx,
                                     funding=funding or {}, mode=mode, carry=carry, ratio=ratio, tax=tax,
                                     losses=losses, pooled=pooled)
    curve: list[tuple[date, float]] = []
    day = start - timedelta(days=1)
    book.today = start
    before: dict[str, float] = {}
    while day <= end:
        present = [c for c, s in series.items() if c in weights and s.first <= day]
        book.px = {c: series[c].close(day) for c in present}
        book.upx = {c: usd[c].close(day) for c in present}
        book.fx = fx.on_or_before(day) if fx else 1.0
        if before:
            book.overnight(day, before)
        before = book.upx
        decided = day + timedelta(days=1)
        book.today = decided
        if decided.month == 1 and decided.day == 1 and decided > start and day < end:
            book.pay_tax()
        kind = engine.decision_kind(decided, start, rule.weekly) if day < end else None
        if kind:
            book.decide(decided, kind)
        curve.append((day, book.value()))
        if day == end:
            pre_tax = book.liquidate()
            due = book.due(decided.year + 1, final=True, book=pre_tax)
            return ShortResult(rule.name, start, end, pre_tax, pre_tax - due, book.tax_paid, book.fees, book.spread,
                               book.trades, curve, book.settlements, book.funding_received, book.funding_paid,
                               book.short_fees, book.short_spread, book.transfers, book.liquidations,
                               book.by_year, book.short_days, book.overdrawn)
        day += timedelta(days=1)
    raise ValueError("end before start")
