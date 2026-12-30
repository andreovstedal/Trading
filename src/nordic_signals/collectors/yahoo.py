"""Yahoo Finance chart API: daily and intraday prices, dividends and splits; and each share's sector.

    GET https://query1.finance.yahoo.com/v8/finance/chart/{symbol}
        ?range=5d|1mo|1y|10y|max&interval=1m|5m|15m|1h|1d&events=div,splits
    GET https://query2.finance.yahoo.com/v1/finance/search?q={symbol}&quotesCount=5&newsCount=0
        -> {"quotes": [{"symbol": "FRO.OL", "sector": "Energy", "industry": "Oil & Gas Midstream", ...}]}

Verified live 2026-10-02 for .OL and .ST symbols without a cookie or crumb.
Intraday history is short (1-minute bars cover about a week, 5-minute to
hourly bars about 60 days), so archive intraday bars from day one if the
short-term sleeve will ever test intraday signals. Yahoo answers bursts with
HTTP 429; http.py spaces requests to this host 4 s apart. Its terms allow
personal use only, so never redistribute the data.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select

from ..http import FetchError
from ..store import Store, utcnow
from .base import NORDIC_TZ, Collector, RunSummary

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
SEARCH_URL = "https://query2.finance.yahoo.com/v1/finance/search"
SECTOR_MAX_AGE = timedelta(days=30)  # sectors rarely change: a share is looked up again after this
# Yahoo converts a dividend declared in another currency (CMB.TECH's USD, on Oslo) at the rate when it is fetched,
# so its amount keeps moving; one stored this long after its ex-date is kept as it is.
DIVIDEND_SETTLES = timedelta(days=14)
# Yahoo divides every price before a split by its ratio once it knows of it, but a fetch rewrites only its own range:
# a share with a split not stored before gets this much daily history again in the same run, so the bars the
# volatility reads (100 days) are on one basis and show no jump on the ex-date. Ranges this long need no second fetch.
SPLIT_HISTORY = "1y"
LONG_RANGES = frozenset({"1y", "2y", "5y", "10y", "max"})
# The daily bars the volatility reads (``features._add_yahoo_history``): a split with its ex-date in them whose year
# has not been fetched yet (``YahooCollector._unfinished``) gets it on the share's next run.
SPLIT_WINDOW = timedelta(days=100)

EXCHANGE_SUFFIX = {"NO": ".OL", "SE": ".ST", "DK": ".CO", "FI": ".HE"}


def yahoo_symbol(symbol: str, country: str) -> str:
    """Nordnet/exchange ticker to Yahoo's: "VOLV B" in SE -> "VOLV-B.ST"."""
    return symbol.strip().replace(" ", "-") + EXCHANGE_SUFFIX[country]


def parse_chart(payload: dict[str, Any]) -> tuple[list[dict], list[dict], list[dict]]:
    chart = payload["chart"]
    if chart.get("error") or not chart.get("result"):
        raise ValueError(f"Yahoo chart error: {chart.get('error')}")
    result = chart["result"][0]
    meta = result["meta"]
    symbol, currency, interval = meta["symbol"], meta.get("currency"), meta.get("dataGranularity")

    quote = (result.get("indicators", {}).get("quote") or [{}])[0]
    adjclose = (result.get("indicators", {}).get("adjclose") or [{}])[0].get("adjclose")
    bars = []
    for i, ts in enumerate(result.get("timestamp") or []):
        close = _at(quote.get("close"), i)
        # Yahoo pads gaps with nulls, and on long ranges sends the newest day with
        # null prices until it is final; shorter ranges fill it in on later runs.
        if close is None:
            continue
        bars.append({
            "symbol": symbol,
            "interval": interval,
            "ts": ts,
            "ts_utc": datetime.fromtimestamp(ts, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
            "currency": currency,
            "open": _at(quote.get("open"), i),
            "high": _at(quote.get("high"), i),
            "low": _at(quote.get("low"), i),
            "close": close,
            "adjclose": _at(adjclose, i),
            "volume": _at(quote.get("volume"), i),
        })

    events = result.get("events") or {}
    dividends = [
        {"symbol": symbol, "ts": int(d["date"]), "ex_date": _local_date(d["date"]),
         "amount": d.get("amount"), "currency": currency}
        for d in (events.get("dividends") or {}).values()
    ]
    splits = [
        {"symbol": symbol, "ts": int(s["date"]), "ex_date": _local_date(s["date"]),
         "numerator": s.get("numerator"), "denominator": s.get("denominator")}
        for s in (events.get("splits") or {}).values()
    ]
    return bars, dividends, splits


def parse_sector(payload: dict[str, Any], symbol: str) -> tuple[str | None, str | None] | None:
    """Yahoo's sector and industry for ``symbol`` from a search answer; None if the answer does not list it."""
    for quote in payload.get("quotes") or []:
        if (quote.get("symbol") or "").upper() == symbol.upper():
            return quote.get("sector") or None, quote.get("industry") or None
    return None


def _at(values: list | None, i: int) -> Any:
    return values[i] if values is not None and i < len(values) else None


def _local_date(ts: int | float) -> str:
    return datetime.fromtimestamp(ts, tz=NORDIC_TZ).date().isoformat()


class YahooCollector(Collector):
    source = "yahoo"

    def run(self, *, symbols: Iterable[str], range_: str = "5d", interval: str = "1d",
            ranges: Mapping[str, str] | None = None) -> RunSummary:
        """``ranges``: a longer range for some of the symbols, still one request each (the nightly prices fetch a
        year for shares whose history is too short, ``jobs.options_for``). A share whose answer has a split not
        stored before gets ``SPLIT_HISTORY`` of daily bars again, in a second request, and so does one whose recent
        split's year is still missing (``_unfinished``). That request failing only warns: the share's year is
        fetched on its next run, and the rest of this one goes on."""
        unfinished = self._unfinished(utcnow())
        for symbol in symbols:
            chosen = (ranges or {}).get(symbol, range_)
            new = self._chart(symbol, chosen, interval)
            if new is None or not (new or symbol in unfinished) or (interval == "1d" and chosen in LONG_RANGES):
                continue
            try:
                self._chart(symbol, SPLIT_HISTORY, "1d")
            except FetchError as exc:
                self.warn(f"{symbol}: fikk ikke hentet et år med kurser etter splitten, prøver igjen neste gang "
                          f"({exc})")
        return self.summary

    def _chart(self, symbol: str, range_: str, interval: str) -> int | None:
        """Fetches and stores one symbol's chart. Returns how many of its splits were stored for the first time;
        None when Yahoo does not know the symbol or its answer does not parse."""
        params = {"range": range_, "interval": interval, "events": "div,splits", "includePrePost": "false"}
        resp, fetch_id = self.fetch("GET", CHART_URL.format(symbol=symbol), params=params, allow_status=(404,))
        if resp.status == 404:  # an unknown or delisted symbol: the others still count
            self.warn(f"{symbol}: ukjent for Yahoo (HTTP 404)")
            return None
        try:
            bars, dividends, splits = parse_chart(resp.json())
        except ValueError as exc:
            self.warn(f"{symbol}: {exc}")
            return None
        self.save("price_bars", bars, fetch_id)
        self.save("dividends", self._unsettled(symbol, dividends), fetch_id)
        stored = self.store.upsert("splits", splits, fetch_id=fetch_id)
        self.summary.add("splits", stored)
        return stored.inserted

    def _unfinished(self, now: datetime) -> set[str]:
        """The symbols whose daily bars are not all on their latest split's basis yet: a split that changes the
        shares, with its ex-date in the last ``SPLIT_WINDOW``, and a bar before it in that window not seen since the
        split was first stored. The year fetched after a new split rewrites them, so a share is here when that fetch
        failed, or when its split was stored before splits were followed by a year's fetch (December 2026). A bar
        Yahoo no longer lists is never seen again, so its share stays here, at one request a run, until the bar leaves
        the window."""
        s, p = self.store.table("splits"), self.store.table("price_bars")
        since = int((now - SPLIT_WINDOW).timestamp())
        rows = self.store.query(
            select(s.c.symbol).distinct().join(p, p.c.symbol == s.c.symbol)
            .where(s.c.ts > since, s.c.numerator > 0, s.c.denominator > 0, s.c.numerator != s.c.denominator,
                   p.c.interval == "1d", p.c.ts >= since, p.c.ts < s.c.ts, p.c.last_seen_at < s.c.first_seen_at))
        return {r["symbol"] for r in rows}

    def _unsettled(self, symbol: str, dividends: list[dict]) -> list[dict]:
        """The dividend events to store: all but those already stored ``DIVIDEND_SETTLES`` after their ex-date."""
        cutoff = (utcnow() - DIVIDEND_SETTLES).date()
        if not any(date.fromisoformat(d["ex_date"]) < cutoff for d in dividends):
            return dividends
        t = self.store.table("dividends")
        settled = {r["ts"] for r in self.store.query(select(t.c.ts).where(t.c.symbol == symbol,
                                                                         t.c.ex_date < cutoff))}
        return [d for d in dividends if d["ts"] not in settled]


class SectorCollector(Collector):
    """Each share's sector and industry, from Yahoo's search, so the advisor can cap how many of its picks come from
    one sector. A share is looked up again only after ``SECTOR_MAX_AGE``, and at most ``limit`` a run, so the
    first fill spreads over a few nights. A share Yahoo does not list is stored without a sector, and tried again
    after the same time.

    A share whose sector is known keeps it when a lookup finds none (Yahoo's search misses it now and then, or
    lists it without a sector): a miss says nothing about the sector having changed, and a blank would lift the
    advisor's cap on one sector for the share (``features._add_sectors``) until the next lookup. The kept sector is
    written back, so the share waits ``SECTOR_MAX_AGE`` like any other looked up: the sector it has is as good as
    before, and a share the search has stopped listing would otherwise take a lookup and a warning every night."""
    source = "yahoo-sektor"

    def run(self, *, symbols: Iterable[str], limit: int | None = None, now: datetime | None = None) -> RunSummary:
        now = now or utcnow()
        t = self.store.table("sectors")
        fresh = {r["symbol"] for r in self.store.query(select(t.c.symbol).where(t.c.last_seen_at >= now - SECTOR_MAX_AGE))}
        known = {r["symbol"]: (r["sector"], r["industry"]) for r in self.store.query(
            select(t.c.symbol, t.c.sector, t.c.industry).where(t.c.sector.is_not(None)))}
        todo = [s for s in dict.fromkeys(symbols) if s not in fresh]
        for symbol in todo[:limit] if limit else todo:
            resp, fetch_id = self.fetch("GET", SEARCH_URL, params={"q": symbol, "quotesCount": 5, "newsCount": 0},
                                        allow_status=(404,))
            found = parse_sector(resp.json(), symbol) if resp.status == 200 else None
            sector, industry = found or (None, None)
            if sector is None and symbol in known:
                sector, industry = known[symbol]
                self.warn(f"{symbol}: {'ikke' if found is None else 'uten sektor'} i Yahoos søk, beholder sektoren "
                          f"{sector}")
            elif found is None:
                self.warn(f"{symbol}: ikke i Yahoos søk")
            self.save("sectors", [{"symbol": symbol, "sector": sector, "industry": industry}], fetch_id)
        return self.summary


class PaperPricesCollector(YahooCollector):
    """The play-money account's stocks during the day (``advisor.paper.watched_symbols``): the same bars, logged
    apart from the nightly prices for every share, so those keep their own time on the Data page."""
    source = "lekepenger-kurser"


def universe_symbols(store: Store, countries: Iterable[str], limit: int | None = None) -> list[str]:
    """Yahoo symbols for tradable shares in the stored Nordnet universe."""
    t = store.table("instruments")
    rows = store.query(
        select(t.c.symbol, t.c.exchange_country)
        .where(t.c.is_tradable.is_(True), t.c.exchange_country.in_(list(countries)))
        .order_by(t.c.instrument_id)
    )
    symbols = [yahoo_symbol(r["symbol"], r["exchange_country"]) for r in rows if r["symbol"]]
    return symbols[:limit] if limit else symbols
