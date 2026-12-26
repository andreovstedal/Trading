"""B5's inputs, cached on disk so a second run needs no network (``--offline``).

* **Yahoo** daily bars for the five coins and NOK=X, fetched as B3's ``data.Downloader`` fetches them (the chart API
  with ``period1``/``period2`` and ``interval=1d``) but with a browser User-Agent and 3 s between requests. Two sets:
  ``b3/yahoo/`` with B3's own ``period2`` (8 October 2026 00:00 UTC), for the reproduction, and ``b5/yahoo/`` to
  24 December 2026 00:00 UTC, so the last bar is 23 December. Kept as the raw JSON and parsed with the project's
  parser (``collectors.yahoo.parse_chart``), which also gives the day's high.
* **Coin Metrics** ``csv/btc.csv`` (B3's holdout source), fetched again into ``b3/coinmetrics/btc.csv``.
* **Funding**, the researchers' downloads of 24 December 2026, kept gzipped in ``data/`` (``SOURCE``; see
  ``data/README.md``): Binance's USDⓈ-M archive, OKX's USDT swaps and Kraken's PF_ perpetuals. They are unpacked
  into ``funding/`` in the cache the first time, even offline, since they are part of the repository.
"""

from __future__ import annotations

import csv
import gzip
import json
import logging
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
B3 = HERE.parent / "b3_crypto"
sys.path.insert(0, str(B3))

import data  # noqa: E402  (B3's)

from nordic_signals.http import PoliteClient  # noqa: E402

log = logging.getLogger("b5.inputs")

BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0 Safari/537.36")
YAHOO_GAP = {"query1.finance.yahoo.com": 3.0, "query2.finance.yahoo.com": 3.0}
SOURCE = Path(__file__).resolve().parent / "data"  # the researchers' downloads of 24 Dec 2026, gzipped
FUNDING_FILES = ("funding_binance.csv", "funding_okx.csv", "funding_kraken.csv")
PERIOD2_B5 = int(datetime(2026, 12, 24, tzinfo=timezone.utc).timestamp())  # bars to 23 December 2026


class Fetcher(data.Downloader):
    """B3's downloader with a browser User-Agent and 3 s between Yahoo requests (B3's own client sends the
    project's User-Agent at one request a second)."""

    @property
    def client(self) -> PoliteClient:
        if self._client is None:
            self._client = PoliteClient(user_agent=BROWSER_UA, min_interval=1.0, host_intervals=YAHOO_GAP,
                                        max_retries=5, backoff_base=5.0, max_backoff=120.0)
        return self._client

    def yahoo_b5(self, symbol: str) -> list[dict]:
        """Daily bars from 2010 to 23 December 2026, B3's request with a later ``period2``."""
        def fetch() -> bytes:
            self.network_requests += 1
            params = {"period1": data.PERIOD1, "period2": PERIOD2_B5, "interval": "1d", "includePrePost": "false"}
            return self.client.get(data.CHART_URL.format(symbol=symbol), params=params).body


        body = self._cached(self.cache / "yahoo" / f"{symbol}.json", fetch)
        bars, _, _ = data.parse_chart(json.loads(body))
        if bars and bars[0]["interval"] != "1d":
            raise ValueError(f"{symbol}: Yahoo sent {bars[0]['interval']} bars, not daily")
        return bars


def bars_by_day(bars: list[dict], last: date) -> dict[date, dict]:
    """Yahoo's crypto bars by UTC day, up to ``last``."""
    out = {}
    for b in bars:
        day = datetime.fromtimestamp(b["ts"], timezone.utc).date()
        if day <= last and b["close"] and b["close"] > 0:
            out[day] = b
    return out


def copy_funding(cache: Path, offline: bool) -> dict[str, str]:
    """The funding files in the cache, unpacked from ``data/`` the first time (offline too: they are in the
    repository, so no download is involved)."""
    out = {}
    for name in FUNDING_FILES:
        dest = cache / "funding" / name
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with gzip.open(SOURCE / f"{name}.gz", "rb") as src, dest.open("wb") as f:
                shutil.copyfileobj(src, f)
            log.info("unpacked %s", name)
        out[name] = str(dest)
    return out


def binance(path: Path, symbols: dict[str, str]) -> dict[str, list[tuple[datetime, float]]]:
    """Binance's USDⓈ-M funding events by coin, de-duplicated by minute: (time, rate)."""
    want = {sym: coin for coin, sym in symbols.items()}
    seen: dict[str, dict[datetime, float]] = {c: {} for c in symbols}
    with path.open() as f:
        for r in csv.DictReader(f):
            if r["market"] != "um" or r["symbol"] not in want:
                continue
            t = datetime.fromisoformat(r["time_utc"]).replace(second=0, microsecond=0)
            seen[want[r["symbol"]]].setdefault(t, float(r["funding_rate"]))
    return {c: sorted(v.items()) for c, v in seen.items()}


def okx(path: Path, symbols: dict[str, str], first: date, last: date) -> dict[str, list[tuple[datetime, float]]]:
    """OKX's USDT-swap funding events by coin from ``first`` to ``last`` (UTC days), de-duplicated by minute."""
    want = {sym: coin for coin, sym in symbols.items()}
    seen: dict[str, dict[datetime, float]] = {c: {} for c in symbols}
    with path.open() as f:
        for r in csv.DictReader(f):
            if r["instrument"] not in want:
                continue
            t = datetime.fromisoformat(r["time_utc"]).replace(second=0, microsecond=0)
            if first <= t.date() <= last:
                seen[want[r["instrument"]]].setdefault(t, float(r["funding_rate"]))
    return {c: sorted(v.items()) for c, v in seen.items()}


def kraken(path: Path, symbols: dict[str, str]) -> dict[str, list[tuple[datetime, float]]]:
    """Kraken's hourly ``relativeFundingRate`` by coin (a short receives it when positive)."""
    want = {sym: coin for coin, sym in symbols.items()}
    out: dict[str, dict[datetime, float]] = {c: {} for c in symbols}
    with path.open() as f:
        for r in csv.DictReader(f):
            if r["symbol"] in want and r["relativeFundingRate"]:
                t = datetime.fromisoformat(r["time_utc"].replace("Z", "+00:00"))
                out[want[r["symbol"]]].setdefault(t, float(r["relativeFundingRate"]))
    return {c: sorted(v.items()) for c, v in out.items()}


def daily(events: list[tuple[datetime, float]]) -> dict[date, float]:
    """Funding events summed by UTC day."""
    out: dict[date, float] = {}
    for t, rate in events:
        d = t.astimezone(timezone.utc).date()
        out[d] = out.get(d, 0.0) + rate
    return out


def days(first: date, last: date):
    d = first
    while d <= last:
        yield d
        d += timedelta(days=1)
