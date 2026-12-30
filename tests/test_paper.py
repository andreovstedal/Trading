"""The play-money Nordnet account: fills at the opening, Nordnet's fees, dividends, and the evening's decisions."""

import csv
import io
import json
import math
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from nordic_signals.advisor import paper
from nordic_signals.collectors.base import NORDIC_TZ
from nordic_signals.web import paper_page
from nordic_signals.web.app import fmt_day

MON, TUE, WED, THU, FRI = (date(2026, 10, d) for d in (5, 6, 7, 8, 9))
NEXT_MON = date(2026, 10, 12)
FIRST, SECOND = paper.VERSIONS[:2]


@pytest.fixture(autouse=True)
def first_version(monkeypatch):
    """The first version's rules, whatever today's date: the switch to the next has tests of its own."""
    monkeypatch.setattr(paper, "VERSIONS", (FIRST,))
    monkeypatch.setattr(paper, "utcnow", lambda: datetime(2026, 10, 9, 10, tzinfo=ZoneInfo("UTC")))


def oslo(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), NORDIC_TZ)


def snapshot(store, instrument_id, day, opening, closing, *, traded=None, country="NO"):
    """Nordnet's stock list as the nightly run sees it on ``day``: after the close, with the last trade's time."""
    instruments = store.table("instruments")
    with store.engine.begin() as conn:
        if not conn.execute(instruments.select().where(instruments.c.instrument_id == instrument_id)).first():
            conn.execute(instruments.insert().values(instrument_id=instrument_id, symbol=f"S{instrument_id}",
                                                     exchange_country=country))
        conn.execute(store.table("nordnet_observations").insert().values(
            instrument_id=instrument_id, observed_at=oslo(day, 22, 30), tick_at=oslo(traded or day, 16, 20),
            open=opening, last=closing))


def sek_rate(store, day, rate):
    stamp = datetime.combine(day, time(0), ZoneInfo("Europe/London"))  # how Yahoo stamps currency bars
    with store.engine.begin() as conn:
        conn.execute(store.table("price_bars").insert().values(
            symbol="SEKNOK=X", interval="1d", ts=int(stamp.timestamp()), close=rate))


def order(store, decided_on, instrument_id, side, shares, *, sleeve="long", country="NO", currency="NOK",
          symbol=None, signal_type=None):
    with store.engine.begin() as conn:
        conn.execute(store.table("paper_orders").insert().values(
            account=FIRST.name, decided_on=decided_on, decided_at=oslo(decided_on, 22, 45),
            instrument_id=instrument_id, symbol=symbol or f"S{instrument_id}", name=f"Stock {instrument_id}",
            country=country, currency=currency, side=side, shares=shares, sleeve=sleeve, signal_type=signal_type,
            reason="test"))


def test_nordnets_fees():
    assert paper.costs(10_000, "NOK") == (29.0, 0.0)  # class Mini's minimum
    assert paper.costs(100_000, "NOK") == pytest.approx((150.0, 0.0))  # 0.15 %
    assert paper.costs(20_000, "SEK") == pytest.approx((30.0, 50.0))  # and 0.25 % to exchange the currency


def test_market_hours_and_holidays():
    assert paper.market_status("NO", oslo(MON, 10))["open"]
    oslo_closed = oslo(MON, 17)
    assert not paper.market_status("NO", oslo_closed)["open"] and paper.market_status("SE", oslo_closed)["open"]
    assert paper.market_status("SE", oslo_closed)["closes"] == oslo(MON, 17, 30)
    assert paper.market_status("NO", oslo(FRI, 20))["next_open"] == oslo(NEXT_MON, 9)  # over the weekend
    assert paper.trading_hours("NO", date(2026, 12, 24)) is None  # Christmas Eve
    assert paper.trading_hours("SE", date(2026, 10, 30))[1] == oslo(date(2026, 10, 30), 13)  # a half day
    # Oslo's half day closes at 13:10 (Euronext's 2027 calendar). Stockholm traded all of 23 December 2026, though
    # Yahoo's intraday bars stop at 13:00: Nordnet's closes that evening are the daily bars', not the 13:00 prices.
    assert paper.trading_hours("NO", date(2027, 3, 24))[1] == oslo(date(2027, 3, 24), 13, 10)
    assert paper.trading_hours("SE", date(2026, 12, 23))[1] == oslo(date(2026, 12, 23), 17, 30)
    assert paper.market_days("NO", date(2026, 12, 23), date(2027, 1, 4)) == [
        date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30), date(2027, 1, 4)]


def test_the_market_calendar_has_next_years_dates_from_october():
    """``MARKETS`` lists each year's holidays by hand. A year without them would count its holidays as trading days:
    in an order's 5 days before it lapses, a short-term position's holding period, and the yardstick, which leaves
    out a 'trading' day without an index price. Euronext and Nasdaq publish the next year's calendar in the autumn,
    so from 1 October this fails until next year's dates are in."""
    today = datetime.now(NORDIC_TZ).date()
    years = {today.year} | ({today.year + 1} if today >= date(today.year, 10, 1) else set())
    for market in paper.MARKETS.values():
        for year in sorted(years):
            assert any(d.year == year for d in market.holidays), f"{market.name}: add {year}'s dates to MARKETS"


def test_orders_fill_at_the_next_opening_with_nordnets_fees(store):
    for day, (opening, closing) in ((MON, (99, 100)), (TUE, (102, 104)), (WED, (105, 103))):
        snapshot(store, 1, day, opening, closing)
    for day, (opening, closing) in ((MON, (49, 50)), (TUE, (51, 52)), (WED, (52, 55))):
        snapshot(store, 2, day, opening, closing)
    for day in (MON, TUE, WED):
        sek_rate(store, day, 0.95)
    order(store, MON, 1, "buy", 100)
    order(store, MON, 2, "buy", 200, country="SE", currency="SEK")

    account = paper.account(store)

    norwegian, swedish = account["trades"]
    assert (norwegian["day"], norwegian["price"], norwegian["shares"]) == (TUE, 102, 100)  # the opening price
    assert norwegian["at"] == oslo(TUE, 9) and norwegian["courtage"] == 29.0 and norwegian["exchange"] == 0.0
    value = 200 * 51 * 0.95
    assert swedish["value"] == pytest.approx(value) and swedish["exchange"] == pytest.approx(0.0025 * value)
    cash = paper.START - 100 * 102 - 29 - value * 1.0025 - 29
    assert account["cash"] == pytest.approx(cash)
    assert account["equity"] == pytest.approx(cash + 100 * 103 + 200 * 55 * 0.95)  # at the last close
    assert [day for day, _, _ in account["history"]] == [TUE, WED]
    assert account["courtage"] == 58.0 and account["valued_on"] == WED


def test_sales_pay_for_the_days_buys_and_a_buy_is_cut_to_the_cash(store, monkeypatch):
    monkeypatch.setattr(paper, "START", 20_000.0)
    monkeypatch.setitem(FIRST.policy, "min_position", 10_000.0)  # a small account, so the cut buy is kept
    for day in (MON, TUE, WED, THU):
        snapshot(store, 1, day, 100, 100)
        snapshot(store, 2, day, 50, 50)
    order(store, MON, 1, "buy", 150)
    order(store, TUE, 1, "sell", 150)
    order(store, TUE, 2, "buy", 1_000)  # more than the account can pay for

    bought, sold, cut = paper.account(store)["trades"]

    assert (sold["side"], sold["day"], cut["day"]) == ("sell", WED, WED)  # the sale came first
    assert sold["result"] == pytest.approx(15_000 - 29 - 15_029)
    cash = 20_000 - 15_029 + 15_000 - 29
    assert cut["shares"] == 398 and 398 * 50 + 29.85 <= cash < 399 * 50  # as many as the cash pays for, fees in


def yahoo_bar(store, symbol, day, opening, closing):
    """Yahoo's daily bar, stamped at the opening as Yahoo stamps Oslo and Stockholm; during the day, the close is
    the latest price."""
    with store.engine.begin() as conn:
        conn.execute(store.table("price_bars").insert().values(
            symbol=symbol, interval="1d", ts=int(oslo(day, 9).timestamp()), open=opening, close=closing))


def test_an_order_fills_at_the_opening_during_the_day(store):
    snapshot(store, 1, MON, 99, 100)
    order(store, MON, 1, "buy", 100)
    assert paper.account(store)["pending"] != []  # nothing from Tuesday yet

    yahoo_bar(store, "S1.OL", TUE, 102, 103.5)  # fetched at 11:00, while Oslo is open
    during = paper.account(store)
    (bought,) = during["trades"]
    assert (bought["day"], bought["price"], bought["at_close"]) == (TUE, 102, False) and during["pending"] == []
    assert during["valued_on"] == TUE and during["positions"][0]["price"] == 103.5  # the latest price

    snapshot(store, 1, TUE, 102, 104)  # the evening's snapshot after the close takes over
    assert paper.account(store)["positions"][0]["price"] == 104


def test_the_stocks_are_watched_while_a_market_is_open(store):
    for day in (MON, TUE):
        snapshot(store, 1, day, 100, 100)
    order(store, MON, 1, "buy", 10)
    order(store, TUE, 2, "buy", 10, country="SE", currency="SEK")  # for Wednesday's opening
    watched = ["S1.OL", "S2.ST", "SEKNOK=X", "OSEBX.OL", "^OMXSBGI"]  # and the yardstick's indexes
    assert paper.watched_symbols(store, oslo(WED, 10)) == watched
    assert paper.watched_symbols(store, oslo(WED, 17)) == watched  # Stockholm until 17:30
    assert paper.watched_symbols(store, oslo(WED, 18)) != []  # an hour after Stockholm's close, for its closing price
    assert paper.watched_symbols(store, oslo(WED, 18, 45)) == []
    assert paper.watched_symbols(store, oslo(NEXT_MON - timedelta(days=2), 12)) == []  # Saturday


def index_bar(store, symbol, day, opening, closing):
    with store.engine.begin() as conn:
        conn.execute(store.table("price_bars").insert().values(
            symbol=symbol, interval="1d", ts=int(oslo(day, 9).timestamp()), open=opening, close=closing))


def test_the_yardstick_follows_the_indexes_at_the_accounts_times(store):
    for day, (opening, closing) in zip((MON, TUE, WED), ((100, 100), (100, 105), (105, 110)), strict=True):
        snapshot(store, 1, day, opening, closing)
    order(store, MON, 1, "buy", 100)  # Tuesday's opening, 10 029 NOK with courtage
    assert paper.account(store)["yardstick"] is None  # no index prices yet
    for day, opening, closing in ((MON, 990, 1000), (TUE, 1010, 1020), (WED, 1025, 1030)):
        index_bar(store, "OSEBX.OL", day, opening, closing)

    a = paper.account(store)

    # Tuesday: what was bought at the opening follows the index from its opening. Wednesday: what was held at
    # Tuesday's close (10 500 NOK, of an account worth 500 471) follows it from that close.
    tuesday = paper.START + 10_029 * (1020 / 1010 - 1)
    wednesday = tuesday * (1 + 10_500 * (1030 / 1020 - 1) / 500_471)
    y = a["yardstick"]
    assert [d for d, _ in y["history"]] == [TUE, WED]
    assert y["history"][0][1] == pytest.approx(tuesday) and y["equity"] == pytest.approx(wednesday)
    assert y["valued_on"] == WED and a["equity"] == pytest.approx(500_971)
    assert y["excess"] == pytest.approx((500_971 - wednesday) / paper.START)


def test_the_yardstick_holds_stockholm_in_kroner_and_waits_for_missing_days(store):
    for day in (MON, TUE, WED, THU):
        snapshot(store, 1, day, 100, 100)
        snapshot(store, 2, day, 50, 50, country="SE")
        sek_rate(store, day, {MON: 0.95, TUE: 0.95, WED: 0.96, THU: 0.96}[day])
    order(store, MON, 2, "buy", 200, country="SE", currency="SEK")
    for day, level in ((MON, 2000), (TUE, 2000), (THU, 2100)):  # Wednesday's index is missing
        index_bar(store, "^OMXSBGI", day, level, level)
    for day in (MON, TUE, WED, THU):
        index_bar(store, "OSEBX.OL", day, 1000, 1000)

    y = paper.account(store)["yardstick"]

    # Wednesday is left out; Thursday's move from Tuesday's close covers it, and the krone's 1 % on top.
    assert [d for d, _ in y["history"]] == [TUE, THU]
    held, equity = 200 * 50 * 0.95, paper.account(store)["history"][0][1]
    assert y["equity"] == pytest.approx(paper.START * (1 + held * (2100 * 0.96 / (2000 * 0.95) - 1) / equity))


@pytest.mark.parametrize("missing", ["^OMXSBGI", "OSEBX.OL"])
def test_a_missing_index_day_keeps_the_other_markets_move(store, missing):
    """Yahoo's ^OMXSBGI had no bar for 26 November 2026 (US Thanksgiving), though Stockholm traded: the day is left
    out, and the next day measures both markets from Tuesday's close, the last one the yardstick was valued at. Before,
    the market with a Wednesday bar counted from it, and its move on Wednesday was lost."""
    rates = {MON: 0.95, TUE: 0.95, WED: 0.96, THU: 0.96}
    for day in (MON, TUE, WED, THU):
        snapshot(store, 1, day, 100, 100)
        snapshot(store, 2, day, 50, 50, country="SE")
        sek_rate(store, day, rates[day])
    order(store, MON, 1, "buy", 2_000)  # 200 000 NOK in Oslo
    order(store, MON, 2, "buy", 4_000, country="SE", currency="SEK")  # 190 000 NOK in Stockholm
    levels = {"OSEBX.OL": {MON: 1000, TUE: 1000, WED: 1050, THU: 1050},  # +5 % on Wednesday
              "^OMXSBGI": {MON: 2000, TUE: 2000, WED: 2100, THU: 2100}}
    for symbol, by_day in levels.items():
        for day, level in by_day.items():
            if (symbol, day) != (missing, WED):
                index_bar(store, symbol, day, level, level)

    a = paper.account(store)

    y = a["yardstick"]
    assert [d for d, _ in y["history"]] == [TUE, THU]
    oslo_move, stockholm_move = 1050 / 1000 - 1, 2100 * 0.96 / (2000 * 0.95) - 1  # Tuesday's close to Thursday's
    gain = 2_000 * 100 * oslo_move + 4_000 * 50 * 0.95 * stockholm_move
    assert y["equity"] == pytest.approx(y["history"][0][1] * (1 + gain / a["history"][0][1]))


@pytest.mark.parametrize("missing", ["^OMXSBGI", "OSEBX.OL"])
def test_a_missing_index_on_the_first_day_keeps_the_other_markets_move(store, missing):
    """The same on an account's first day of trading, before any close the yardstick was valued at: the evening of
    its first decision is the last close, so its trades count as made then, and the market with a bar that day keeps
    its move. Before, that market counted from its own bar on the left-out day, and lost the day's move."""
    rates = {MON: 0.95, TUE: 0.95, WED: 0.96}
    for day in (MON, TUE, WED):
        snapshot(store, 1, day, 100, 100)
        snapshot(store, 2, day, 50, 50, country="SE")
        sek_rate(store, day, rates[day])
    order(store, MON, 1, "buy", 2_000)  # Tuesday's opening, the first fill
    order(store, MON, 2, "buy", 4_000, country="SE", currency="SEK")
    levels = {"OSEBX.OL": {MON: (1000, 1000), TUE: (1000, 1050), WED: (1050, 1050)},  # +5 % on Tuesday
              "^OMXSBGI": {MON: (2000, 2000), TUE: (2000, 2100), WED: (2100, 2100)}}
    for symbol, by_day in levels.items():
        for day, (opening, closing) in by_day.items():
            if (symbol, day) != (missing, TUE):
                index_bar(store, symbol, day, opening, closing)

    a = paper.account(store)

    y = a["yardstick"]
    assert [d for d, _ in y["history"]] == [WED]
    spent = {t["symbol"]: -t["cash"] for t in a["trades"]}  # shares, courtage and the currency exchange
    oslo_move, stockholm_move = 1050 / 1000 - 1, 2100 * 0.96 / (2000 * 0.95) - 1  # Monday's close to Wednesday's
    gain = spent["S1"] * oslo_move + spent["S2"] * stockholm_move
    assert y["equity"] == pytest.approx(paper.START * (1 + gain / paper.START))


def test_a_stale_mid_session_index_row_loses_to_the_bar_seen_last(store):
    """Yahoo sometimes answers for ^OMXSBGI from a New York feed that stamps today's bar at the last trade: that row
    keeps a mid-session level that no later fetch overwrites."""
    bars = store.table("price_bars")
    with store.engine.begin() as conn:
        for ts, close, seen in ((oslo(MON, 8), 2442.94, oslo(TUE, 22)),  # the session's bar, refreshed every fetch
                                (oslo(MON, 12, 28), 2429.20, oslo(MON, 12, 30))):  # the other feed, mid-session
            conn.execute(bars.insert().values(symbol="^OMXSBGI", interval="1d", ts=int(ts.timestamp()),
                                              open=2430.0, close=close, last_seen_at=seen))
    assert paper._indexes(store)["SE"][MON] == (2430.0, 2442.94)


def test_a_day_is_valued_at_the_rate_its_evening_saw(store):
    """Yahoo's finished daily SEK/NOK close is about the start of the day, and replaces the evening's rate under the
    same timestamp: the evening's rate, stored with the decision, wins."""
    sek_rate(store, MON, 0.95)
    with store.engine.begin() as conn:
        conn.execute(store.table("paper_days").insert().values(
            account=FIRST.name, decided_on=MON, decided_at=oslo(MON, 22), rebalance=False, fx={"SEK": 0.96}))
    sek_rate(store, TUE, 0.94)
    rates = paper._fx(store)
    assert [paper._rate(rates, "SEK", day) for day in (MON, TUE)] == [0.96, 0.94]


def test_the_daily_job_collects_the_yardsticks_indexes():
    from nordic_signals.jobs import INDEX_SYMBOLS
    assert INDEX_SYMBOLS == list(paper.INDEXES.values())


def test_an_order_waits_for_its_stock_to_trade_and_lapses_after_five_trading_days(store):
    decided = date(2026, 12, 23)  # Oslo is closed on 24 and 25 December
    snapshot(store, 1, decided, 100, 100)
    snapshot(store, 2, decided, 50, 50)
    later = [date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30), date(2027, 1, 4), date(2027, 1, 5)]
    for day in later:
        snapshot(store, 1, day, 101, 102)
        snapshot(store, 2, day, 50, 50, traded=decided)  # listed, but nobody traded it
    order(store, decided, 1, "buy", 10)
    order(store, decided, 2, "buy", 10)

    account = paper.account(store)

    assert [(t["instrument_id"], t["day"]) for t in account["trades"]] == [(1, date(2026, 12, 28))]
    assert [o["instrument_id"] for o in account["lapsed"]] == [2] and account["pending"] == []


def test_dividends_are_credited_on_the_ex_date(store):
    for instrument_id in (1, 2, 3):
        for day in (MON, TUE, WED, THU):
            snapshot(store, instrument_id, day, 100, 100)
    for day in (MON, TUE, WED, THU):
        sek_rate(store, day, 0.95)
    order(store, MON, 1, "buy", 100, symbol="AAA")
    order(store, MON, 2, "buy", 200, symbol="BBB", country="SE", currency="SEK")
    order(store, TUE, 3, "buy", 50, symbol="CCC")  # bought at Wednesday's opening, the ex-date: no dividend
    with store.engine.begin() as conn:
        conn.execute(store.table("dividends").insert(), [
            {"symbol": symbol, "ts": int(oslo(WED, 9).timestamp()), "ex_date": WED, "amount": amount,
             "currency": currency}
            for symbol, amount, currency in (("AAA.OL", 2.0, "NOK"), ("BBB.ST", 1.0, "SEK"), ("CCC.OL", 3.0, "NOK"))])

    account = paper.account(store)

    paid = {d["symbol"]: d for d in account["dividends"]}
    assert set(paid) == {"AAA", "BBB"} and paid["AAA"]["nok"] == 200.0 and paid["AAA"]["day"] == WED
    assert paid["BBB"]["nok"] == pytest.approx(200 * 0.95 * 0.85)  # after 15 % Swedish withholding tax
    assert account["dividends_nok"] == pytest.approx(200 + 200 * 0.95 * 0.85)


def test_a_dividend_yahoo_moved_to_another_date_counts_once(store):
    for day in (MON, TUE, WED, THU):
        snapshot(store, 1, day, 100, 100)
    order(store, MON, 1, "buy", 100, symbol="AAA")
    with store.engine.begin() as conn:
        conn.execute(store.table("dividends").insert(), [  # the same 2 NOK, first under Wednesday, then Thursday
            {"symbol": "AAA.OL", "ts": int(oslo(day, 9).timestamp()), "ex_date": day, "amount": 2.0,
             "currency": "NOK", "last_seen_at": seen}
            for day, seen in ((WED, oslo(WED, 22)), (THU, oslo(THU, 22)))])

    (paid,) = paper.account(store)["dividends"]
    assert paid["day"] == THU and paid["nok"] == 200.0


# Splits

def split(store, symbol, ex_date, numerator, denominator, *, seen=None):
    """A split as the Yahoo collector stores it: by default first seen by the nightly fetch on its ex-date."""
    with store.engine.begin() as conn:
        conn.execute(store.table("splits").insert().values(
            symbol=symbol, ts=int(oslo(ex_date, 9).timestamp()), ex_date=ex_date, numerator=numerator,
            denominator=denominator, first_seen_at=seen or oslo(ex_date, 22)))


def fetched_bar(store, symbol, day, opening, closing, seen):
    """Yahoo's daily bar as the fetch at ``seen`` last wrote it."""
    with store.engine.begin() as conn:
        conn.execute(store.table("price_bars").insert().values(
            symbol=symbol, interval="1d", ts=int(oslo(day, 9).timestamp()), open=opening, close=closing,
            last_seen_at=seen))


def test_a_split_in_a_holding_books_no_loss_and_its_dividend_and_sale_count_every_share(store):
    for day, (opening, closing) in ((MON, (100, 100)), (TUE, (100, 100)), (WED, (50, 50)), (THU, (50, 50)),
                                    (FRI, (50, 52))):
        snapshot(store, 1, day, opening, closing)  # 2:1 from Wednesday: Nordnet's prices as traded
    order(store, MON, 1, "buy", 100)  # Tuesday's opening: 10 029 NOK with courtage
    split(store, "S1.OL", WED, 2, 1)
    with store.engine.begin() as conn:  # 1 NOK a share after the split
        conn.execute(store.table("dividends").insert().values(
            symbol="S1.OL", ts=int(oslo(THU, 9).timestamp()), ex_date=THU, amount=1.0, currency="NOK"))
    order(store, THU, 1, "sell", 200)  # as the evening would order it: the 200 shares held

    a = paper.account(store)

    equity = {day: e for day, e, _ in a["history"]}
    assert equity[TUE] == equity[WED] == pytest.approx(paper.START - 29)  # 200 shares at 50: nothing lost
    (event,) = a["splits"]
    assert (event["day"], event["shares_before"], event["shares"], event["nok"]) == (WED, 100, 200, 0.0)
    (paid,) = a["dividends"]
    assert (paid["shares"], paid["nok"]) == (200, 200.0)
    _, sold = a["trades"]
    assert (sold["day"], sold["shares"], sold["planned"], sold["price"]) == (FRI, 200, 200, 50)
    assert sold["result"] == pytest.approx(10_000 - 29 - 10_029)  # the courtage, not half the position
    assert a["equity"] == pytest.approx(paper.START - 58 + 200) and a["positions"] == []


def test_a_reverse_split_pays_out_the_fraction_and_keeps_the_value_on_a_day_without_trades(store):
    for day in (MON, TUE, WED, THU, FRI):
        snapshot(store, 9, day, 100, 100)  # another holding, so Wednesday is a day of the account
    for day, price in ((MON, 10), (TUE, 10), (THU, 100), (FRI, 101)):  # 1:10 from Wednesday, untraded that day
        snapshot(store, 2, day, price, price)
    for day, (opening, closing) in ((MON, (1000, 1000)), (TUE, (1000, 1000)), (WED, (1000, 1000)),
                                    (THU, (1000, 1010)), (FRI, (1010, 1010))):
        index_bar(store, "OSEBX.OL", day, opening, closing)
    order(store, MON, 2, "buy", 1_234)  # 12 340 NOK at Tuesday's opening, 12 369 with courtage
    order(store, MON, 9, "buy", 100)  # 10 029
    split(store, "S2.OL", WED, 1, 10)
    order(store, THU, 2, "sell", 123)

    a = paper.account(store)

    # 123.4 new shares: Nordnet holds 123, and pays the 0.4 out at the price on the new basis (Tuesday's 10 × 10).
    (event,) = a["splits"]
    assert (event["day"], event["shares_before"], event["shares"]) == (WED, 1_234, 123)
    assert event["fraction"] == pytest.approx(0.4) and event["nok"] == pytest.approx(40.0)
    equity = {day: e for day, e, _ in a["history"]}
    assert equity[TUE] == pytest.approx(paper.START - 58)
    assert equity[WED] == pytest.approx(paper.START - 58) and equity[THU] == pytest.approx(paper.START - 58)
    # Thursday's index rise counts on what Wednesday's close held: 123 × 100 + 100 × 100 NOK.
    y = dict(a["yardstick"]["history"])
    assert y[THU] / y[WED] - 1 == pytest.approx(22_300 * 0.01 / equity[WED])
    sold = a["trades"][-1]
    assert (sold["day"], sold["shares"], sold["price"]) == (FRI, 123, 101)
    assert sold["result"] == pytest.approx(123 * 101 - 29 - 12_369 * 123 / 123.4)  # the fraction took its cost


def test_orders_decided_before_a_split_fill_on_its_basis(store):
    for day in (MON, TUE):
        snapshot(store, 1, day, 100, 100)
        snapshot(store, 3, day, 200, 200)
    snapshot(store, 1, WED, 50, 51)  # both 2:1 from Wednesday
    snapshot(store, 3, WED, 100, 100)
    for day, (opening, closing) in ((MON, (1000, 1000)), (TUE, (1000, 1000)), (WED, (1010, 1020))):
        index_bar(store, "OSEBX.OL", day, opening, closing)
    order(store, MON, 1, "buy", 100)  # 10 029 NOK at Tuesday's opening
    order(store, TUE, 1, "sell", 100)  # the evening before the ex-date: the 100 shares held then
    order(store, TUE, 3, "buy", 50)  # 10 000 NOK at Tuesday's price
    split(store, "S1.OL", WED, 2, 1)
    split(store, "S3.OL", WED, 2, 1)

    a = paper.account(store)

    _, sold, bought = a["trades"]
    assert (sold["day"], sold["shares"], sold["planned"], sold["price"]) == (WED, 200, 200, 50)
    assert sold["result"] == pytest.approx(10_000 - 29 - 10_029)
    assert (bought["day"], bought["shares"], bought["planned"], bought["price"]) == (WED, 100, 100, 100)
    # The yardstick: what was sold at Wednesday's opening was worth Tuesday's close, 200 × 50 NOK, and follows the
    # index to that opening; the purchase follows it from there.
    gain = 10_000 * (1010 / 1000 - 1) + 10_029 * (1020 / 1010 - 1)
    assert dict(a["yardstick"]["history"])[WED] == pytest.approx(paper.START * (1 + gain / (paper.START - 29)))


def test_the_export_calls_a_buy_filled_after_a_reverse_split_done_and_lists_the_split(store):
    for day in (MON, TUE):
        snapshot(store, 2, day, 10, 10)
    for day in (WED, THU):
        snapshot(store, 2, day, 100, 100)  # 1:10 from Wednesday
    order(store, MON, 2, "buy", 100)  # 1 000 NOK at Tuesday's opening
    order(store, TUE, 2, "buy", 1_234, sleeve="short")  # decided on Tuesday: 123 new shares at Wednesday's opening
    split(store, "S2.OL", WED, 1, 10)

    out = json.loads("".join(paper_page.export_json(store, oslo(THU, 22))))

    first, second = sorted(out["orders"], key=lambda o: o["decided_on"])
    assert (first["status"], first["note"]) == ("utført", None)
    assert second["status"] == "bortfalt"  # the stock was already held
    (event,) = out["splits"]
    assert (event["shares_before"], event["shares"], event["ratio"]) == (100, 10, 0.1)


def test_the_export_calls_a_buy_cut_after_a_split_partly_done_against_the_converted_plan(store):
    for day in (MON, TUE):
        snapshot(store, 2, day, 10, 10)
    snapshot(store, 2, WED, 100, 100)  # 1:10 from Wednesday
    order(store, TUE, 2, "buy", 1_234)  # 123 new shares at Wednesday's opening
    split(store, "S2.OL", WED, 1, 10)

    out = json.loads("".join(paper_page.export_json(store, oslo(WED, 22))))

    (o,) = out["orders"]
    (t,) = out["trades"]
    assert (t["shares"], t["planned"]) == (123, 123)
    assert (o["status"], o["note"]) == ("utført", None)  # not "123 av 1234 aksjer"


def test_yahoo_prices_and_dividends_fetched_after_a_split_are_turned_back_into_prices_as_traded(store):
    """Yahoo divides the prices before a split by its ratio once it knows of it; a fetch rewrites only its own range,
    so the stored bars before an ex-date are a mix: each is on the basis of the fetch that last wrote it."""
    snapshot(store, 1, MON, 100, 100)
    fetched_bar(store, "S1.OL", TUE, 102, 104, oslo(TUE, 22))  # before the split was known: as traded
    fetched_bar(store, "S1.OL", WED, 52, 53, oslo(THU, 22))  # rewritten by the fetch that stored the split
    snapshot(store, 1, THU, None, 54)  # the ex-date, 2:1; Nordnet missed the opening
    fetched_bar(store, "S1.OL", THU, 53, 54, oslo(THU, 22))
    split(store, "S1.OL", THU, 2, 1, seen=oslo(THU, 22))
    with store.engine.begin() as conn:  # 1 NOK a share, ex Wednesday, stored after the split as 0.5
        conn.execute(store.table("dividends").insert().values(
            symbol="S1.OL", ts=int(oslo(WED, 9).timestamp()), ex_date=WED, amount=0.5, currency="NOK",
            last_seen_at=oslo(FRI, 22)))
    order(store, MON, 1, "buy", 100)

    stocks = {1: {"symbol": "S1", "country": "NO"}}
    assert paper._prices(store, stocks, MON) == {1: {MON: (100, 100), TUE: (102, 104), WED: (104, 106),
                                                     THU: (53, 54)}}
    a = paper.account(store)
    (bought,) = a["trades"]
    assert (bought["day"], bought["price"]) == (TUE, 102)
    equity = {day: e for day, e, _ in a["history"]}
    cash = paper.START - 10_200 - 29
    assert equity[WED] == pytest.approx(cash + 100 + 100 * 106) and equity[THU] == pytest.approx(cash + 100 + 200 * 54)
    assert a["dividends"][0]["per_share"] == 1.0


def test_a_signal_on_paper_counts_a_split_in_its_five_days(store):
    from nordic_signals.advisor import paper_signals
    days = paper.market_days("NO", FRI, date(2026, 10, 30))
    for day, close in zip([FRI, *days[:5]], [100, 100, 100, 50, 51, 52.5], strict=True):  # 2:1 on the 3rd day
        snapshot(store, 7, day, 100 if close == 100 else 50, close)
    for day in [FRI, *days[:5]]:
        index_bar(store, "OSEBX.OL", day, 1000, 1000)
    split(store, "S7.OL", days[2], 2, 1)
    with store.engine.begin() as conn:
        conn.execute(store.table("dividends").insert().values(  # 0.5 NOK a share after the split: 1 NOK before
            symbol="S7.OL", ts=int(oslo(days[3], 9).timestamp()), ex_date=days[3], amount=0.5, currency="NOK"))
        conn.execute(store.table("paper_signals").insert().values(
            account=FIRST.name, decided_on=FRI, decided_at=oslo(FRI, 22, 45), instrument_id=7,
            signal_type="buyback_start", symbol="S7", name="Stock 7", country="NO", currency="NOK",
            ref_price=100, fx_rate=1.0, bought=False))

    (event,) = paper_signals.record(store, oslo(days[4], 19))["events"]

    assert event["status"] == "ferdig" and (event["entry_day"], event["exit_day"]) == (NEXT_MON, days[4])
    assert event["ret"] == pytest.approx(2 * 52.5 / 100 - 1 + 0.01) and event["dividend"] == pytest.approx(0.01)


# The evening's decisions, with a stand-in for the advisor

def pick(instrument_id, rank, *, eligible=True, price=100.0, signal=None, exclusion=None, sector=None):
    return paper.Pick(instrument_id, f"S{instrument_id}", f"Stock {instrument_id}", "NO", "NOK", price, 1.0,
                      eligible, rank if eligible else None, 1 - rank / 100 if rank else None, exclusion,
                      signal, "Nytt tilbakekjøpsprogram annonsert" if signal else None, sector)


class Advisor:
    def __init__(self):
        self.picks, self.signals, self.calls = [], [], []

    def __call__(self, store, policy, rebalance):
        self.calls.append((policy.account_value, rebalance))
        return paper.Scan(7 if rebalance else None, self.picks if rebalance else [], self.signals)


def trading_day(store, day, instruments, price=100.0):
    for instrument_id in instruments:
        snapshot(store, instrument_id, day, price, price)
    snapshot(store, 999, day, 50.0, 50.0, country="SE")  # Stockholm's closing prices are in too


def orders(store):
    t = store.table("paper_orders")
    return [dict(r) for r in store.query(t.select().order_by(t.c.id))]


def test_the_first_evening_buys_the_top_twelve_and_two_short_term_signals(store):
    advisor = Advisor()
    advisor.picks = [pick(100 + i, i + 1) for i in range(15)]
    advisor.signals = [pick(200 + i, 50 + i, signal="buyback_start") for i in range(3)]
    trading_day(store, MON, [100])
    sek_rate(store, MON, 0.95)

    summary = paper.decide(store, oslo(MON, 22, 45), scanner=advisor)

    assert summary["ok"] and summary["rebalance"] and summary["orders"] == 14
    assert advisor.calls == [(paper.START, True)]
    placed = orders(store)
    long_term = [o for o in placed if o["sleeve"] == "long"]
    assert [o["instrument_id"] for o in long_term] == [100 + i for i in range(12)]  # ranks 1-12
    assert all(o["shares"] == math.floor(37_500 / (100 * 1.0015)) for o in long_term)  # 450 000 / 12
    short_term = [o for o in placed if o["sleeve"] == "short"]
    assert [o["instrument_id"] for o in short_term] == [200, 201]  # two slots of 25 000 NOK
    assert short_term[0]["shares"] == math.floor(25_000 / (100 * 1.0015))
    assert short_term[0]["signal_type"] == "buyback_start" and placed[0]["recommendation_id"] == 7
    day = store.get("paper_days", account=FIRST.name, decided_on=MON)
    assert day["rebalance"] and day["orders"] == 14 and day["recommendation_id"] == 7
    assert any("1 kortsiktig signal" in note for note in day["notes"])
    assert day["fx"] == {"SEK": 0.95}  # the evening's rate, kept with the decision

    assert paper.decide(store, oslo(MON, 23), scanner=advisor)["note"] == "Allerede bestemt i kveld"


def test_it_needs_both_markets_closing_prices(store):
    advisor = Advisor()
    snapshot(store, 1, MON, 100, 100)  # Oslo's pages are in, Stockholm's are not
    assert paper.decide(store, oslo(MON, 22, 45), scanner=advisor)["note"] == "Mangler sluttkurser fra i dag"
    snapshot(store, 2, MON, 50, 50, country="SE")
    assert paper.decide(store, oslo(MON, 22, 45), scanner=advisor)["ok"] and advisor.calls


def test_it_waits_while_tonights_collection_is_cut_off_partway(store):
    for instrument_id in range(1, 21):  # Monday evening: 20 stocks in Stockholm
        snapshot(store, instrument_id, MON, 50, 50, country="SE")
    snapshot(store, 99, MON, 100, 100)
    for instrument_id in range(1, 11):  # Tuesday: the collection broke after half of them
        snapshot(store, instrument_id, TUE, 50, 50, country="SE")
    snapshot(store, 99, TUE, 100, 100)
    assert not paper._closed_today(store, TUE)
    for instrument_id in range(11, 19):  # 18 of 20 are enough
        snapshot(store, instrument_id, TUE, 50, 50, country="SE")
    assert paper._closed_today(store, TUE)


def test_a_retry_after_midnight_belongs_to_the_evening_before(store):
    advisor = Advisor()
    trading_day(store, MON, [1])
    summary = paper.decide(store, oslo(TUE, 1, 5), scanner=advisor)  # behind the nightly price job
    assert summary["ok"] and store.get("paper_days", account=FIRST.name, decided_on=MON)
    assert paper.evening_of(oslo(TUE, 5, 59)) == MON and paper.evening_of(oslo(TUE, 6)) == TUE


def test_orders_waiting_for_a_holiday_are_not_ordered_again(store):
    advisor = Advisor()
    advisor.signals = [pick(300 + i, 50 + i, signal="buyback_start") for i in range(3)]
    for day in (MON, TUE):
        trading_day(store, day, [1, 2])
    order(store, MON, 1, "buy", 100, sleeve="short", signal_type="buyback_start")
    order(store, MON, 2, "buy", 100, sleeve="short", signal_type="buyback_start")
    order(store, TUE, 1, "sell", 100, sleeve="short")  # its market is closed on Wednesday: still waiting
    order(store, TUE, 3, "buy", 100, sleeve="short", signal_type="buyback_start")
    state = paper.account(store)
    assert [o["instrument_id"] for o in state["pending"]] == [1, 3]

    with store.engine.begin() as conn:  # Wednesday evening: no new snapshot of stock 1, so its sale still waits
        conn.execute(store.table("paper_days").insert().values(
            account=FIRST.name, decided_on=MON, decided_at=oslo(MON, 22, 45), rebalance=True, equity=paper.START,
            cash=paper.START, orders=2, notes=[]))
    policy = paper.Policy(account_value=state["equity"], **FIRST.policy)
    orders, _ = paper._plan({**state, "positions": [{**p, "held_days": 5} for p in state["positions"]]}, policy,
                            paper.Scan(None, [], advisor.signals), False)
    # Stock 1's sale is already ordered; stock 2's is due; the pending buy of stock 3 holds the other slot.
    assert [(o["side"], o["instrument_id"]) for o in orders] == [("sell", 2), ("buy", 300)]


def test_a_buy_cut_below_the_smallest_position_lapses(store, monkeypatch):
    monkeypatch.setattr(paper, "START", 50_000.0)
    for day in (MON, TUE):
        snapshot(store, 1, day, 100, 100)
        snapshot(store, 2, day, 100, 100)
    order(store, MON, 1, "buy", 300)  # 30 000 NOK
    order(store, MON, 2, "buy", 240)  # 24 000 NOK, but only about 19 950 is left

    account = paper.account(store)

    assert [t["instrument_id"] for t in account["trades"]] == [1]
    assert account["lapsed"][0]["status"] == ("Ikke kjøpt: pengene som var igjen ved åpningen, ga en posisjon "
                                              "under 20 000 NOK")


def test_a_small_cut_from_a_higher_opening_is_kept(store, monkeypatch):
    monkeypatch.setattr(paper, "START", 20_100.0)
    snapshot(store, 1, MON, 100, 100)
    snapshot(store, 1, TUE, 101, 101)
    order(store, MON, 1, "buy", 200)  # 20 000 NOK at Monday's close

    (bought,) = paper.account(store)["trades"]

    assert bought["shares"] == 198 and bought["value"] < FIRST.policy["min_position"]  # 2 shares short: kept


def test_short_term_buys_fill_first_so_a_long_term_buy_takes_a_higher_opening(store, monkeypatch):
    monkeypatch.setattr(paper, "START", 62_500.0)
    snapshot(store, 1, MON, 100, 100)
    snapshot(store, 2, MON, 100, 100)
    snapshot(store, 1, TUE, 106, 106)  # opens 6 % higher
    snapshot(store, 2, TUE, 100, 100)
    order(store, MON, 1, "buy", 374)  # 37 400 NOK at Monday's close, planned first
    order(store, MON, 2, "buy", 249, sleeve="short", signal_type="buyback_start")  # 24 900 NOK

    short, long = paper.account(store)["trades"]

    assert (short["instrument_id"], short["shares"]) == (2, 249)  # all of it
    assert long["instrument_id"] == 1 and 0.9 * 374 < long["shares"] < 374  # cut, and still well above 20 000 NOK


def test_the_evening_orders_no_position_below_the_smallest(store):
    policy = paper.Policy(account_value=paper.START, **FIRST.policy)
    signals = [pick(300 + i, 50 + i, signal="buyback_start") for i in range(2)]

    placed, notes = paper._plan({"cash": 35_000.0, "positions": [], "pending": []}, policy,
                                paper.Scan(None, [], signals), False)

    # The first signal gets its 25 000 NOK slot; the 10 000 NOK left would be half the smallest position.
    assert [(o["instrument_id"], o["shares"]) for o in placed] == [(300, 249)]
    assert notes == ["1 kortsiktig signal ble ikke kjøpt: ingen ledig plass eller for lite penger."]


def waiting_buy(instrument_id, sleeve, shares):
    return {"instrument_id": instrument_id, "side": "buy", "sleeve": sleeve, "shares": shares, "ref_price": 100.0,
            "fx_rate": 1.0, "currency": "NOK"}


def test_a_waiting_long_buy_counts_toward_the_twelve(store):
    policy = paper.Policy(account_value=paper.START, **FIRST.policy)
    state = {"cash": 374 * 100.15 + 50_000 + 40_000,  # the waiting buy, the short-term part, and 40 000 more
             "positions": [{"instrument_id": 100 + i, "sleeve": "long", "value": 37_500.0} for i in range(11)],
             "pending": [waiting_buy(111, "long", 374)]}

    placed, notes = paper._plan(state, policy, paper.Scan(7, [pick(100 + i, i + 1) for i in range(14)], []), True)

    assert placed == [] and notes == []  # eleven held and one on its way: twelve


def test_a_waiting_short_buys_money_is_not_held_back_twice(store):
    policy = paper.Policy(account_value=paper.START, **FIRST.policy)
    state = {"cash": 450_000 + 250 * 100.15,  # the long part's money, and the waiting short-term buy's
             "positions": [{"instrument_id": 50, "sleeve": "short", "value": 25_000.0, "held_days": 1}],
             "pending": [waiting_buy(51, "short", 250)]}

    placed, notes = paper._plan(state, policy, paper.Scan(7, [pick(100 + i, i + 1) for i in range(12)], []), True)

    # The short-term part is full, one held and one on its way, so all of the rest buys the twelve.
    assert [o["shares"] for o in placed] == [374] * 12 and notes == []


def test_it_waits_for_closing_prices_and_rests_on_holidays(store):
    advisor = Advisor()
    snapshot(store, 1, FRI, 100, 100)  # Friday's prices, seen again on Monday evening: nothing traded today
    with store.engine.begin() as conn:
        conn.execute(store.table("nordnet_observations").insert().values(
            instrument_id=1, observed_at=oslo(MON, 22, 30), tick_at=oslo(FRI, 16, 20), last=100))
    assert paper.decide(store, oslo(MON, 22, 45), scanner=advisor) == {"ok": False,
                                                                       "note": "Mangler sluttkurser fra i dag"}
    christmas = paper.decide(store, oslo(date(2026, 12, 25), 22, 45), scanner=advisor)
    assert christmas == {"ok": True, "note": "Børsene var stengt i dag"} and advisor.calls == []


def test_short_term_positions_are_sold_after_five_trading_days(store):
    advisor = Advisor()
    advisor.signals = [pick(200, 30, signal="insider_cluster")]
    trading_day(store, MON, [1])
    paper.decide(store, oslo(MON, 22, 45), scanner=advisor)  # also the first rebalance, with nothing to buy
    advisor.signals = []
    for day in (TUE, WED, THU, FRI):
        trading_day(store, day, [1, 200])
        assert paper.decide(store, oslo(day, 22, 45), scanner=advisor)["orders"] == 0
    trading_day(store, NEXT_MON, [1, 200])

    paper.decide(store, oslo(NEXT_MON, 22, 45), scanner=advisor)

    (sell,) = [o for o in orders(store) if o["side"] == "sell"]
    assert sell["instrument_id"] == 200 and sell["reason"] == "Holdt i 5 handelsdager"
    assert advisor.calls[-1] == (pytest.approx(paper.account(store)["equity"]), False)  # not a rebalance evening


def test_the_monthly_rebalance_keeps_holdings_still_near_the_top(store):
    advisor = Advisor()
    advisor.picks = [pick(100 + i, i + 1) for i in range(12)]
    trading_day(store, date(2026, 10, 30), [*range(100, 112)])
    paper.decide(store, oslo(date(2026, 10, 30), 22, 45), scanner=advisor)
    november = date(2026, 11, 2)
    trading_day(store, november, [*range(100, 112)])
    advisor.picks = [
        *(pick(300 + i, i + 1) for i in range(3)),  # new names at the top
        pick(100, 20),  # down, but still among the best 24: kept
        pick(101, 30),  # below 24: sold
        pick(102, None, eligible=False, exclusion="P/E under 4"),  # no longer eligible: sold
        *(pick(103 + i, 4 + i) for i in range(9)),
    ]

    summary = paper.decide(store, oslo(november, 22, 45), scanner=advisor)

    assert summary["rebalance"]
    placed = [o for o in orders(store) if o["decided_on"] == november]
    sold = {o["instrument_id"]: o["reason"] for o in placed if o["side"] == "sell"}
    assert sold == {101: "Falt til plass 30; beholdes bare til og med plass 24",
                    102: "Ikke lenger kvalifisert: P/E under 4"}
    assert [o["instrument_id"] for o in placed if o["side"] == "buy"] == [300, 301]  # back to 12 positions


def test_the_page_and_the_logs(store, make_client, monkeypatch):
    for day in (MON, TUE, WED):
        snapshot(store, 1, day, 100, 101)
        snapshot(store, 2, day, 50, 52)
        snapshot(store, 3, day, 100, 100)
        sek_rate(store, day, 0.95)
    order(store, MON, 1, "buy", 100)
    order(store, MON, 2, "buy", 200, country="SE", currency="SEK", sleeve="short", signal_type="insider_cluster")
    order(store, WED, 1, "sell", 100)  # still waiting for Thursday's opening
    order(store, MON, 3, "buy", 10_000)  # far more than the cash left: cut at the opening
    for day, level in ((MON, 1000), (TUE, 1010), (WED, 1005)):
        index_bar(store, "OSEBX.OL", day, level, level)
        index_bar(store, "^OMXSBGI", day, 2 * level, 2 * level)
    with store.engine.begin() as conn:
        conn.execute(store.table("paper_days").insert().values(
            account=FIRST.name, decided_on=MON, decided_at=oslo(MON, 22, 45), rebalance=True,
            recommendation_id=None, model_version="v2", equity=paper.START, cash=paper.START, orders=2,
            notes=["Første kveld"]))

    monkeypatch.setattr(paper_page, "utcnow", lambda: oslo(WED, 23))
    with make_client() as client:
        page = client.get("/lekepenger").text
        spreadsheet = client.get("/lekepenger/export.csv")
        log = client.get("/lekepenger/export.json")
        monkeypatch.setattr(paper_page, "utcnow", lambda: oslo(THU, 11))  # Oslo is open, Thursday's price not in
        opened = client.get("/lekepenger").text

    assert "Lekepenger" in page and "Stock 1" in page and "Første kveld" in page and "Oslo Børs" in page
    assert "Venter på åpningen" in page and "Kortsiktig" in page and page.count("<svg") == 1
    assert f"til sluttkurs {fmt_day(WED)}" in page
    assert "Utført ved åpningen, venter på kursen" in opened and "Venter på åpningen" not in opened
    assert "utført ved åpningen" in opened and "til sluttkurs" in opened  # Thursday is not priced yet
    header, *rows = csv.reader(io.StringIO(spreadsheet.text.lstrip("﻿")), delimiter=";")
    assert len(rows) == 3 and "Kurtasje (NOK)" in header
    assert "planlagt" in page and "90&nbsp;% av aksjene, faller" in page
    assert "Mot indeksene" in page and "poeng" in page and 'class="yardstick"' in page
    assert spreadsheet.headers["content-disposition"].startswith('attachment; filename="lekepenger-')
    data = log.json()
    assert list(data) == ["meta", "days", "orders", "trades", "positions", "dividends", "splits", "equity",
                          "signals", "finished_accounts"]
    assert data["meta"]["fees"]["courtage_min_nok"] == 29.0 and len(data["equity"]) == 2
    assert data["meta"]["provisional"] is False and data["equity"][-1]["provisional"] is False
    assert paper_page._provisional({"valued_on": THU}, oslo(THU, 11))  # Thursday at prices during the day
    assert not paper_page._provisional({"valued_on": THU}, oslo(THU, 18, 30))
    assert data["meta"]["yardstick"]["indexes"]["NO"]["yahoo"] == "OSEBX.OL" and data["equity"][-1]["yardstick"] > 0
    assert [o["status"] for o in data["orders"]] == ["utført", "utført", "delvis utført", "venter"]  # by evening
    assert data["orders"][2]["note"].endswith("aksjer: ikke nok penger ved åpningen")


@pytest.fixture
def make_client(db_url, monkeypatch):
    from fastapi.testclient import TestClient

    from nordic_signals.web import app as web

    def make():
        for name in ("APP_PASSWORD", "RAILWAY_ENVIRONMENT_ID", "SECRET_KEY"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("SCHEDULER", "off")
        return TestClient(web.create_app(db_url))
    return make


def test_the_play_moneys_recommendations_stay_off_the_advice_page(store):
    from nordic_signals.advisor import recommend
    from nordic_signals.advisor.allocation import Policy
    from nordic_signals.web import queries

    mine = recommend.create(store, Policy(200_000))
    recommend.create(store, Policy(paper.START, **FIRST.policy), origin=paper.ORIGIN)
    assert [r["id"] for r in queries.recent_recommendations(store)] == [mine]
    assert queries.last_policy(store)["account_value"] == 200_000


def test_weekends_are_not_trading_days():
    assert paper.market_days("SE", FRI, NEXT_MON + timedelta(days=1)) == [NEXT_MON, NEXT_MON + timedelta(days=1)]


# The second version, and the signals on paper

def test_the_rebalance_takes_at_most_three_from_one_sector(store):
    advisor = Advisor()
    advisor.picks = [pick(100 + i, i + 1, sector="Energy" if i < 5 else None) for i in range(15)]
    trading_day(store, MON, [100])

    paper.decide(store, oslo(MON, 22, 45), scanner=advisor)

    bought = [o["instrument_id"] for o in orders(store)]
    assert bought == [100, 101, 102, *range(105, 114)]  # ranks 4 and 5 are a fourth and fifth from Energy
    assert any("sektoren" in n for n in store.get("paper_days", account=FIRST.name, decided_on=MON)["notes"])


def test_the_next_version_starts_with_its_own_rules_on_its_first_evening(store, make_client, monkeypatch):
    monkeypatch.setattr(paper, "VERSIONS", (FIRST, SECOND))
    advisor = Advisor()
    advisor.picks = [pick(100 + i, i + 1) for i in range(14)]
    advisor.signals = [pick(300, 50, signal="buyback_start")]
    last_friday, first_monday = date(2026, 10, 30), SECOND.first_evening
    decided = []
    for day in (last_friday - timedelta(days=1), last_friday, first_monday):  # each evening sees that day's prices
        trading_day(store, day, [*range(100, 114), 300])
        decided.append(paper.decide(store, oslo(day, 22, 45), scanner=advisor))
    trading_day(store, first_monday + timedelta(days=1), [*range(100, 114), 300])
    _, first, second = decided

    assert (first["account"], second["account"]) == (FIRST.name, SECOND.name)
    # Its last evening orders nothing: the orders would fill after the next version took over.
    assert first["orders"] == 0 and first["notes"][0].startswith(f"Siste kveld for {FIRST.name}")
    assert second["rebalance"]  # a new version starts with a rebalance
    placed = [o for o in orders(store) if o["account"] == SECOND.name]
    assert len(placed) == 12 and {o["sleeve"] for o in placed} == {"long"}  # all of it long-term; no signal bought
    # Thursday is too near the end for a short-term trade to finish its 5 days: the signal is only on paper.
    assert [o["sleeve"] for o in orders(store) if o["account"] == FIRST.name].count("short") == 0
    thursday = store.get("paper_days", account=FIRST.name, decided_on=last_friday - timedelta(days=1))
    assert any("kontoen avsluttes før de rekker 5 handelsdager" in note for note in thursday["notes"])
    days = store.get("paper_days", account=SECOND.name, decided_on=first_monday)
    assert "1 kortsiktig signal ført opp på papir." in days["notes"]
    logged = store.query(store.table("paper_signals").select())
    assert [(r["account"], r["bought"]) for r in logged] == [(FIRST.name, False), (FIRST.name, False),
                                                            (SECOND.name, False)]

    assert not paper._rebalance_due(store, date(2026, 12, 1), SECOND)  # then quarterly: January, April, ...
    assert paper._rebalance_due(store, date(2027, 1, 4), SECOND)

    later = oslo(first_monday + timedelta(days=1), 12)
    assert paper.account(store, later)["account"] == SECOND.name
    (done,) = paper.finished(store, later)
    assert done["name"] == FIRST.name and done["until"] == last_friday
    old = paper.account(store, later, FIRST)  # it ends at its last close, though its holdings were never sold
    assert old["history"][-1][0] == last_friday and old["valued_on"] == last_friday and not old["pending"]
    monkeypatch.setattr(paper_page, "utcnow", lambda: later)
    with make_client() as client:
        page = client.get("/lekepenger").text
        old_page = client.get(f"/lekepenger?konto={FIRST.name}").text
        old_csv = client.get(f"/lekepenger/export.csv?konto={FIRST.name}")
        old_log = client.get(f"/lekepenger/export.json?konto={FIRST.name}").json()
        new_csv = client.get("/lekepenger/export.csv")
        unknown = client.get("/lekepenger?konto=lekepenger-9").status_code
        missing = client.get("/lekepenger/export.json?konto=lekepenger-9").status_code
    assert "januar, april, juli og oktober, og den første dagen kontoen var i gang" in " ".join(page.split())
    assert f'href="/lekepenger/export.json?konto={FIRST.name}"' in page
    assert "En avsluttet konto" in old_page and "Forrige konto" not in old_page
    assert f'filename="{FIRST.name}-' in old_csv.headers["content-disposition"]
    assert f'filename="{SECOND.name}-' in new_csv.headers["content-disposition"]
    assert len(old_csv.text.strip().splitlines()) == 1 + len(old["trades"]) and old["trades"]
    assert old_log["meta"]["account"] == FIRST.name and old_log["meta"]["finished"]
    assert {d["decided_on"] for d in old_log["days"]} == {str(last_friday - timedelta(days=1)), str(last_friday)}
    assert (unknown, missing) == (404, 404)


def test_signals_are_followed_on_paper_once_each(store):
    from nordic_signals.advisor import paper_signals
    days = paper.market_days("NO", FRI, date(2026, 10, 30))
    for day, close in zip([FRI, *days[:6]], [100, 101, 102, 103, 104, 105, 106], strict=True):
        snapshot(store, 7, day, close - 1 if day != FRI else 100, close)
        index_bar(store, "OSEBX.OL", day, 1000, 1000 + (day - FRI).days)
    with store.engine.begin() as conn:
        for decided_on in (FRI, NEXT_MON, days[5]):  # the same signal on Monday is the same event; the 6th day a new one
            conn.execute(store.table("paper_signals").insert().values(
                account=FIRST.name, decided_on=decided_on, decided_at=oslo(decided_on, 22, 45), instrument_id=7,
                signal_type="buyback_start", symbol="S7", name="Stock 7", country="NO", currency="NOK",
                ref_price=100, fx_rate=1.0, bought=False))

    record = paper_signals.record(store, oslo(days[5], 18))

    newer, older = record["events"]
    assert newer["status"] == "venter" and older["status"] == "ferdig"
    # Bought at Monday's opening (100), sold at the 5th trading day's close (105), against OSEBX from 1000 at that
    # opening to Friday's close.
    assert (older["entry_day"], older["exit_day"]) == (NEXT_MON, days[4])
    assert older["ret"] == pytest.approx(105 / 100 - 1)
    assert older["net"] == pytest.approx(0.05 - older["costs"]) and older["costs"] == pytest.approx(0.003, abs=1e-4)
    assert older["excess"] == pytest.approx(older["net"] - ((1000 + (days[4] - FRI).days) / 1000 - 1))
    assert record["total"]["n"] == 1 and record["types"][0]["label"] == "Nytt tilbakekjøpsprogram"


def test_a_signal_counts_its_dividend_and_only_closed_days_and_waits_for_the_index(store):
    from nordic_signals.advisor import paper_signals
    days = paper.market_days("NO", FRI, date(2026, 10, 30))
    exit_day = days[4]
    for day in [FRI, *days[:5]]:
        snapshot(store, 7, day, 100, 100 if day < days[2] else 95)  # 5 NOK paid out, ex-date the 3rd day
    for day in [FRI, *days[:4]]:
        index_bar(store, "OSEBX.OL", day, 1000, 1000)
    with store.engine.begin() as conn:
        conn.execute(store.table("dividends").insert().values(
            symbol="S7.OL", ts=int(oslo(days[2], 9).timestamp()), ex_date=days[2], amount=5.0, currency="NOK"))
        for decided_on, bought in ((FRI, False), (NEXT_MON, True)):  # ordered on the event's second evening
            conn.execute(store.table("paper_signals").insert().values(
                account=FIRST.name, decided_on=decided_on, decided_at=oslo(decided_on, 22, 45), instrument_id=7,
                signal_type="buyback_start", symbol="S7", name="Stock 7", country="NO", currency="NOK",
                ref_price=100, fx_rate=1.0, bought=bought))

    (during,) = paper_signals.record(store, oslo(exit_day, 11))["events"]  # the exit day is not over
    (evening,) = paper_signals.record(store, oslo(exit_day, 19))["events"]  # over, but the index's close is missing
    index_bar(store, "OSEBX.OL", exit_day, 1000, 1000)
    done = paper_signals.record(store, oslo(exit_day, 19))

    assert during["status"] == "venter" and during["bought"]
    assert evening["status"] == "venter på indeksen" and evening["excess"] is None
    (event,) = done["events"]
    assert event["status"] == "ferdig" and done["total"]["n"] == 1
    assert event["ret"] == pytest.approx(0.0) and event["dividend"] == pytest.approx(0.05)  # 95 + 5 for 100
    assert event["excess"] == pytest.approx(-event["costs"])


def test_a_missing_index_opening_counts_from_the_close_before():
    from nordic_signals.advisor import paper_signals
    index = {FRI: (1000, 1000), NEXT_MON: (None, 1030), date(2026, 10, 16): (1030, 1030)}
    assert paper_signals._index_return(index, NEXT_MON, date(2026, 10, 16)) == pytest.approx(0.03)
    assert paper_signals._index_return(index, NEXT_MON, date(2026, 10, 15)) is None


def test_a_new_account_says_its_first_decision_is_tonight_while_the_evening_runs(store, monkeypatch):
    monkeypatch.setattr(paper, "VERSIONS", (FIRST, SECOND))
    first_monday = SECOND.first_evening
    at_noon = paper_page._first_evening(store, SECOND, oslo(first_monday, 12))
    late = paper_page._first_evening(store, SECOND, oslo(first_monday, 22))
    after_midnight = paper_page._first_evening(store, SECOND, oslo(first_monday + timedelta(days=1), 0, 30))
    assert at_noon == (datetime.combine(first_monday, paper.EVENING, paper.timezone.utc), False)
    assert late[1] and after_midnight[1]  # the nightly set may still run; the decision is made that same night


def test_the_second_accounts_first_evening_runs_on_the_real_advisor(store):
    """lekepenger-2's first evening through the real scan (a whole recommendation with its policy), not a stand-in."""
    from conftest import seed_universe

    from nordic_signals.advisor import Policy
    now = seed_universe(store)
    state = paper.account(store, now, SECOND)
    policy = Policy(account_value=state["equity"], **SECOND.policy)

    tonight = paper.scan(store, policy, True)
    placed, notes = paper._plan(state, policy, tonight, True, SECOND.hold_rank)

    picks = {p.symbol: p for p in tonight.picks}
    assert picks["GRW"].exclusion.startswith("Ikke notert på regulert marked (ASK-filteret tar bare med")
    assert placed and {(o["side"], o["sleeve"]) for o in placed} == {("buy", "long")}
    assert {o["symbol"] for o in placed} <= {p.symbol for p in tonight.picks if p.eligible}
    assert tonight.signals  # BBB's buyback: no short-term order, whether or not it is also a long-term pick


def test_the_signal_record_names_the_account_that_ordered_it_and_shows_a_spread_only_from_ten(store, make_client,
                                                                                               monkeypatch):
    monkeypatch.setattr(paper, "VERSIONS", (FIRST, SECOND))
    events = [{"decided_on": FRI, "symbol": "S7", "name": "Stock 7", "signal_type": "buyback_start", "account": FIRST.name,
               "bought": True, "status": "ferdig", "net": 0.02, "excess": 0.01},
              {"decided_on": NEXT_MON, "symbol": "S8", "name": "Stock 8", "signal_type": "buyback_start",
               "account": SECOND.name, "bought": False, "status": "venter", "net": None, "excess": None}]

    def record(n):
        return {"events": events, "types": [],
                "total": {"n": n, "mean": 0.01, "se": 0.004, "t": 2.5, "won": n}}

    later = oslo(SECOND.first_evening + timedelta(days=1), 12)
    monkeypatch.setattr(paper_page, "utcnow", lambda: later)
    with store.engine.begin() as conn:
        conn.execute(store.table("paper_days").insert().values(
            account=SECOND.name, decided_on=SECOND.first_evening + timedelta(days=1), decided_at=later,
            rebalance=False, orders=0, notes=[]))
    pages = {}
    for n in (2, 10):
        monkeypatch.setattr(paper_page.paper_signals, "record", lambda _store, _now, n=n: record(n))
        with make_client() as client:
            pages[n] = " ".join(client.get("/lekepenger").text.split())
    assert f"<td>{FIRST.name}</td>" in pages[2] and "<td>–</td>" in pages[2]  # who ordered it, if anyone
    assert "(± 0,40" not in pages[2] and "(± 0,40" in pages[10]
    assert "Signaler på papir" in pages[2]  # lekepenger-2 buys no short-term signals


# The themes behind a rebalance (advisor.coverage), and the rebalance as if decided now

def stored_lines(store, rec_id, volatility):
    """A recommendation's stored lines: per country, four eligible stocks, ``volatility[country]`` of them with a
    volatility; low volatility counts in a country when at least half have one, as in scoring."""
    rows = []
    for country, have in volatility.items():
        counted = have >= 2
        for k in range(4):
            rows.append({"recommendation_id": rec_id, "instrument_id": 1000 * rec_id + 10 * len(rows) + k,
                         "symbol": f"{country}{k}", "country": country, "eligible": True, "rank": len(rows) + 1,
                         "themes": {"value": 0.5, "quality": 0.5, "momentum": 0.5,
                                    "low_vol": 0.5 if counted and k < have else None},
                         "features": {"volatility": 0.2 if k < have else None}})
    with store.engine.begin() as conn:
        conn.execute(store.table("scores").insert(), rows)


def rebalance_day(store, day, rec_id):
    with store.engine.begin() as conn:
        conn.execute(store.table("paper_days").insert().values(
            account=FIRST.name, decided_on=day, decided_at=oslo(day, 22, 45), rebalance=True, recommendation_id=rec_id,
            equity=paper.START, cash=paper.START, orders=0, notes=[]))


def test_a_rebalance_evening_notes_the_themes_and_what_changed_since_the_last_one(store):
    """lekepenger-2's book was chosen on 2 Nov 2026 without low volatility in Sweden; the theme came back with the
    price history, not with the stocks. The evening says so, and its orders are the same as without the notes."""
    november = date(2026, 11, 2)
    stored_lines(store, 7, {"NO": 2, "SE": 1})  # the last rebalance: Norway half covered, Sweden off
    rebalance_day(store, MON, 7)
    stored_lines(store, 8, {"NO": 4, "SE": 4})  # tonight: both fully covered
    picks = [pick(100 + i, i + 1) for i in range(14)]
    trading_day(store, november, [100])
    summary = paper.decide(store, oslo(november, 22, 45),
                           scanner=lambda _store, _policy, rebalance: paper.Scan(8 if rebalance else None, picks, []))

    assert summary["rebalance"] and summary["recommendation_id"] == 8
    assert [o["instrument_id"] for o in orders(store)] == [100 + i for i in range(12)]  # as before: ranks 1-12
    themes, change = store.get("paper_days", account=FIRST.name, decided_on=november)["notes"][-2:]
    assert themes == ("Temaene i rangeringen: I Norge (4 kvalifiserte aksjer) teller verdi, kvalitet, momentum og "
                      "lav volatilitet, og 4 av 4 har volatilitet (100\u00a0%). I Sverige (4 kvalifiserte aksjer) "
                      "teller verdi, kvalitet, momentum og lav volatilitet, og 4 av 4 har volatilitet (100\u00a0%).")
    assert change.startswith(f"Siden forrige ombalansering {fmt_day(MON)} (anbefaling 7): Lav volatilitet teller nå "
                             "i Sverige (100\u00a0% av de kvalifiserte aksjene har volatilitet), men var slått av der "
                             "da (25\u00a0%). I Norge har 100\u00a0% av de kvalifiserte aksjene volatilitet nå, mot "
                             "50\u00a0% da.")
    assert change.endswith("en del av kveldens kjøp og salg kommer av dette.")


def test_the_first_rebalance_only_notes_its_themes_and_other_evenings_none(store):
    stored_lines(store, 8, {"NO": 4, "SE": 1})
    picks = [pick(100 + i, i + 1) for i in range(3)]

    def scanner(_store, _policy, rebalance):
        return paper.Scan(8 if rebalance else None, picks, [])

    trading_day(store, MON, [100])
    first = paper.decide(store, oslo(MON, 22, 45), scanner=scanner)["notes"]
    trading_day(store, TUE, [100])
    second = paper.decide(store, oslo(TUE, 22, 45), scanner=scanner)["notes"]

    (themes,) = [n for n in first if n.startswith("Temaene")]
    assert themes.endswith("I Sverige (4 kvalifiserte aksjer) teller verdi, kvalitet og momentum; lav volatilitet er "
                           "slått av, for bare 1 av 4 (25\u00a0%) har nok kurshistorikk til volatilitet, og det "
                           "trengs minst 50\u00a0%.")
    assert not any(n.startswith("Siden forrige") for n in first)
    assert not any(n.startswith(("Temaene", "Siden forrige")) for n in second)  # not a rebalance evening


def test_the_theme_notes_never_stop_the_evenings_orders(store, monkeypatch):
    def broken(*_args, **_kwargs):
        raise ValueError("bad JSON")
    monkeypatch.setattr(paper.coverage, "stored", broken)
    picks = [pick(100 + i, i + 1) for i in range(12)]
    trading_day(store, MON, [100])

    summary = paper.decide(store, oslo(MON, 22, 45), scanner=lambda *_: paper.Scan(8, picks, []))

    assert summary["ok"] and summary["orders"] == 12 and not any("Temaene" in n for n in summary["notes"])


def test_the_preview_plans_the_rebalance_as_decide_would_and_stores_nothing(store, monkeypatch):
    """lekepenger-2's rebalance as if decided now, on the real advisor: the same orders as the planning of a
    rebalance evening on scan's stored recommendation, without storing a recommendation, an order or an evening."""
    from conftest import seed_universe
    from sqlalchemy import func, select
    now = seed_universe(store)
    held = {"currency": "NOK", "country": "NO", "sleeve": "long", "signal_type": None, "held_days": 40,
            "price": 100.0, "rate": 1.0}
    state = {"equity": paper.START, "cash": paper.START - 60_000, "pending": [], "positions": [
        {**held, "instrument_id": 1, "symbol": "AAA", "name": "AAA Corp", "shares": 300, "value": 30_000.0},
        {**held, "instrument_id": 3, "symbol": "CCC", "name": "CCC Corp", "shares": 10_000, "value": 30_000.0},
    ]}  # AAA is still near the top; CCC's price is now below 5 NOK
    monkeypatch.setattr(paper, "account", lambda _store, _now=None, _version=None: state)

    def counts():
        return {t.name: store.scalar(select(func.count()).select_from(t)) for t in store.metadata.sorted_tables}
    before = counts()
    preview = paper.preview(store, now, SECOND)
    assert counts() == before

    policy = paper.Policy(account_value=paper.START, **SECOND.policy)
    planned, notes = paper._plan(state, policy, paper.scan(store, policy, True), True, SECOND.hold_rank)
    keys = ("side", "sleeve", "symbol", "name", "country", "shares", "rank", "score", "reason")
    assert preview["orders"] == [{k: o[k] for k in keys} for o in planned] and preview["plan_notes"] == notes
    assert ("sell", "CCC", "Ikke lenger kvalifisert: Aksjekurs under 5 NOK") in {
        (o["side"], o["symbol"], o["reason"]) for o in preview["orders"]}
    assert {h["symbol"]: h["sold"] for h in preview["holdings"]} == {"AAA": False, "CCC": True}
    assert preview["account"] == SECOND.name and preview["coverage"]["SE"]["themes"]["low_vol"]["missing"]
    assert preview["notes"][0].startswith("Temaene i rangeringen: I Norge (2 kvalifiserte aksjer)")  # GRW: no ASK
