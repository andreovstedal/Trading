"""Stock splits, from Yahoo's split events (the ``splits`` table), so share counts and prices on either side of one
compare.

A split of ``numerator`` for ``denominator`` turns each share into numerator / denominator shares from its ex-date
(2:1 doubles them, 1:10 is a reverse split), and the price as traded is divided by the same ratio. Nordnet's
snapshots are prices as traded each day. Yahoo's daily bars and dividend amounts are not: Yahoo divides every price
before a split by its ratio once it knows of the split, and ``price_bars`` and ``dividends`` are upserted, so a
stored row is on the basis of the fetch that last wrote it. That fetch's time is the row's ``last_seen_at``;
whether Yahoo knew of the split then is read from the split's ``first_seen_at``. A fetch that wrote a bar for a day
before an ex-date, at or after that ex-date, covered the ex-date, so it stored the split if Yahoo reported it: a row
last written at or after the split was first stored is adjusted for it, and one written before is not
(``yahoo_factor``).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timezone

from sqlalchemy import select

from ..collectors.base import NORDIC_TZ
from ..store import Store


@dataclass(frozen=True)
class Split:
    ex_date: date
    ratio: float  # new shares per old one: numerator / denominator
    seen: datetime  # when it was first stored: Yahoo's prices fetched from then on are adjusted for it


def load_splits(store: Store, symbols: dict[str, int], since: date) -> dict[int, list[Split]]:
    """The splits with an ex-date after ``since`` of the stocks in ``symbols`` (Yahoo symbol -> instrument id),
    oldest first. A split stored without a time (written by hand) counts as known from the start of its ex-date."""
    if not symbols:
        return {}
    t = store.table("splits")
    out: dict[int, list[Split]] = defaultdict(list)
    for r in store.query(select(t.c.symbol, t.c.ex_date, t.c.numerator, t.c.denominator, t.c.first_seen_at)
                         .where(t.c.symbol.in_(list(symbols)), t.c.ex_date > since)
                         .order_by(t.c.ex_date, t.c.ts)):
        if not r["numerator"] or not r["denominator"] or r["numerator"] == r["denominator"]:
            continue  # no ratio, or one that changes nothing
        seen = _utc(r["first_seen_at"]) or datetime.combine(r["ex_date"], time(0), NORDIC_TZ)
        out[symbols[r["symbol"]]].append(Split(r["ex_date"], r["numerator"] / r["denominator"], seen))
    return dict(out)


def split_factor(splits: list[Split] | tuple[Split, ...], after: date, until: date) -> float:
    """The shares one share held at the close of ``after`` has become by the close of ``until``: the product of the
    ratios of the splits with an ex-date in between (after < ex-date <= until). A price on ``after`` divided by it is
    on ``until``'s basis. With ``until`` before ``after``, the inverse."""
    if until < after:
        return 1 / split_factor(splits, until, after)
    out = 1.0
    for s in splits:
        if after < s.ex_date <= until:
            out *= s.ratio
    return out


def yahoo_factor(splits: list[Split] | tuple[Split, ...], day: date, seen: datetime | None) -> float:
    """What a Yahoo price or dividend for ``day``, last written at ``seen``, is multiplied by to be as traded that
    day: the ratios of the later splits Yahoo had reported by then (stored at or before ``seen``, ex-date reached).
    A row without a time (written by hand) is taken as it is."""
    seen = _utc(seen)
    if seen is None:
        return 1.0
    out = 1.0
    for s in splits:
        if day < s.ex_date <= seen.astimezone(NORDIC_TZ).date() and s.seen <= seen:
            out *= s.ratio
    return out


def _utc(dt: datetime | None) -> datetime | None:
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt
