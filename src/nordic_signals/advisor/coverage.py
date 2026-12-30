"""How much of each theme a ranking had: per country, the eligible stocks and the share of them with each theme.

Model v4 ranks each theme within a country among its eligible stocks and averages the themes a stock has
(``scoring.score_stocks``). Low volatility needs enough Yahoo daily bars (``features._add_yahoo_history``), and when
fewer than half a country's eligible stocks have one, scoring leaves the theme out for the whole country. An
interrupted one-year history load left most stocks without a volatility in November 2026: lekepenger-2's opening
book (2 Nov) was chosen without low volatility in Sweden, and the theme came back weeks later with the nightly
prices, not with any change in the stocks. Nothing said so. This module makes it visible: every recommendation
stores its coverage (``recommend.run``), a rebalance evening notes it and any change since the account's last
rebalance (``paper.decide``), ``/api/coverage`` shows it as of now, and the nightly prices fetch a year for shares
whose history is too short (``jobs.options_for``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select

from .. import text
from ..collectors.yahoo import EXCHANGE_SUFFIX, yahoo_symbol
from ..store import Store
from .scoring import PARAMS, THEMES, Scored

# features._add_yahoo_history: the volatility of the daily closes of the last 100 days, from at least 40 log returns
# (so 41 closes). Mirrored here because features.py has them as literals; tests/test_advisor.py checks they agree.
VOLATILITY_WINDOW = timedelta(days=100)
VOLATILITY_MIN_RETURNS = 40
VOLATILITY_MIN_BARS = VOLATILITY_MIN_RETURNS + 1

# Between two rebalances, a change in a counted theme's coverage this large is noted too: a stock without the theme
# is scored on the average of the others, so the ranking moves with the data.
NOTABLE_CHANGE = 0.10

COUNTRIES = {"NO": "Norge", "SE": "Sverige", "DK": "Danmark", "FI": "Finland"}
NAMES = {"value": "verdi", "quality": "kvalitet", "momentum": "momentum", "low_vol": "lav volatilitet"}
# What a stock needs for each theme, as in "93 av 301 har ...".
NEEDS = {"value": "P/S eller P/B", "quality": "egenkapitalavkastning", "momentum": "12 måneders kurshistorikk",
         "low_vol": "volatilitet"}

# country -> {"eligible": n, "themes": {theme: {"have": k, "share": k / n, "counted": bool}}}
Coverage = dict[str, dict[str, Any]]


def describe(scored: Iterable[Scored], bars: Mapping[int, int] | None = None) -> Coverage:
    """The coverage of a scored universe (``score_stocks``' output). Whether a theme counted is read from the scores
    themselves, so it is scoring's own rule. ``bars``: the daily bars in the volatility window of the eligible stocks
    without a volatility, by instrument id (``history``); given, each country lists those stocks."""
    eligible = [s for s in scored if s.eligible]
    out = _coverage([(s.stock.country, s.themes, s.stock.features.get("volatility")) for s in eligible])
    if bars is not None:
        for country, c in out.items():
            c["themes"]["low_vol"]["missing"] = sorted(
                ({"symbol": s.stock.symbol, "name": s.stock.name, "bars": bars.get(s.stock.instrument_id, 0)}
                 for s in eligible if s.stock.country == country and s.stock.features.get("volatility") is None),
                key=lambda m: (m["bars"], m["symbol"]))
    return out


def from_lines(lines: Iterable[Mapping[str, Any]]) -> Coverage:
    """The same from a stored recommendation's lines (``scores``: country, eligible, themes, features), so one made
    before coverage was stored, such as lekepenger-2's on 2 Nov 2026 (recommendation 10), is described too."""
    return _coverage([(r["country"], r["themes"] or {}, (r["features"] or {}).get("volatility"))
                      for r in lines if r["eligible"]])


def stored(store: Store, rec_id: int) -> Coverage:
    """The coverage of recommendation ``rec_id``, from its stored lines (empty if it has none)."""
    s = store.table("scores")
    return from_lines(store.query(select(s.c.country, s.c.eligible, s.c.themes, s.c.features)
                                  .where(s.c.recommendation_id == rec_id, s.c.eligible.is_(True))))


def _coverage(lines: list[tuple[str, Mapping[str, Any], float | None]]) -> Coverage:
    out: Coverage = {}
    for country in sorted({country for country, _, _ in lines}):
        group = [(themes, volatility) for c, themes, volatility in lines if c == country]
        themes: dict[str, dict[str, Any]] = {}
        for theme in THEMES:
            # Low volatility's input is the stock's volatility: a country below the threshold has none of the theme.
            have = sum((volatility is not None) if theme == "low_vol" else (t.get(theme) is not None)
                       for t, volatility in group)
            themes[theme] = {"have": have, "share": have / len(group),
                             "counted": any(t.get(theme) is not None for t, _ in group)}
        themes["low_vol"]["needed"] = PARAMS["low_vol_min_coverage"]
        out[country] = {"eligible": len(group), "themes": themes}
    return out


# The price history behind the volatility

def daily_bars(store: Store, symbols: Iterable[str], asof: datetime) -> dict[str, int]:
    """Each Yahoo symbol's daily closes in the volatility window up to ``asof``, as the features count them."""
    p = store.table("price_bars")
    symbols = list(dict.fromkeys(symbols))
    if not symbols:
        return {}
    rows = store.query(
        select(p.c.symbol, func.count().label("n"))
        .where(p.c.interval == "1d", p.c.first_seen_at <= asof, p.c.ts_utc >= asof - VOLATILITY_WINDOW,
               p.c.ts_utc <= asof, p.c.close > 0, p.c.symbol.in_(symbols))
        .group_by(p.c.symbol)
    )
    counts = {r["symbol"]: r["n"] for r in rows}
    return {symbol: counts.get(symbol, 0) for symbol in symbols}


def history(store: Store, scored: Iterable[Scored], asof: datetime) -> dict[int, int]:
    """The daily bars in the volatility window of each eligible stock without a volatility, by instrument id."""
    lacking = {s.stock.instrument_id: yahoo_symbol(s.stock.symbol, s.stock.country) for s in scored
               if s.eligible and s.stock.features.get("volatility") is None and s.stock.symbol
               and s.stock.country in EXCHANGE_SUFFIX}
    counts = daily_bars(store, lacking.values(), asof)
    return {instrument_id: counts[symbol] for instrument_id, symbol in lacking.items()}


def too_short(store: Store, symbols: Iterable[str], now: datetime) -> list[str]:
    """The symbols whose stored daily history is too short for a volatility: fewer than ``VOLATILITY_MIN_BARS``
    closes in the window, and nothing stored from before it, so a year was never loaded (or the share is new). One
    with older bars and gaps in the window rarely trades; a year fetched again would not fill those gaps, so it is
    left out rather than fetched again every night."""
    p = store.table("price_bars")
    symbols = list(dict.fromkeys(symbols))
    if not symbols:
        return []
    start = now - VOLATILITY_WINDOW
    rows = store.query(
        select(p.c.symbol, func.sum(case((p.c.ts_utc < start, 1), else_=0)).label("older"))
        .where(p.c.interval == "1d", p.c.close > 0, p.c.symbol.in_(symbols))
        .group_by(p.c.symbol)
    )
    loaded = {r["symbol"] for r in rows if r["older"]}
    counts = daily_bars(store, symbols, now)
    return [s for s in symbols if counts[s] < VOLATILITY_MIN_BARS and s not in loaded]


# Notes in plain Norwegian, for the account's evenings

def summary_note(coverage: Coverage) -> str:
    """Which themes counted in each country, and how many of the eligible stocks had a volatility."""
    parts = []
    for country, c in coverage.items():
        themes, n = c["themes"], c["eligible"]
        vol = themes["low_vol"]
        counted = _join([NAMES[t] for t in THEMES if themes[t]["counted"]]) or "ingen temaer"
        share = text.percent(vol["share"], 0)
        where = f"I {_country(country)} ({n} kvalifiserte aksjer) teller {counted}"
        if vol["counted"]:
            parts.append(f"{where}, og {vol['have']} av {n} har volatilitet ({share}).")
        else:
            parts.append(f"{where}; lav volatilitet er slått av, for bare {vol['have']} av {n} ({share}) har nok "
                         f"kurshistorikk til volatilitet, og det trengs minst {text.percent(vol['needed'], 0)}.")
    return "Temaene i rangeringen: " + " ".join(parts)


def change_note(before: Coverage, after: Coverage, since: date, rec_id: int | None = None) -> str | None:
    """What changed in the themes since the rebalance on ``since`` (recommendation ``rec_id``), or None: a theme
    that came on or went off in a country, or whose coverage moved by ``NOTABLE_CHANGE`` or more."""
    switched, moved = [], []  # a theme switched on or off first: that moves the ranking most
    for country, c in after.items():
        if country not in before:
            continue
        for theme in THEMES:
            was, now = before[country]["themes"][theme], c["themes"][theme]
            name, needs, land = NAMES[theme], NEEDS[theme], _country(country)
            if now["counted"] and not was["counted"]:
                switched.append(f"{name.capitalize()} teller nå i {land} ({text.percent(now['share'], 0)} av de "
                                f"kvalifiserte aksjene har {needs}), men var slått av der da "
                                f"({text.percent(was['share'], 0)}).")
            elif was["counted"] and not now["counted"]:
                switched.append(f"{name.capitalize()} er slått av i {land} nå (bare {text.percent(now['share'], 0)} "
                                f"av de kvalifiserte aksjene har {needs}), men telte der da "
                                f"({text.percent(was['share'], 0)}).")
            elif now["counted"] and abs(now["share"] - was["share"]) >= NOTABLE_CHANGE:
                moved.append(f"I {land} har {text.percent(now['share'], 0)} av de kvalifiserte aksjene {needs} nå, "
                             f"mot {text.percent(was['share'], 0)} da.")
    sentences = switched + moved
    if not sentences:
        return None
    which = f" (anbefaling {rec_id})" if rec_id is not None else ""
    return (f"Siden forrige ombalansering {text.day(since)}{which}: {' '.join(sentences)} En aksje uten et tema får "
            "snittet av de andre, så rangeringen har flyttet seg av en datagrunn, ikke bare fordi aksjene har endret "
            "seg: en del av kveldens kjøp og salg kommer av dette.")


def _country(code: str) -> str:
    return COUNTRIES.get(code, code)


def _join(words: list[str]) -> str:
    return " og ".join([", ".join(words[:-1]), words[-1]]) if len(words) > 1 else "".join(words)
