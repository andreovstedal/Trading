"""B5: would B3's trend rules earn more going short below their line? As pre-registered on 26 December 2026
(``research/PREREGISTRATION.md``, section B5, commit c12578d).

Run:  .venv/bin/python research/b5_shorts/b5.py [--cache DIR] [--offline] [--out DIR] [--no-reproduce]

First the reproduction (``reproduce``): B3's own code, on data fetched again, must give B3's results to 7 October
2026, and so must the twins on B5's own download (``twin_check``); the run stops otherwise (``gate``). Then the six long/short rules (``shortbook``) against their long/cash twins (B3's rules re-run to 23 December
2026 with B3's ``engine``) and buy and hold, in the four readings (losses refunded or carried forward; funding as
paid or pay only), the holdout, the deflated Sharpe ratio for 14 trials, and what the pre-registration reports
beside the bar; the checks and what the check of 26 December 2026 changed (``checks``). Writes results.json and
results.md next to this file.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from statistics import fmean, median

HERE = Path(__file__).resolve().parent
B3DIR = HERE.parent / "b3_crypto"
sys.path.insert(0, str(B3DIR))
sys.path.insert(0, str(HERE))

import b3  # noqa: E402  (B3's script, for its constants)
import data  # noqa: E402  (B3's)
import engine  # noqa: E402  (B3's)
import stats  # noqa: E402  (B3's)

import checks  # noqa: E402
import inputs  # noqa: E402
import reproduce  # noqa: E402
import shortbook  # noqa: E402

log = logging.getLogger("b5")

CACHE = Path.home() / ".cache" / "nordic-signals" / "b5"  # downloads; the funding files come from data/
LAST = date(2026, 12, 23)  # the close of 23 December 2026
BINANCE_LAST = date(2026, 11, 30)  # the archive's last day; OKX from the day after
BINANCE = {"BTC": "BTCUSDT", "ETH": "ETHUSDT", "XRP": "XRPUSDT", "ADA": "ADAUSDT", "SOL": "SOLUSDT"}
OKX = {"BTC": "BTC-USDT-SWAP", "ETH": "ETH-USDT-SWAP", "XRP": "XRP-USDT-SWAP", "ADA": "ADA-USDT-SWAP",
       "SOL": "SOL-USDT-SWAP"}
KRAKEN = {"BTC": "PF_XBTUSD", "ETH": "PF_ETHUSD", "XRP": "PF_XRPUSD", "ADA": "PF_ADAUSD", "SOL": "PF_SOLUSD"}
WEIGHTS, SPREADS, PERIODS, HOLDOUT = b3.WEIGHTS, b3.SPREADS, b3.PERIODS, b3.HOLDOUT
WINDOW_MONTHS = b3.WINDOW_MONTHS
WINDOWS_LAST_START = date(2023, 12, 1)  # 66 windows, July 2018 to December 2023
HOLDOUT_CARRY = 0.10  # a year, paid by the holdout's short
TRIALS = 14  # B3's 8 rules re-run to 23 December, and the 6 long/short rules
SHORT_RULES = tuple(r for r in engine.RULES if r.kind in ("sma", "mom"))
HALF = engine.RULES[3]  # the 200-day average, for the half-short line
READINGS = (("refund", "as paid"), ("carry", "as paid"), ("refund", "pay only"), ("carry", "pay only"))
HINDSIGHT = {"Dec 2017 – Dec 2018": (date(2017, 12, 1), date(2018, 12, 31)),
             "Nov 2021 – Nov 2022": (date(2021, 11, 1), date(2022, 11, 30)),
             "Oct 2025 – 23 Dec 2026": (date(2025, 10, 1), LAST),
             "the account, 6 Oct – 23 Dec 2026": (date(2026, 10, 6), LAST)}


def ls_name(rule: engine.Rule, ratio: float = 1.0) -> str:
    return f"{rule.name}, {'half-short' if ratio < 1 else 'long/short'}"


# Data

def load(cache: Path, offline: bool) -> dict:
    """Prices to 23 December 2026 (closes and highs), the holdout, USD/NOK, and the funding by coin and day."""
    f5 = inputs.Fetcher(cache / "b5", offline=offline)
    f3 = inputs.Fetcher(cache / "b3", offline=offline)
    try:
        series, highs, info = {}, {}, {}
        for coin, symbol in b3.YAHOO.items():
            bars = inputs.bars_by_day(f5.yahoo_b5(symbol), LAST)
            closes = {d: float(b["close"]) for d, b in bars.items()}
            filled, gaps = data.fill(closes)
            series[coin] = engine.Series(filled)
            highs[coin] = {d: max(float(b["high"] or b["close"]), float(b["close"])) for d, b in bars.items()}
            info[symbol] = data.describe(closes) | {"days_filled": len(gaps), "source": "Yahoo, interval=1d"}
        cm = data.coinmetrics_closes(f3.coinmetrics_btc(), date(2009, 1, 1), HOLDOUT[1])
        filled, gaps = data.fill(cm)
        btc = engine.Series(filled)
        info["BTC (holdout)"] = data.describe(cm) | {"days_filled": len(gaps), "source": "Coin Metrics, PriceUSD"}
        usdnok = data.fx_closes(f5.yahoo_b5(b3.FX), LAST)
        info[b3.FX] = data.describe(usdnok) | {"source": "Yahoo, interval=1d (the NOK run only)"}
        files = inputs.copy_funding(cache, offline)
        info["network_requests"] = f5.network_requests + f3.network_requests
    finally:
        f5.close()
        f3.close()
    binance = inputs.binance(Path(files["funding_binance.csv"]), BINANCE)
    okx = inputs.okx(Path(files["funding_okx.csv"]), OKX, BINANCE_LAST + timedelta(days=1), LAST)
    kraken = inputs.kraken(Path(files["funding_kraken.csv"]), KRAKEN)
    funding: dict[str, dict[date, tuple[float, float]]] = {}
    for coin in WEIGHTS:
        events = [(t, r) for t, r in binance[coin] if t.date() <= BINANCE_LAST] + okx[coin]
        days: dict[date, list[float]] = {}
        for t, r in events:
            pn = days.setdefault(t.date(), [0.0, 0.0])
            pn[0 if r > 0 else 1] += r
        funding[coin] = {d: (p, n) for d, (p, n) in days.items()}
        ev = [t for t, _ in binance[coin] if t.date() <= BINANCE_LAST]
        quick = [(b, (b - a).total_seconds() / 3600) for a, b in zip(ev, ev[1:]) if b - a < timedelta(hours=8)]
        info[f"funding {coin}"] = {
            "binance_events_within_8_hours": {"events": len(quick), "first": quick[0][0].isoformat() if quick else None,
                                              "last": quick[-1][0].isoformat() if quick else None,
                                              "hours": sorted({h for _, h in quick})},
            "binance_lowest_rate": min(r for t, r in binance[coin] if t.date() <= BINANCE_LAST),
            "binance": BINANCE[coin], "binance_first": binance[coin][0][0].isoformat(),
            "binance_events": sum(1 for t, _ in binance[coin] if t.date() <= BINANCE_LAST),
            "okx": OKX[coin], "okx_events": len(okx[coin]),
            "okx_first": okx[coin][0][0].isoformat() if okx[coin] else None,
            "okx_last": okx[coin][-1][0].isoformat() if okx[coin] else None}
    return {"series": series, "highs": highs, "btc": btc, "usdnok": usdnok, "funding": funding,
            "binance": binance, "okx": okx, "kraken": kraken, "info": info}


# Runs

def twin_set(rule: engine.Rule, series: dict, weights: dict, spreads: dict, start: date, end: date) -> dict:
    """B3's book (``engine.run``): with tax, losses refunded or carried forward, and before tax."""
    return {"refund": engine.run(rule, series, weights, spreads, start, end),
            "carry": engine.run(rule, series, weights, spreads, start, end, losses="carry"),
            "pre": engine.run(rule, series, weights, spreads, start, end, tax=False)}


def ls_set(rule: engine.Rule, series: dict, weights: dict, spreads: dict, start: date, end: date, *,
           highs: dict | None, funding: dict, carry: float = 0.0, ratio: float = 1.0, usd: dict | None = None,
           fx: engine.Series | None = None, pooled: bool = True, pre: bool = True,
           book: type[shortbook.ShortBook] | None = None) -> dict:
    """The long/short book in the four readings, and before tax in both funding readings. With a carry (the
    holdout) the two funding readings are the same book."""
    out = {}
    modes = ("as paid",) if carry else ("as paid", "pay only")
    for mode in modes:
        kw = {"highs": highs, "funding": funding, "mode": mode, "carry": carry, "ratio": ratio, "usd": usd, "fx": fx,
              "pooled": pooled, "book_class": book}
        for losses in ("refund", "carry"):
            out[f"{losses}/{mode}"] = shortbook.run(rule, series, weights, spreads, start, end, losses=losses, **kw)
        if pre:
            out[f"pre/{mode}"] = shortbook.run(rule, series, weights, spreads, start, end, tax=False, **kw)
    if carry:
        out |= {k.replace("as paid", "pay only"): v for k, v in out.items()}
    return out


def windows() -> list[date]:
    out, start = [], PERIODS["from 2018-07"]
    while start <= WINDOWS_LAST_START:
        assert engine.add_months(start, WINDOW_MONTHS) - timedelta(days=1) <= LAST
        out.append(start)
        start = engine.add_months(start, 1)
    return out


def window_end(start: date) -> date:
    return engine.add_months(start, WINDOW_MONTHS) - timedelta(days=1)


_D: dict = {}


def _init(cache: str) -> None:
    _D.update(load(Path(cache), offline=True))
    _D["nok"] = in_nok(_D["series"], _D["usdnok"])


def in_nok(series: dict, usdnok: dict) -> tuple[dict, engine.Series]:
    """The coins' closes in NOK (times the last USD/NOK close on or before the day, as B3's NOK run), and USD/NOK."""
    fx = engine.Series(data.fill(usdnok)[0])
    return {c: engine.Series({d: s.close(d) * fx.on_or_before(d) for d in s.days if d >= fx.first})
            for c, s in series.items()}, fx


def window_job(start: date) -> dict:
    """One 3-year window: net returns a year after tax, by book and reading; the same in NOK (the NOK run, beside the
    bar), with each short's collateral banded on its own (exploratory), with no transfer cost (exploratory) and with
    the long/short book as it was before the check of 26 December (``checks.BeforeCheck``)."""
    S, H, F = _D["series"], _D["highs"], _D["funding"]
    nok, fx = _D["nok"]
    end = window_end(start)
    out: dict = {"usd": {}, "nok": {}, "per_coin": {}, "no_transfer": {}}
    for label, ser, kw in (("usd", S, {}), ("nok", nok, {"usd": S, "fx": fx})):
        out[label]["Buy and hold"] = {k: engine.run(engine.HOLD, ser, WEIGHTS, SPREADS, start, end, losses=k).cagr()
                                      for k in ("refund", "carry")}
        for rule in SHORT_RULES:
            out[label][rule.name] = {k: engine.run(rule, ser, WEIGHTS, SPREADS, start, end, losses=k).cagr()
                                     for k in ("refund", "carry")}
            res = ls_set(rule, ser, WEIGHTS, SPREADS, start, end, highs=H, funding=F, pre=False, **kw)
            out[label][ls_name(rule)] = {k: r.cagr() for k, r in res.items()}
        res = ls_set(HALF, ser, WEIGHTS, SPREADS, start, end, highs=H, funding=F, ratio=0.5, pre=False, **kw)
        out[label][ls_name(HALF, 0.5)] = {k: r.cagr() for k, r in res.items()}
    for rule in SHORT_RULES:
        res = ls_set(rule, S, WEIGHTS, SPREADS, start, end, highs=H, funding=F, pooled=False, pre=False)
        out["per_coin"][ls_name(rule)] = {k: r.cagr() for k, r in res.items()}
    with no_transfer_cost():
        out["no_transfer"] = {ls_name(rule): {"refund/as paid": shortbook.run(
            rule, S, WEIGHTS, SPREADS, start, end, highs=H, funding=F).cagr()} for rule in SHORT_RULES}
    before = checks.before_class(checks.VARIANTS["before the check"])
    for label, ser, kw in (("before_check", S, {}), ("before_check_nok", nok, {"usd": S, "fx": fx})):
        out[label] = {ls_name(rule): {k: r.cagr() for k, r in ls_set(
            rule, ser, WEIGHTS, SPREADS, start, end, highs=H, funding=F, pre=False, book=before, **kw).items()}
            for rule in SHORT_RULES}
    return out


class no_transfer_cost:
    """Exploratory: moving money between Firi and Kraken free (``shortbook.TRANSFER`` = 0) inside the block."""

    def __enter__(self) -> None:
        self.saved = shortbook.TRANSFER
        shortbook.TRANSFER = 0.0

    def __exit__(self, *exc: object) -> None:
        shortbook.TRANSFER = self.saved


def no_transfer_block(D: dict, wins: list[dict], per: dict, hol: dict) -> dict:
    """Exploratory: the bar's tests in the refund/as-paid reading with no cost for moving money, against the same
    twins and buy and hold: does the 0.5 % each way decide anything?"""
    S, H, F = D["series"], D["highs"], D["funding"]
    btc = {"BTC": D["btc"]}
    wmed = window_medians(wins, "no_transfer")
    out: dict = {}
    with no_transfer_cost():
        for rule in SHORT_RULES:
            name = ls_name(rule)
            p = {label: shortbook.run(rule, S, WEIGHTS, SPREADS, start, LAST, highs=H, funding=F).cagr()
                 for label, start in PERIODS.items()}
            h = shortbook.run(rule, btc, {"BTC": 1.0}, {"BTC": SPREADS["BTC"]}, *HOLDOUT, carry=HOLDOUT_CARRY).cagr()
            best = {label: max(per[label][rule.name]["net_cagr"]["refund"], per[label][HOLD_NAME]["net_cagr"]["refund"])
                    for label in PERIODS}
            out[name] = {"periods": p, "windows_median": wmed[name]["refund/as paid"], "holdout": h,
                         "beats_twin": {"test1": all(p[k] > per[k][rule.name]["net_cagr"]["refund"] for k in PERIODS),
                                        "test2": wmed[name]["refund/as paid"] > wins_twin(wins, rule.name),
                                        "test3": h > hol[rule.name]["net_cagr"]["refund"]},
                         "test1": all(p[k] > best[k] for k in PERIODS)}
    return out


HOLD_NAME = "Buy and hold"


def wins_twin(wins: list[dict], name: str) -> float:
    return median(w["usd"][name]["refund"] for w in wins)


# Summaries

def costs(r: engine.Result) -> dict:
    mean_value = fmean(v for _, v in r.curve)
    out = {"trades_per_year": r.trades / r.years, "firi_costs_per_year": (r.fees + r.spread) / mean_value / r.years,
           "firi_fees": r.fees, "firi_spread": r.spread, "mean_value": mean_value}
    if isinstance(r, shortbook.ShortResult):
        out |= {"kraken_costs_per_year": (r.short_fees + r.short_spread) / mean_value / r.years,
                "transfers_per_year": r.transfers / mean_value / r.years,
                "funding_received_per_year": r.funding_received / mean_value / r.years,
                "funding_paid_per_year": r.funding_paid / mean_value / r.years,
                "kraken_fees": r.short_fees, "kraken_spread": r.short_spread, "transfers": r.transfers,
                "funding_received": r.funding_received, "funding_paid": r.funding_paid,
                "liquidations": len(r.liquidations), "collateral_lost": sum(x["collateral_before"]
                                                                            for x in r.liquidations),
                "short_coin_days_per_year": r.short_days / r.years, "overdrawn": len(r.overdrawn)}
    out["costs_per_year"] = out["firi_costs_per_year"] + out.get("kraken_costs_per_year", 0.0) \
        + out.get("transfers_per_year", 0.0)
    return out


def twin_summary(rr: dict) -> dict:
    r, pre, carry = rr["refund"], rr["pre"], rr["carry"]
    return {"start": r.start.isoformat(), "end": r.end.isoformat(), "years": r.years,
            "net_cagr": {"refund": r.cagr(), "carry": carry.cagr()}, "pre_tax_cagr": pre.cagr(after_tax=False),
            "final_after_tax": {"refund": r.after_tax, "carry": carry.after_tax}, "final_pre_tax": pre.pre_tax,
            "tax_paid": {"refund": r.tax_paid, "carry": carry.tax_paid}, "max_drawdown": pre.max_drawdown(),
            **costs(pre), "settlements": {"refund": r.settlements, "carry": carry.settlements}}


def ls_summary(rr: dict) -> dict:
    keys = [k for k in rr if not k.startswith("pre/")]
    pre = rr.get("pre/as paid")
    out = {"start": rr[keys[0]].start.isoformat(), "end": rr[keys[0]].end.isoformat(), "years": rr[keys[0]].years,
           "net_cagr": {k: rr[k].cagr() for k in keys}, "final_after_tax": {k: rr[k].after_tax for k in keys},
           "tax_paid": {k: rr[k].tax_paid for k in keys}, "settlements": {k: rr[k].settlements for k in keys}}
    if pre:
        out |= {"pre_tax_cagr": {m: rr[f"pre/{m}"].cagr(after_tax=False) for m in ("as paid", "pay only")
                                 if f"pre/{m}" in rr},
                "final_pre_tax": pre.pre_tax, "max_drawdown": pre.max_drawdown(),
                "max_drawdown_pay_only": rr["pre/pay only"].max_drawdown() if "pre/pay only" in rr else None,
                **costs(pre), "liquidation_list": pre.liquidations,
                "by_year": {str(y): v for y, v in sorted(pre.by_year.items())},
                "pay_only": costs(rr["pre/pay only"]) if "pre/pay only" in rr else None}
    return out


def by_year(a: engine.Result, b: engine.Result) -> dict:
    """``a`` minus ``b`` (the short leg: long/short minus its twin), in daily log returns before tax, by calendar
    year and over the whole run: 365 x mean and its standard error 365 x sd / sqrt(T) (days taken as independent)."""
    assert [d for d, _ in a.curve] == [d for d, _ in b.curve]
    days = [d for d, _ in a.curve][1:]
    ra, rb = a.daily_returns(), b.daily_returns()
    out: dict = {}
    for year in sorted({d.year for d in days}):
        idx = [i for i, d in enumerate(days) if d.year == year]
        if len(idx) < 3:
            continue
        xa, xb = [ra[i] for i in idx], [rb[i] for i in idx]
        if all(abs(math.log1p(x) - math.log1p(y)) < 1e-15 for x, y in zip(xa, xb)):  # never short that year
            diff = {"per_year": 0.0, "se": 0.0, "t": None}
        else:
            diff = stats.difference(xa, xb)
        total = math.exp(sum(math.log1p(ra[i]) - math.log1p(rb[i]) for i in idx)) - 1
        out[str(year)] = diff | {"days": len(idx), "total": total}
    out["all"] = stats.difference(ra, rb) | {"days": len(ra)}
    return out


def periods_block(D: dict) -> tuple[dict, dict]:
    """Test 1: the two periods, every book. Returns the summaries and the raw results (for the DSR and the legs)."""
    S, H, F = D["series"], D["highs"], D["funding"]
    raw: dict = {}
    out: dict = {}
    for label, start in PERIODS.items():
        res: dict = {"Buy and hold": twin_set(engine.HOLD, S, WEIGHTS, SPREADS, start, LAST)}
        for rule in engine.RULES:
            res[rule.name] = twin_set(rule, S, WEIGHTS, SPREADS, start, LAST)
        for rule in SHORT_RULES:
            res[ls_name(rule)] = ls_set(rule, S, WEIGHTS, SPREADS, start, LAST, highs=H, funding=F)
        res[ls_name(HALF, 0.5)] = ls_set(HALF, S, WEIGHTS, SPREADS, start, LAST, highs=H, funding=F, ratio=0.5)
        raw[label] = res
        out[label] = {k: (ls_summary(v) if "pre/as paid" in v else twin_summary(v)) for k, v in res.items()}
    return out, raw


def holdout_block(D: dict) -> tuple[dict, dict]:
    btc = {"BTC": D["btc"]}
    w, sp = {"BTC": 1.0}, {"BTC": SPREADS["BTC"]}
    res: dict = {"Buy and hold": twin_set(engine.HOLD, btc, w, sp, *HOLDOUT)}
    for rule in SHORT_RULES:
        res[rule.name] = twin_set(rule, btc, w, sp, *HOLDOUT)
        res[ls_name(rule)] = ls_set(rule, btc, w, sp, *HOLDOUT, highs=None, funding={}, carry=HOLDOUT_CARRY)
    res[ls_name(HALF, 0.5)] = ls_set(HALF, btc, w, sp, *HOLDOUT, highs=None, funding={}, carry=HOLDOUT_CARRY,
                                     ratio=0.5)
    return {k: (ls_summary(v) if "pre/as paid" in v else twin_summary(v)) for k, v in res.items()}, res


def reading_value(entry: dict, reading: str) -> float:
    """A book's net return a year in a reading ("refund/as paid" ...); the twin and buy and hold have no funding."""
    return entry[reading] if reading in entry else entry[reading.split("/")[0]]


def window_medians(wins: list[dict], currency: str) -> dict:
    names = list(wins[0][currency])
    out = {}
    for n in names:
        readings = list(wins[0][currency][n])
        out[n] = {k: median(w[currency][n][k] for w in wins) for k in readings}
    return out


def bar_block(per: dict, wmed: dict, hol: dict, dsr: dict) -> dict:
    bar = {}
    for rule in SHORT_RULES:
        name = ls_name(rule)
        b: dict = {"dsr": dsr[name]["dsr"], "dsr_ok": dsr[name]["dsr"] >= 0.95}
        for reading in (f"{lo}/{mo}" for lo, mo in READINGS):
            def beats(table: dict, key: str, ls: str, twin: str) -> dict:
                x = reading_value(table[ls], key)
                return {"twin": x > reading_value(table[twin], key),
                        "hold": x > reading_value(table["Buy and hold"], key)}
            t1 = {label: beats({k: v["net_cagr"] for k, v in per[label].items()}, reading, name, rule.name)
                  for label in PERIODS}
            t2 = beats(wmed, reading, name, rule.name)
            t3 = beats({k: v["net_cagr"] for k, v in hol.items()}, reading, name, rule.name)
            ok1 = all(all(x.values()) for x in t1.values())
            b[reading] = {"test1_periods": t1, "test2_windows": t2, "test3_holdout": t3, "test1": ok1,
                          "test2": all(t2.values()), "test3": all(t3.values()),
                          "passes": ok1 and all(t2.values()) and all(t3.values())}
        b["clears"] = all(b[f"{lo}/{mo}"]["passes"] for lo, mo in READINGS) and b["dsr_ok"]
        bar[name] = b
    return bar


def hindsight_block(D: dict) -> dict:
    S, H, F = D["series"], D["highs"], D["funding"]
    out: dict = {}
    for label, (start, end) in HINDSIGHT.items():
        res: dict = {"Buy and hold": twin_set(engine.HOLD, S, WEIGHTS, SPREADS, start, end)}
        row: dict = {"start": start.isoformat(), "end": end.isoformat(), "books": {}}
        for rule in SHORT_RULES:
            res[rule.name] = twin_set(rule, S, WEIGHTS, SPREADS, start, end)
            res[ls_name(rule)] = ls_set(rule, S, WEIGHTS, SPREADS, start, end, highs=H, funding=F)
        res[ls_name(HALF, 0.5)] = ls_set(HALF, S, WEIGHTS, SPREADS, start, end, highs=H, funding=F, ratio=0.5)
        for name, rr in res.items():
            if "pre/as paid" in rr:
                row["books"][name] = {"pre_tax": rr["pre/as paid"].pre_tax / engine.START - 1,
                                      "pre_tax_pay_only": rr["pre/pay only"].pre_tax / engine.START - 1,
                                      "after_tax_refund": rr["refund/as paid"].after_tax / engine.START - 1,
                                      "liquidations": len(rr["pre/as paid"].liquidations),
                                      "max_drawdown": rr["pre/as paid"].max_drawdown()}
            else:
                row["books"][name] = {"pre_tax": rr["pre"].pre_tax / engine.START - 1,
                                      "after_tax_refund": rr["refund"].after_tax / engine.START - 1,
                                      "max_drawdown": rr["pre"].max_drawdown()}
        out[label] = row
    return out


def dsr_block(raw: dict, ls_key: str = "pre/as paid", names: dict | None = None) -> dict:
    """The deflated Sharpe ratio for 14 trials: B3's 8 rules re-run to 23 December and the 6 long/short rules,
    daily returns from July 2018, after costs and funding as paid, before tax. The half-short is measured against
    the same SR0 but is not a trial."""
    names = names or {ls_name(r): ls_name(r) for r in SHORT_RULES}
    returns = {r.name: raw[r.name]["pre"].daily_returns() for r in engine.RULES}
    returns |= {key: raw[src][ls_key].daily_returns() for key, src in names.items()}
    assert len(returns) == TRIALS
    out = stats.deflated(returns)
    sr0 = next(iter(out.values()))["sr0"]
    half = stats.moments(raw[ls_name(HALF, 0.5)][ls_key].daily_returns())
    out[ls_name(HALF, 0.5)] = half | {"sr_annual": half["sr"] * math.sqrt(365), "sr0": sr0,
                                      "sr0_annual": sr0 * math.sqrt(365), "psr0": stats.psr(half, 0.0),
                                      "dsr": stats.psr(half, sr0), "trial": False}
    hold = stats.moments(raw["Buy and hold"]["pre"].daily_returns())
    out["Buy and hold"] = hold | {"sr_annual": hold["sr"] * math.sqrt(365), "trial": False}
    return out


def legs_block(raw: dict) -> dict:
    """Each rule's short leg alone: long/short (as paid, before tax) minus its twin, by calendar year."""
    out = {ls_name(r): by_year(raw[ls_name(r)]["pre/as paid"], raw[r.name]["pre"]) for r in SHORT_RULES}
    out[ls_name(HALF, 0.5)] = by_year(raw[ls_name(HALF, 0.5)]["pre/as paid"], raw[HALF.name]["pre"])
    return out


def cut(series: dict, last: date) -> dict:
    return {c: engine.Series({d: v for d, v in zip(s.days, s.values) if d <= last}) for c, s in series.items()}


def twin_check(D: dict, cache: Path, offline: bool) -> dict:
    """The gate before any short is added: the twins to 7 October 2026 on B5's own download (to 23 December) must
    have the same closes as B3's request and give B3's results.json exactly: the two periods (seven numbers a book),
    the 64 windows (both readings, every book), the holdout and the DSR of B3's 8 rules. Compared with floats summed
    as Python 3.11 sums them (as B3 ran; ``reproduce.python311_sum``), which is the gate, and for information as this
    Python sums them."""
    committed = json.loads((B3DIR / "results.json").read_text())
    last = b3.LAST
    f3 = inputs.Fetcher(cache / "b3", offline=offline)
    try:
        b3_closes = {c: data.yahoo_closes(f3.yahoo(sym), last) for c, sym in b3.YAHOO.items()}
    finally:
        f3.close()
    S = cut(D["series"], last)
    same_closes = {c: dict(zip(S[c].days, S[c].values)) == b3_closes[c] for c in S}
    with reproduce.python311_sum():
        exact = twin_numbers(S, D["btc"], committed, last)
    here = twin_numbers(S, D["btc"], committed, last)
    out = {"last": last.isoformat(), "same_closes_as_b3_request": same_closes,
           "researchers_download": researchers_download(cache),
           "python_3_11_sum": compared(exact), "this_python": compared(here)}
    out["holds"] = all(same_closes.values()) and out["python_3_11_sum"]["identical"] == len(exact)
    return out


def twin_numbers(S: dict, btc: engine.Series, committed: dict, last: date) -> list[tuple[str, float, float]]:
    """(what, B5's twin now, B3's committed number) for everything ``twin_check`` compares."""
    diffs: list[tuple[str, float, float]] = []
    pre = {}
    for label, start in PERIODS.items():
        for rule in (engine.HOLD,) + engine.RULES:
            rr = twin_set(rule, S, WEIGHTS, SPREADS, start, last)
            pre[label, rule.name] = rr["pre"]
            c = committed["periods"][label][rule.name]
            diffs += [(f"periods/{label}/{rule.name}/{k}", x, c[k]) for k, x in (
                ("net_cagr", rr["refund"].cagr()), ("net_cagr_carry", rr["carry"].cagr()),
                ("pre_tax_cagr", rr["pre"].cagr(after_tax=False)), ("max_drawdown", rr["pre"].max_drawdown()),
                ("final_after_tax", rr["refund"].after_tax), ("final_after_tax_carry", rr["carry"].after_tax),
                ("final_pre_tax", rr["pre"].pre_tax))]
    for i, iso in enumerate(committed["windows"]["starts"]):
        start = date.fromisoformat(iso)
        end = engine.add_months(start, b3.WINDOW_MONTHS) - timedelta(days=1)
        for rule in (engine.HOLD,) + engine.RULES:
            for key, losses in (("net_cagr", "refund"), ("net_cagr_carry", "carry")):
                diffs.append((f"windows/{iso}/{rule.name}/{key}",
                              engine.run(rule, S, WEIGHTS, SPREADS, start, end, losses=losses).cagr(),
                              committed["windows"][key][rule.name][i]))
    for rule in (engine.HOLD,) + SHORT_RULES:
        rr = twin_set(rule, {"BTC": btc}, {"BTC": 1.0}, {"BTC": SPREADS["BTC"]}, *HOLDOUT)
        c = committed["holdout"][rule.name]
        diffs += [(f"holdout/{rule.name}/{k}", x, c[k]) for k, x in (
            ("net_cagr", rr["refund"].cagr()), ("net_cagr_carry", rr["carry"].cagr()),
            ("pre_tax_cagr", rr["pre"].cagr(after_tax=False)))]
    dsr = stats.deflated({r.name: pre["from 2018-07", r.name].daily_returns() for r in engine.RULES})
    for r in engine.RULES:
        diffs += [(f"dsr/{r.name}/{k}", dsr[r.name][k], committed["dsr"]["rules"][r.name][k])
                  for k in ("sr", "sr0", "psr0", "dsr")]
    return diffs


def compared(diffs: list[tuple[str, float, float]]) -> dict:
    groups: dict[str, list[int]] = {}
    for what, a, b in diffs:
        g = groups.setdefault(what.split("/")[0], [0, 0])
        g[0] += 1
        g[1] += a == b
    worst = max(diffs, key=lambda x: abs(x[1] - x[2]) / max(abs(x[1]), abs(x[2]), 1e-300))
    rel = abs(worst[1] - worst[2]) / max(abs(worst[1]), abs(worst[2]), 1e-300)
    return {"compared": len(diffs), "identical": sum(a == b for _, a, b in diffs),
            "by_part": {k: {"compared": n, "identical": same} for k, (n, same) in groups.items()},
            "largest_relative_difference": {"what": worst[0], "now": worst[1], "b3": worst[2], "relative": rel}}


def researchers_download(cache: Path) -> dict | str:
    """B5's download (``cache/b5``) against the researchers' of 24 December 2026 (``inputs.SOURCE``), every open,
    high, low and close to 23 December; "not available" if that file is gone."""
    path = inputs.SOURCE / "yahoo_daily.csv.gz"  # the five coins' rows of their yahoo_daily.csv
    if not path.exists():
        return "not available"
    import csv
    import gzip
    theirs: dict[str, dict[str, dict]] = {}
    with gzip.open(path, "rt", newline="") as f:
        for r in csv.DictReader(f):
            theirs.setdefault(r["symbol"], {})[r["ts_utc"][:10]] = r
    f5 = inputs.Fetcher(cache / "b5", offline=True)
    out: dict = {"file": "research/b5_shorts/data/yahoo_daily.csv.gz", "coins": {}}
    for coin, symbol in b3.YAHOO.items():
        ours = {d.isoformat(): b for d, b in inputs.bars_by_day(f5.yahoo_b5(symbol), LAST).items()}
        them = {d: r for d, r in theirs.get(symbol, {}).items() if d <= LAST.isoformat()}
        differing = [d for d in ours if d in them and any(float(ours[d][k]) != float(them[d][k])
                                                          for k in ("open", "high", "low", "close"))]
        out["coins"][coin] = {"days": len(ours), "differing": differing[:20],
                              "missing": sorted(set(ours) ^ set(them))[:20]}
    return out


def engine_checks(D: dict, raw: dict) -> dict:
    """The long/short engine never shorting (buy and hold) is B3's engine to the bit; and in every long/short run
    from July 2018 the realised gains add up to the change in value (nothing escapes the tax)."""
    S, H, F = D["series"], D["highs"], D["funding"]
    same = {}
    for label, start in PERIODS.items():
        a = engine.run(engine.HOLD, S, WEIGHTS, SPREADS, start, LAST)
        b = shortbook.run(engine.HOLD, S, WEIGHTS, SPREADS, start, LAST, highs=H, funding=F)
        same[label] = a.curve == b.curve and a.after_tax == b.after_tax and a.settlements == b.settlements
    gaps = []
    for name, rr in raw["from 2018-07"].items():
        for k, r in rr.items():
            if isinstance(r, shortbook.ShortResult) and not k.startswith("pre/"):
                net = sum(s["net_gain"] for s in r.settlements)
                taxed = sum(s["tax"] for s in r.settlements[:-1])
                gaps.append(abs(net - (r.pre_tax - engine.START + taxed)) / r.pre_tax)
    return {"hold_through_shortbook_equals_b3": same, "gains_vs_value_change_max_relative": max(gaps)}


def kraken_block(D: dict, raw: dict) -> dict:
    """Kraken's 12 months of funding beside Binance's for the same days (Kraken's first whole day to 30 November
    2026, where Binance's archive ends) and beside OKX's for 1-23 December: % a year (the sum of the rates over the
    days x 365 / days; positive is what a short received), all days and the days after a close below the 200-day
    average; by month; and the long/short books from July 2018 with Kraken's rates in place of B5's from 1 January
    2026 (exploratory)."""
    first = min(t for ev in D["kraken"].values() for t, _ in ev).date() + timedelta(days=1)  # first whole day
    kr = {c: inputs.daily(ev) for c, ev in D["kraken"].items()}
    hours: dict[str, dict[date, int]] = {c: {} for c in kr}
    for c, ev in D["kraken"].items():
        for t, _ in ev:
            hours[c][t.date()] = hours[c].get(t.date(), 0) + 1
    spans = {"binance": list(inputs.days(first, BINANCE_LAST)),
             "okx": list(inputs.days(BINANCE_LAST + timedelta(days=1), LAST))}
    out: dict = {"first": first.isoformat(), "binance_last": BINANCE_LAST.isoformat(), "last": LAST.isoformat(),
                 "days": {k: len(v) for k, v in spans.items()}, "coins": {}, "months": {}, "books": {}}

    def a_year(rates: dict[date, float], days: list[date]) -> float | None:
        return sum(rates[d] for d in days) * 365 / len(days) if days else None

    for c in WEIGHTS:
        src = {d: sum(D["funding"][c].get(d, (0.0, 0.0))) for d in inputs.days(first, LAST)}
        k = {d: kr[c].get(d, 0.0) for d in src}
        row: dict = {"kraken_hours_missing": sum(24 - hours[c].get(d, 0) for d in src)}
        for venue, days in spans.items():
            below = [d for d in days if engine.sma_view(D["series"][c], d - timedelta(days=1), 200) is False]
            row[venue] = {"venue": a_year(src, days), "kraken": a_year(k, days), "venue_below_200": a_year(src, below),
                          "kraken_below_200": a_year(k, below), "days_below_200": len(below)}
        out["coins"][c] = row
        months: dict[str, list[date]] = {}
        for d in src:
            months.setdefault(f"{d:%Y-%m}", []).append(d)
        out["months"][c] = {m: {"b5": a_year(src, ds), "kraken": a_year(k, ds), "days": len(ds)}
                            for m, ds in months.items()}
    swap = {c: dict(D["funding"][c]) for c in WEIGHTS}
    for c in WEIGHTS:
        pos: dict[date, float] = {}
        neg: dict[date, float] = {}
        for t, r in D["kraken"][c]:
            d = t.date()
            if date(2026, 1, 1) <= d <= LAST:
                (pos if r > 0 else neg)[d] = (pos if r > 0 else neg).get(d, 0.0) + r
        for d in inputs.days(date(2026, 1, 1), LAST):
            swap[c][d] = (pos.get(d, 0.0), neg.get(d, 0.0))
    S, H = D["series"], D["highs"]
    for rule in SHORT_RULES:
        ours = raw["from 2018-07"][ls_name(rule)]["pre/as paid"]
        theirs = shortbook.run(rule, S, WEIGHTS, SPREADS, PERIODS["from 2018-07"], LAST, highs=H, funding=swap,
                               tax=False)
        y, z = ours.by_year.get(2026, {}), theirs.by_year.get(2026, {})
        out["books"][ls_name(rule)] = {
            "2026_received_b5": y.get("funding_received", 0.0), "2026_paid_b5": y.get("funding_paid", 0.0),
            "2026_received_kraken": z.get("funding_received", 0.0), "2026_paid_kraken": z.get("funding_paid", 0.0),
            "final_pre_tax_b5": ours.pre_tax, "final_pre_tax_kraken": theirs.pre_tax,
            "final_difference": theirs.pre_tax / ours.pre_tax - 1}
    return out


def nok_block(D: dict, wins: list[dict]) -> dict:
    """The NOK run, reported beside the bar and not part of it (pre-registered): the coins' closes in NOK; the shorts
    in USD, their collateral valued at the day's USD/NOK, the tax in NOK. Tests 1 and 2 only, as B3's NOK run: no
    holdout and no DSR."""
    nok, fx = in_nok(D["series"], D["usdnok"])
    S, H, F = D["series"], D["highs"], D["funding"]
    per: dict = {}
    for label, start in PERIODS.items():
        row = {"Buy and hold": {k: engine.run(engine.HOLD, nok, WEIGHTS, SPREADS, start, LAST, losses=k).cagr()
                                for k in ("refund", "carry")}}
        for rule in SHORT_RULES:
            row[rule.name] = {k: engine.run(rule, nok, WEIGHTS, SPREADS, start, LAST, losses=k).cagr()
                              for k in ("refund", "carry")}
            res = ls_set(rule, nok, WEIGHTS, SPREADS, start, LAST, highs=H, funding=F, usd=S, fx=fx, pre=False)
            row[ls_name(rule)] = {k: r.cagr() for k, r in res.items()}
        res = ls_set(HALF, nok, WEIGHTS, SPREADS, start, LAST, highs=H, funding=F, usd=S, fx=fx, ratio=0.5,
                     pre=False)
        row[ls_name(HALF, 0.5)] = {k: r.cagr() for k, r in res.items()}
        per[label] = row
    wmed = window_medians(wins, "nok")
    passes = {}
    for rule in SHORT_RULES:
        name = ls_name(rule)
        passes[name] = {}
        for lo, mo in READINGS:
            key = f"{lo}/{mo}"
            t1 = all(per[p][name][key] > max(per[p][rule.name][lo], per[p]["Buy and hold"][lo]) for p in PERIODS)
            t2 = wmed[name][key] > max(wmed[rule.name][lo], wmed["Buy and hold"][lo])
            passes[name][key] = {"test1": t1, "test2": t2}
    return {"periods": per, "windows_median": wmed, "tests_1_and_2": passes}


def per_coin_block(D: dict, raw: dict, wins: list[dict], hol: dict, twins_per: dict) -> dict:
    """Exploratory: each short's money banded as a part of its own, like a coin, instead of all the collateral as
    one part (the twin's cash). The bar recomputed with these books in place of the long/short ones."""
    S, H, F = D["series"], D["highs"], D["funding"]
    per: dict = {}
    raw2: dict = {k: v for k, v in raw["from 2018-07"].items()}
    for label, start in PERIODS.items():
        per[label] = {k: v for k, v in twins_per[label].items() if k == "Buy and hold" or k in
                      {r.name for r in SHORT_RULES}}
        for rule in SHORT_RULES:
            rr = ls_set(rule, S, WEIGHTS, SPREADS, start, LAST, highs=H, funding=F, pooled=False)
            per[label][ls_name(rule)] = ls_summary(rr)
            if label == "from 2018-07":
                raw2[ls_name(rule)] = rr
    btc = {"BTC": D["btc"]}
    hol2 = {k: v for k, v in hol.items() if k == "Buy and hold" or k in {r.name for r in SHORT_RULES}}
    for rule in SHORT_RULES:
        rr = ls_set(rule, btc, {"BTC": 1.0}, {"BTC": SPREADS["BTC"]}, *HOLDOUT, highs=None, funding={},
                    carry=HOLDOUT_CARRY, pooled=False)
        hol2[ls_name(rule)] = ls_summary(rr)
    wmed = window_medians(wins, "usd")
    wmed |= window_medians(wins, "per_coin")
    dsr = dsr_block(raw2)
    bar = bar_block(per, wmed, hol2, dsr)
    return {"periods": {p: {k: v["net_cagr"] for k, v in t.items()} for p, t in per.items()},
            "windows_median": {k: v for k, v in window_medians(wins, "per_coin").items()},
            "holdout": {k: v["net_cagr"] for k, v in hol2.items()},
            "dsr": {k: v["dsr"] for k, v in dsr.items() if "dsr" in v},
            "clears": {k: v["clears"] for k, v in bar.items()},
            "readings_passed": {k: [r for r in v if isinstance(v[r], dict) and v[r].get("passes")]
                                for k, v in bar.items()}}


def gate(out: dict) -> None:
    """Stops the run, before any short is added, unless the twins reproduce B3's results to 7 October exactly (and
    B3's own re-run, when it ran, gives its results byte for byte)."""
    problems = []
    rep = out.get("reproduction")
    if rep is not None and not rep["holds"]:
        problems.append("B3's code on the new cache does not give its results.json and results.md byte for byte")
    tc = out["twin_check"]
    if not all(tc["same_closes_as_b3_request"].values()):
        problems.append(f"closes differ from B3's request: {tc['same_closes_as_b3_request']}")
    if not tc["holds"]:
        problems.append(f"the twins are not B3's results exactly: {tc['python_3_11_sum']}")
    if problems:
        raise SystemExit("B5 stops before any short is added: " + "; ".join(problems))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=Path, default=CACHE, help="where downloads are kept (default: %(default)s)")
    ap.add_argument("--offline", action="store_true", help="use only the cache")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--no-reproduce", action="store_true", help="skip re-running B3 (about a minute)")
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    D = load(args.cache, args.offline)
    out: dict = {"preregistration": "research/PREREGISTRATION.md, B5 (commit c12578d, 26 December 2026)",
                 "data": D["info"], "last_close": LAST.isoformat(), "weights": WEIGHTS, "spreads": SPREADS,
                 "fee": engine.FEE, "tax": engine.TAX, "band": engine.TOLERANCE,
                 "short_side": {"taker_fee": shortbook.SHORT_FEE, "half_spread": shortbook.SHORT_SPREAD,
                                "transfer": shortbook.TRANSFER, "liquidation": shortbook.LIQUIDATION,
                                "reset": shortbook.RESET, "holdout_carry": HOLDOUT_CARRY},
                 "readings": [f"{lo}/{mo}" for lo, mo in READINGS], "python": sys.version.split()[0]}

    if not args.no_reproduce:
        log.info("step 1: B3 re-run on data fetched again")
        out["reproduction"] = reproduce.reproduce(args.cache / "b3", args.offline, args.cache / "reproduction")
    log.info("the twins to 7 October 2026 on B5's data")
    out["twin_check"] = twin_check(D, args.cache, args.offline)
    gate(out)

    log.info("test 1: the two periods")
    out["periods"], raw = periods_block(D)
    out["engine_checks"] = engine_checks(D, raw)

    log.info("test 2: %d 3-year windows", len(windows()))
    starts = windows()
    with ProcessPoolExecutor(args.workers, initializer=_init, initargs=(str(args.cache),)) as pool:
        wins = list(pool.map(window_job, starts))
    wmed = window_medians(wins, "usd")
    out["windows"] = {"starts": [s.isoformat() for s in starts], "count": len(starts),
                      "independent": (window_end(starts[-1]) - starts[0]).days / 365.25 / 3,
                      "net_cagr": {n: {k: [w["usd"][n][k] for w in wins] for k in wins[0]["usd"][n]}
                                   for n in wins[0]["usd"]},
                      "median": wmed}

    log.info("test 3: Bitcoin alone, 2010-2018")
    out["holdout"], hraw = holdout_block(D)

    log.info("deflated Sharpe ratio, 14 trials")
    out["dsr"] = dsr_block(raw["from 2018-07"])
    out["bar"] = bar_block(out["periods"], wmed, out["holdout"], out["dsr"])
    cleared = [n for n, b in out["bar"].items() if b["clears"]]
    if cleared:
        best = max(cleared, key=lambda n: wmed[n]["refund/as paid"])
        out["decision"] = {"cleared": cleared, "paper_short_book": best}
    else:
        out["decision"] = {"cleared": [], "paper_short_book": None,
                           "outcome": "the trend book stays long/cash; no other short rule is tried on data up to "
                                      "23 December 2026"}

    log.info("beside the bar")
    out["short_leg_by_year"] = legs_block(raw["from 2018-07"])
    out["holdout_short_leg_by_year"] = legs_block(hraw)
    out["kraken_vs_binance"] = kraken_block(D, raw)
    out["hindsight"] = hindsight_block(D)
    out["nok_run"] = nok_block(D, wins)
    out["exploratory_per_coin_collateral"] = per_coin_block(D, raw, wins, out["holdout"], out["periods"])
    out["exploratory_no_transfer_cost"] = no_transfer_block(D, wins, out["periods"], out["holdout"])

    log.info("checks, and what the check of 26 December changed")
    events = checks.raw_events(D["binance"], D["okx"], BINANCE_LAST)
    out["checks"] = {"from 2018-07": checks.run(D["series"], D["highs"], events, D["funding"], WEIGHTS, SPREADS,
                                                SHORT_RULES, PERIODS["from 2018-07"], LAST),
                     "holdout": checks.run({"BTC": D["btc"]}, None, {}, {}, {"BTC": 1.0}, {"BTC": SPREADS["BTC"]},
                                           SHORT_RULES, *HOLDOUT, carry=HOLDOUT_CARRY)}
    out["after_the_check"] = checks.effects(D["series"], D["highs"], D["funding"], WEIGHTS, SPREADS, SHORT_RULES,
                                            PERIODS, LAST)
    before = window_medians(wins, "before_check")
    out["after_the_check_windows_median"] = {n: {"before the check": v, "after the check": wmed[n]}
                                             for n, v in before.items()}
    nok_before = window_medians(wins, "before_check_nok")
    nok, fx = in_nok(D["series"], D["usdnok"])
    out["after_the_check_nok"] = {
        "windows_median": {n: {"before the check": v, "after the check": out["nok_run"]["windows_median"][n]}
                           for n, v in nok_before.items()},
        "periods": {label: {ls_name(r): {
            "before the check": {k: x.cagr() for k, x in ls_set(
                r, nok, WEIGHTS, SPREADS, start, LAST, highs=D["highs"], funding=D["funding"], usd=D["series"], fx=fx,
                pre=False, book=checks.before_class(checks.VARIANTS["before the check"])).items()},
            "after the check": out["nok_run"]["periods"][label][ls_name(r)]} for r in SHORT_RULES}
            for label, start in PERIODS.items()}}
    old = checks.before_class(checks.VARIANTS["before the check"])
    out["after_the_check_holdout"] = {ls_name(r): {
        "before the check": {k: x.cagr() for k, x in ls_set(r, {"BTC": D["btc"]}, {"BTC": 1.0},
                                                             {"BTC": SPREADS["BTC"]}, *HOLDOUT, highs=None, funding={},
                                                             carry=HOLDOUT_CARRY, pre=False, book=old).items()},
        "after the check": out["holdout"][ls_name(r)]["net_cagr"]} for r in SHORT_RULES}
    out["exploratory_choices"] = checks.alternatives(D["series"], D["highs"], D["funding"], WEIGHTS, SPREADS,
                                                     SHORT_RULES, PERIODS, LAST)
    if not all(c["summary"]["ok"] for c in out["checks"].values()):
        log.error("a check failed: %s", {k: c["summary"] for k, c in out["checks"].items()})

    import writeup
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    (args.out / "results.md").write_text(writeup.markdown(out))
    log.info("decision: %s", out["decision"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
