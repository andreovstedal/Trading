"""The play-money crypto account: Firi's prices, the daily closes, the trend rule, rebalancing and the page."""

import csv
import io
import re
from datetime import date, datetime, time, timedelta, timezone

import httpx
import pytest
from sqlalchemy import func, select

from nordic_signals import crypto, pumpfun
from nordic_signals.collectors.crypto import CryptoCollector
from nordic_signals.web import app as web
from nordic_signals.web import crypto_page

T0 = crypto.STARTED_AT  # Tuesday 6 October 2026, 00:00 UTC
DEPTH = "https://api.firi.com/v2/markets/"
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/"
SPREAD = 0.01  # between the best bid and ask
KEPT = 1 / ((1 + SPREAD / 2) * (1 + crypto.FEE))  # what a purchase is worth at the middle price, per krone spent


def mids(**changes):
    prices = {"BTCNOK": 800_000.0, "ETHNOK": 25_000.0, "XRPNOK": 14.0, "ADANOK": 2.5, "SOLNOK": 1_000.0}
    return {**prices, **{f"{symbol}NOK": price for symbol, price in changes.items()}}


def quotes(store, at, prices):
    with store.engine.begin() as conn:
        conn.execute(store.table("crypto_quotes").insert(), [
            {"market": m, "at": at, "bid": p * (1 - SPREAD / 2), "ask": p * (1 + SPREAD / 2)} for m, p in prices.items()])


def closes(store, symbol, last_day, values):
    """Daily closes in USD, the last on ``last_day``."""
    days = [last_day - timedelta(days=i) for i in range(len(values))][::-1]
    with store.engine.begin() as conn:
        conn.execute(store.table("price_bars").insert(), [
            {"symbol": symbol, "interval": "1d", "ts": int(datetime.combine(d, time(0), timezone.utc).timestamp()),
             "close": v, "currency": "USD"} for d, v in zip(days, values, strict=True)])


def rising(store, last_day, coins=crypto.COINS):
    """Closes rising steadily up to ``last_day``: well above their 200-day average."""
    for c in coins:
        closes(store, c.yahoo, last_day, [100.0 + i for i in range(240)])


def pump(store, *points, version="pf3", account="take_profit_100_c"):
    """The pump.fun main account's value in SOL."""
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_equity").insert(), [
            {"at": at, "cash": equity, "positions": 0.0, "equity": equity, "open_positions": 0,
             "screen_version": v, "account": account}
            for at, equity, v in ((p[0], p[1], p[2] if len(p) > 2 else version) for p in points)])


def followed(store, *readings):
    """Readings of the followed pump.fun account: (at, value, cash, open positions), all in SOL."""
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_equity").insert(), [
            {"at": at, "cash": cash, "positions": equity - cash, "equity": equity, "open_positions": n,
             "screen_version": "pf3", "account": "take_profit_100_c"} for at, equity, cash, n in readings])


def launch(store, created):
    """A launch found by the pump.fun collector."""
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_tokens").insert().values(
            mint=f"m{created.timestamp()}", created_at=created, discovered_at=created, sampled=False, status="skipped",
            misses=0))


def first_of(year, month):
    return datetime(year, month, 1, 0, 5, tzinfo=timezone.utc)  # the first prices after the month's decision


def trades(account, since=None):
    return [(t["side"], t["asset"]) for t in account["trades"] if since is None or t["at"] >= since]


# When it decides

def test_decisions_are_on_mondays_and_the_first_of_the_month():
    until = datetime(2026, 11, 3, tzinfo=timezone.utc)
    days = [(at.date(), kind) for at, kind in crypto.decisions(until, trend=True)]
    assert days == [(date(2026, 10, 6), "start"), (date(2026, 10, 12), "week"), (date(2026, 10, 19), "week"),
                    (date(2026, 10, 26), "week"), (date(2026, 11, 1), "month"), (date(2026, 11, 2), "week")]
    assert [kind for _, kind in crypto.decisions(until, trend=False)] == ["start", "month"]
    assert crypto.decisions(T0 - timedelta(hours=1), trend=True) == []
    assert crypto.upcoming(T0 - timedelta(hours=1)) == {"start": T0}
    assert crypto.upcoming(T0 + timedelta(hours=12)) == {"week": datetime(2026, 10, 12, tzinfo=timezone.utc),
                                                         "month": datetime(2026, 11, 1, tzinfo=timezone.utc)}


def test_the_trend_rule_compares_the_latest_close_with_its_200_day_average():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(201)]
    view = crypto.trend((days, [100.0] * 200 + [110.0]), date(2026, 12, 1))
    assert view["above"] and view["day"] == days[-1] and view["average"] == pytest.approx(100.05)
    assert crypto.trend((days, [100.0] * 200 + [90.0]), date(2026, 12, 1))["above"] is False
    assert crypto.trend((days, [100.0] * 200 + [500.0]), days[-1])["close"] == 100.0  # not that day's own close
    assert crypto.trend((days[:199], [100.0] * 199), date(2026, 12, 1)) is None and crypto.trend(None, T0) is None


# The account

def test_the_start_buys_each_part_at_firis_prices(store):
    rising(store, date(2026, 10, 5))
    pump(store, (T0 - timedelta(minutes=10), 10.0), (T0 + timedelta(minutes=30), 12.0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    quotes(store, T0 + timedelta(hours=1), mids())

    a = crypto.account(store, T0 + timedelta(hours=2))

    assert a["started_at"] == T0 + timedelta(minutes=5) and a["pending"] == []
    assert trades(a) == [("buy", "BTC"), ("buy", "ETH"), ("buy", "XRP"), ("buy", "ADA"), ("buy", "SOL"),
                         ("buy", "pump.fun")]
    btc = a["trades"][0]
    assert btc["cash"] == pytest.approx(-25_000) and btc["price"] == 800_000 * (1 + SPREAD / 2)
    assert btc["qty"] == pytest.approx(25_000 / (800_000 * (1 + SPREAD / 2) * (1 + crypto.FEE)))
    assert btc["fee"] == pytest.approx(btc["value"] * crypto.FEE) and btc["spread"] == pytest.approx(btc["qty"] * 4_000)
    assert btc["reason"] == "Start: 25 % av kontoen"
    sol = 20_000 / (1_005 * (1 + crypto.FEE))
    assert a["trades"][-1]["qty"] == pytest.approx(sol) and a["withdrawals"] == pytest.approx(crypto.SOL_WITHDRAWAL * 1_000)
    assert a["cash"] == pytest.approx(0, abs=1e-6)
    # The pump.fun part is the SOL that reached the wallet, and has risen 20 % with the pump.fun account since.
    assert a["pumpfun"]["sol"] == pytest.approx((sol - crypto.SOL_WITHDRAWAL) * 1.2)
    coins = {c["symbol"]: c for c in a["coins"]}
    assert coins["BTC"]["value"] == pytest.approx(25_000 * KEPT) and coins["XRP"]["value"] == pytest.approx(10_000 * KEPT)
    assert coins["BTC"]["result"] == pytest.approx(25_000 * KEPT - 25_000) and coins["BTC"]["wanted"] is True
    assert [p["key"] for p in a["parts"]] == ["big", "small", "pumpfun"]
    assert a["parts"][0]["value"] == pytest.approx(50_000 * KEPT)
    assert [at for at, _ in a["history"]] == [T0 + timedelta(minutes=5), T0 + timedelta(hours=1)]
    assert a["costs"] == pytest.approx(a["fees"] + a["spread"] + a["withdrawals"])


def test_without_prices_after_a_decision_it_waits(store):
    rising(store, date(2026, 10, 5))
    quotes(store, T0 - timedelta(minutes=10), mids())  # before the start: shown, but not traded at
    a = crypto.account(store, T0 + timedelta(hours=1))
    assert a["pending"] == [(T0, "start")] and a["trades"] == [] and a["started_at"] is None
    assert a["equity"] == crypto.START and a["valued_at"] == T0 - timedelta(minutes=10)
    assert a["coins"][0]["price"] == 800_000 and a["history"] == []


def test_the_trend_rule_sells_below_the_average_and_buys_back(store):
    last = date(2026, 10, 18)
    btc = [100.0 + i for i in range(240)]
    btc[-8:-1] = [50.0] * 7  # 11 to 17 October: under its average
    btc[-1] = 1_000.0  # Sunday 18 October: above again
    closes(store, "BTC-USD", last, btc)
    rising(store, last, coins=crypto.COINS[1:])
    for at, prices in ((T0 + timedelta(minutes=5), mids()),
                       (datetime(2026, 10, 12, 0, 5, tzinfo=timezone.utc), mids(BTC=700_000.0)),
                       (datetime(2026, 10, 19, 0, 5, tzinfo=timezone.utc), mids(BTC=900_000.0))):
        quotes(store, at, prices)

    books = crypto.accounts(store, datetime(2026, 10, 20, tzinfo=timezone.utc))

    main, hold = books["trend"], books["hold"]
    sold, bought = main["trades"][6:]
    assert (sold["side"], sold["asset"], sold["kind"]) == ("sell", "BTC", "week")
    assert sold["at"] == datetime(2026, 10, 12, 0, 5, tzinfo=timezone.utc) and sold["price"] == 700_000 * (1 - SPREAD / 2)
    assert sold["reason"].startswith("Under snittet for 200 dager (-")
    assert sold["result"] == pytest.approx(sold["cash"] - 25_000)
    assert (bought["side"], bought["asset"]) == ("buy", "BTC") and bought["reason"].startswith("Over snittet for 200 dager igjen (+")
    assert bought["cash"] == pytest.approx(-sold["cash"])  # all the money waiting for it: less than its 25 % now
    assert [c["kind"] for c in main["checks"]] == ["start", "week", "week"]
    assert main["checks"][1]["wanted"]["BTC"] is False and main["checks"][1]["trades"] == 1
    assert {c["symbol"]: c["wanted"] for c in main["coins"]}["BTC"] is True
    assert trades(hold) == trades(main)[:6] and [c["kind"] for c in hold["checks"]] == ["start"]  # the yardstick holds on


def test_the_month_rebalances_what_is_more_than_a_fifth_off(store):
    rising(store, date(2026, 10, 31))
    pump(store, (T0 - timedelta(hours=1), 10.0), (datetime(2026, 10, 31, tzinfo=timezone.utc), 5.0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    month = datetime(2026, 11, 1, 0, 5, tzinfo=timezone.utc)
    quotes(store, month, mids(BTC=1_600_000.0))  # Bitcoin has doubled, the pump.fun part halved

    a = crypto.account(store, month + timedelta(hours=1))

    # The weekly checks found nothing to do and waited for prices with the month's. Bitcoin and the pump.fun part
    # are more than a fifth off: Bitcoin's sale pays for the pump.fun part, and what is left over goes to the coins
    # below their share, so no money is left idle.
    assert [c["kind"] for c in a["checks"]] == ["start", "week", "week", "week", "month"]
    assert trades(a, since=month) == [("sell", "BTC"), ("buy", "pump.fun"), ("buy", "ETH"), ("buy", "XRP"),
                                      ("buy", "ADA"), ("buy", "SOL")]
    trim, top_up, eth = a["trades"][-6:-3]
    assert trim["reason"].startswith("Månedlig rebalansering fra 4") and top_up["withdrawal"] == pytest.approx(50.0)
    assert eth["reason"].endswith("med pengene som ble til overs")
    shares = {c["symbol"]: c["share"] for c in a["coins"]}
    assert shares["BTC"] == pytest.approx(0.25, abs=0.003) and shares["ETH"] == pytest.approx(0.25, abs=0.003)
    assert shares["XRP"] == pytest.approx(0.10, abs=0.002) and a["pumpfun"]["share"] == pytest.approx(0.2, abs=0.003)
    assert 0 <= a["cash"] < crypto.MIN_TRADE


def test_the_parts_above_their_share_pay_for_the_one_below(store):
    rising(store, date(2026, 10, 31))
    pump(store, (T0 - timedelta(hours=1), 10.0), (datetime(2026, 10, 31, tzinfo=timezone.utc), 5.0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    month = datetime(2026, 11, 1, 0, 5, tzinfo=timezone.utc)
    quotes(store, month, mids())  # only the pump.fun part has moved: halved, with no cash to top it up

    a = crypto.account(store, month + timedelta(hours=1))

    assert trades(a, since=month) == [("sell", "BTC"), ("sell", "ETH"), ("sell", "XRP"), ("sell", "ADA"),
                                      ("sell", "SOL"), ("buy", "pump.fun")]
    assert a["trades"][-2]["reason"].endswith("for å betale for de andre delene")
    assert a["pumpfun"]["share"] == pytest.approx(0.2, abs=0.003) and a["cash"] < crypto.MIN_TRADE
    shares = {c["symbol"]: c["share"] for c in a["coins"]}
    assert shares["BTC"] == pytest.approx(0.25, abs=0.003) and shares["ADA"] == pytest.approx(0.10, abs=0.002)


def test_the_trend_rules_cash_waits_for_its_coin_at_the_month(store):
    last = date(2026, 10, 31)
    btc = [100.0 + i for i in range(240)]
    btc[-21:] = [50.0] * 21  # under its average since 11 October
    closes(store, "BTC-USD", last, btc)
    rising(store, last, coins=crypto.COINS[1:])
    pump(store, (T0 - timedelta(hours=1), 10.0), (datetime(2026, 10, 31, tzinfo=timezone.utc), 5.0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    quotes(store, datetime(2026, 10, 12, 0, 5, tzinfo=timezone.utc), mids())
    month = datetime(2026, 11, 1, 0, 5, tzinfo=timezone.utc)
    quotes(store, month, mids())

    a = crypto.account(store, month + timedelta(hours=1))

    # Bitcoin was sold on 12 October and its kroner wait for it: 28 % of the account now that the pump.fun part has
    # halved, within a fifth of its quarter. They pay for the pump.fun part with the coins above their share, down
    # to their quarter exactly; the sales' costs come out of the purchase, not out of Bitcoin's kroner.
    assert ("sell", "BTC") in trades(a, since=datetime(2026, 10, 12, tzinfo=timezone.utc))
    assert trades(a, since=month) == [("sell", "ETH"), ("sell", "XRP"), ("sell", "ADA"), ("sell", "SOL"),
                                      ("buy", "pump.fun")]
    assert a["cash"] == pytest.approx(0.25 * a["checks"][-1]["value"], abs=0.01)
    assert a["pumpfun"]["share"] == pytest.approx(0.2, abs=0.004)


def btc_out_since_october_12(store):
    """Bitcoin under its average from 11 October, and sold on the 12th; the pump.fun account flat."""
    btc = [100.0 + i for i in range(240)]
    btc[-21:] = [50.0] * 21
    closes(store, "BTC-USD", date(2026, 10, 31), btc)
    rising(store, date(2026, 10, 31), coins=crypto.COINS[1:])
    pump(store, (T0 - timedelta(hours=1), 10.0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    quotes(store, datetime(2026, 10, 12, 0, 5, tzinfo=timezone.utc), mids())


@pytest.mark.parametrize("change", [1.0, 0.95])
def test_the_month_leaves_parts_and_cash_within_their_band_alone(store, change):
    btc_out_since_october_12(store)
    month = datetime(2026, 11, 1, 0, 5, tzinfo=timezone.utc)
    quotes(store, month, {m: p * change for m, p in mids().items()})

    a = crypto.account(store, month + timedelta(hours=1))

    # Bitcoin's sale cost its spread and fee, and the coins may have drifted, so its kroner are not exactly a
    # quarter of the account: but within a fifth of it, so nothing is traded.
    assert a["checks"][-1]["kind"] == "month" and a["checks"][-1]["trades"] == 0


def test_money_left_over_goes_to_the_coins_then_the_pump_fun_part(store):
    btc_out_since_october_12(store)
    month = datetime(2026, 11, 1, 0, 5, tzinfo=timezone.utc)
    quotes(store, month, mids(ETH=15_000.0, XRP=8.4, ADA=1.5, SOL=600.0))  # all but Bitcoin down 40 %

    a = crypto.account(store, month + timedelta(hours=1))

    # Bitcoin's kroner are now 35 % of the account, more than a fifth over its quarter: what is over goes to the
    # coins below their share, all within their band, and what they could not take to the pump.fun part.
    assert trades(a, since=month) == [("buy", "ETH"), ("buy", "XRP"), ("buy", "ADA"), ("buy", "SOL"),
                                      ("buy", "pump.fun")]
    assert all("med pengene som ble til overs" in t["reason"] for t in a["trades"][-5:])
    shares = {c["symbol"]: c["share"] for c in a["coins"]}
    assert shares["ETH"] == pytest.approx(0.25, abs=0.003) and shares["SOL"] == pytest.approx(0.10, abs=0.002)
    assert a["pumpfun"]["share"] == pytest.approx(0.2, abs=0.002)
    assert a["cash"] / a["equity"] == pytest.approx(0.25, abs=0.002)


@pytest.mark.parametrize("nok", [500.0, 2_000.0])
def test_sol_is_sent_to_the_wallet_only_if_sending_it_is_a_small_share(nok):
    book = crypto._Book(trend=False)
    books = {m: (p * (1 - SPREAD / 2), p * (1 + SPREAD / 2)) for m, p in mids().items()}

    book._buy_part(None, nok, books, 1.0, T0, T0, "month", "Påfyll")

    # 0.05 SOL at 1 000 NOK is 50 NOK: a tenth of 500 NOK, too much, but a 25th of 2 000 NOK.
    assert len(book.trades) == (nok > 1_000)


def test_the_pump_fun_index_carries_on_across_versions(store):
    pump(store, (T0, 10.0), (T0 + timedelta(hours=1), 12.0),
         (T0 + timedelta(hours=2), 10.0, "pf4"), (T0 + timedelta(hours=3), 5.0, "pf4"))
    times, index, _ = crypto._pump_index(store, T0 - timedelta(days=1))
    assert index == pytest.approx([1.0, 1.2, 1.2, 0.6]) and times[-1] == T0 + timedelta(hours=3)


def test_a_new_name_carries_on_from_the_old_names_usual_level_not_a_flipped_last_reading(store):
    """The old replay could flip between states (Nov 2026): a last reading far from the last hour's median."""
    start = T0 + timedelta(days=1)
    pump(store, *[(start + timedelta(minutes=5 * i), 1.0) for i in range(11)], (start + timedelta(minutes=55), 0.2),
         account="take_profit_100")
    pump(store, *[(start + timedelta(hours=1, minutes=5 * i), e) for i, e in enumerate((3.0, 3.3))])
    _, index, _ = crypto._pump_index(store, start)
    assert index[11] == pytest.approx(0.2) and index[12:] == pytest.approx([1.0, 1.1])


def test_a_later_change_carries_the_last_level_and_a_replaced_name_never_counts_again(store):
    """A real move just before a change is kept; old-name rows after a deploy (an overlap, a rollback) are not."""
    start = T0 + timedelta(days=1)
    pump(store, (start, 1.0), (start + timedelta(minutes=5), 1.4), account="take_profit_100_b")  # one 5x position
    pump(store, (start + timedelta(minutes=10), 2.0), (start + timedelta(minutes=20), 2.2))
    pump(store, (start + timedelta(minutes=15), 0.3), account="take_profit_100_b")  # the old code still running
    _, index, _ = crypto._pump_index(store, start)
    assert index == pytest.approx([1.0, 1.4, 1.4, 1.54])


# A pump.fun part whose account cannot trade

PAID_BY_THE_COINS = [("sell", "BTC"), ("sell", "ETH"), ("sell", "XRP"), ("sell", "ADA"), ("sell", "SOL"),
                     ("buy", "pump.fun")]


def test_a_top_up_decided_before_2027_is_bought_even_if_the_account_cannot_trade(store):
    """Months before the pause replay as they were, even for an account that cannot buy at the decision, as on
    1 November 2026 under the old replay (on 1 December the account still had one near-worthless position open at
    the decision, and froze at 07:11 that day)."""
    rising(store, date(2026, 10, 5))
    followed(store, (T0 - timedelta(hours=1), 10.0, 10.0, 0),
             (datetime(2026, 11, 30, 12, tzinfo=timezone.utc), 5.0, 0.05, 0))  # halved, and below one stake for good
    for at in (T0 + timedelta(minutes=5), first_of(2026, 11), first_of(2026, 12)):
        quotes(store, at, mids())

    a = crypto.account(store, first_of(2026, 12) + timedelta(hours=1), trend=False)

    assert crypto.PUMP_PAUSE_FROM == datetime(2027, 1, 1, tzinfo=timezone.utc)
    assert trades(a, since=first_of(2026, 12)) == PAID_BY_THE_COINS
    assert "note" not in a["checks"][-1] and a["pumpfun"]["share"] == pytest.approx(0.2, abs=0.003)
    assert a["trades"][-1]["pumpfun_stale"] is True and a["pumpfun"]["stale"] is True


def test_from_2027_the_month_skips_the_top_up_while_the_account_cannot_trade_and_tops_up_once_it_can(store):
    rising(store, date(2026, 10, 5))
    followed(store, (T0 - timedelta(hours=1), 10.0, 10.0, 0),
             (datetime(2026, 12, 31, 12, tzinfo=timezone.utc), 5.0, 0.05, 0))
    jan, feb = first_of(2027, 1), first_of(2027, 2)
    for at in (T0 + timedelta(minutes=5), first_of(2026, 11), first_of(2026, 12), jan):
        quotes(store, at, mids())

    a = crypto.account(store, jan + timedelta(hours=1), trend=False)

    # The pump.fun part has halved to about 11 %, more than a fifth under its 20 %: the coins above their share would
    # have paid for its top-up. Nothing is bought for it and no coin is sold, so the coins keep the money.
    check = a["checks"][-1]
    assert check["kind"] == "month" and check["trades"] == 0 and trades(a, since=jan) == []
    assert a["pumpfun"]["share"] < 0.16 and a["cash"] == pytest.approx(0, abs=1e-6)
    assert check["pumpfun_held_back"] == pytest.approx(0.2 * check["value"] - a["pumpfun"]["value"], rel=1e-9)
    assert check["note"].startswith("pump.fun-delen fikk ikke påfyll på ") and "hadde 0,050 SOL" in check["note"]
    assert check["note"].endswith("Pengene ble der de var.")

    followed(store, (datetime(2027, 1, 20, tzinfo=timezone.utc), 5.0, 0.05, 1))  # it bought again: one position open
    quotes(store, feb, mids())
    a = crypto.account(store, feb + timedelta(hours=1), trend=False)

    assert trades(a, since=feb) == PAID_BY_THE_COINS and "note" not in a["checks"][-1]
    assert a["pumpfun"]["share"] == pytest.approx(0.2, abs=0.003)
    assert [c["decided_at"].month for c in a["checks"] if c.get("note")] == [1]  # January's skip stays in the log


def test_while_the_top_up_is_skipped_the_trend_rules_spare_money_stays_in_kroner(store):
    btc = [100.0 + i for i in range(240)]
    btc[-21:] = [50.0] * 21  # under its average from 11 October: sold on the 12th, and still out in January
    closes(store, "BTC-USD", date(2026, 10, 31), btc)
    rising(store, date(2026, 10, 31), coins=crypto.COINS[1:])
    followed(store, (T0 - timedelta(hours=1), 0.05, 0.05, 0))  # never able to buy, so the index stays at 1
    jan = first_of(2027, 1)
    for at in (T0 + timedelta(minutes=5), datetime(2026, 10, 12, 0, 5, tzinfo=timezone.utc), first_of(2026, 11),
               first_of(2026, 12)):
        quotes(store, at, mids())
    quotes(store, jan, mids(ETH=15_000.0, XRP=8.4, ADA=1.5, SOL=600.0))  # all but Bitcoin down 40 %

    a = crypto.account(store, jan + timedelta(hours=1))

    # Bitcoin's kroner are more than a fifth over their quarter: what is over goes to the coins below their share,
    # as before (test_money_left_over_goes_to_the_coins_then_the_pump_fun_part), but what was left for the pump.fun
    # part, within its band and below its share, stays in kroner.
    assert trades(a, since=jan) == [("buy", "ETH"), ("buy", "XRP"), ("buy", "ADA"), ("buy", "SOL")]
    check = a["checks"][-1]
    assert check["pumpfun_held_back"] > crypto.MIN_TRADE and check["note"].endswith("Pengene ble der de var.")
    assert a["cash"] == pytest.approx(0.25 * check["value"] + check["pumpfun_held_back"], rel=0.01)


@pytest.mark.parametrize("xrp, pump_nok, noted", [(12_500, 19_300, False), (14_000, 17_800, True)])
def test_a_skipped_top_up_is_noted_only_if_the_month_would_have_bought_it(xrp, pump_nok, noted):
    """SOL is sent to the wallet only for at least 1 SOL (``WITHDRAWAL_SHARE``), about 1 015 NOK here: a smaller
    top-up is not bought even while the account can trade, so skipping it holds nothing back."""
    jan = datetime(2027, 1, 1, tzinfo=timezone.utc)
    prices, books = mids(), {m: (p * (1 - SPREAD / 2), p * (1 + SPREAD / 2)) for m, p in mids().items()}
    # XRP is more than a fifth over its 10 000 NOK and pays for the coins below their share, all within their band;
    # what is left, 700 or 2 200 NOK, would top up the pump.fun part, within its band below 20 000.
    held = {"BTC": 24_200, "ETH": 25_000, "XRP": xrp, "ADA": 9_500, "SOL": 9_500}  # NOK, the account 100 000
    books_after = {}
    for state in ((1.0, 1), (0.05, 0)):  # the followed account can trade; it cannot
        book = crypto._Book(trend=False)
        book.cash = 0.0
        for c in crypto.COINS:
            book.coins[c.symbol] = crypto.Holding(held[c.symbol] / prices[c.market], held[c.symbol])
        book.pump = crypto.Holding(pump_nok / prices["SOLNOK"], pump_nok)  # SOL at an index of 1
        book.wanted = dict.fromkeys(crypto.COIN, True)
        book.decide(jan, "month", jan + timedelta(minutes=5), books,
                    crypto.Prices([], {}, [jan - timedelta(hours=1)], [1.0], [state]))
        books_after[state] = book
    trading, paused = books_after[(1.0, 1)], books_after[(0.05, 0)]

    coins = [(t["side"], t["asset"]) for t in trading.trades if t["part"] != "pumpfun"]
    assert coins == [("sell", "XRP"), ("buy", "BTC"), ("buy", "ADA"), ("buy", "SOL")]
    assert [(t["side"], t["asset"]) for t in paused.trades] == coins
    assert (("buy", "pump.fun") in [(t["side"], t["asset"]) for t in trading.trades]) is noted
    check = paused.checks[-1]
    assert ("note" in check) is noted and ("pumpfun_held_back" in check) is noted
    if noted:  # what the account that can trade spent on pump.fun stays in cash
        (bought,) = [t for t in trading.trades if t["part"] == "pumpfun"]
        assert check["pumpfun_held_back"] == pytest.approx(2_200)
        assert paused.cash == pytest.approx(trading.cash - bought["cash"])


def test_without_a_store_the_replay_runs_on_the_prices_given(store):
    """``research/b3_crypto/crosscheck.py`` replays the account on its own closes, with no store: only the display's
    discovery lookups read one, and the money comes out the same."""
    days = [date(2026, 10, 5) - timedelta(days=i) for i in range(240)][::-1]
    history = {c.symbol: (days, [100.0 + i for i in range(240)]) for c in crypto.COINS}
    books = {m: (p * (1 - SPREAD / 2), p * (1 + SPREAD / 2)) for m, p in mids().items()}
    runs = [(T0 + timedelta(minutes=5), books), (first_of(2026, 11), books)]
    now = first_of(2026, 11) + timedelta(hours=1)

    a = crypto.account(None, now, trend=False, prices=crypto.Prices(runs, history))

    assert ("buy", "pump.fun") in trades(a) and a["trades"][-1]["pumpfun_stale"] is None
    assert a["equity"] == pytest.approx(
        crypto.account(store, now, trend=False, prices=crypto.Prices(runs, history))["equity"], rel=1e-12)
    assert a["equity"] == pytest.approx(crypto.START * 0.99, rel=0.01)


def test_why_the_pump_fun_part_stands_still():
    prices = crypto.Prices([], {}, [T0, T0 + timedelta(hours=1)], [1.0, 0.5], [(10.0, 0), (0.05, 0)])
    assert prices.pump_trading(T0 - timedelta(minutes=1)) is None and prices.pump_trading(T0) is True
    assert crypto.pump_stale(prices, T0, T0 + timedelta(minutes=30)) == []  # it can trade; a launch 30 minutes ago

    (stuck,) = crypto.pump_stale(prices, T0 + timedelta(hours=1), T0 + timedelta(hours=2))
    assert stuck == ("Kontoen den følger på pump.fun-siden har 0,050 SOL, mindre enn innsatsen på 0,1 SOL, og ingen "
                     "åpne posisjoner, så den kan ikke kjøpe flere tokens. Delen er bare SOL nå.")
    _, quiet = crypto.pump_stale(prices, T0, T0 + pumpfun.STALE_AFTER + timedelta(minutes=1))
    assert quiet == ("pump.fun-siden har ikke funnet nye lanseringer siden 6. okt. 2026, 02:00, så hovedkontoen der "
                     "får ingen nye tokens å kjøpe.")
    assert crypto.pump_stale(prices, None, T0) == ["pump.fun-siden har ikke funnet noen lanseringer ennå, så "
                                                   "hovedkontoen der får ingen nye tokens å kjøpe."]


def test_a_dead_pump_fun_account_is_neither_bought_nor_sold_and_breaks_nothing(store):
    """An account worth nothing makes the index 0 for good, and the purchase and the sale divide by it."""
    rising(store, date(2026, 10, 6))
    followed(store, (T0 - timedelta(hours=2), 10.0, 10.0, 0), (T0 - timedelta(hours=1), 0.0, 0.0, 0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    quotes(store, T0 + timedelta(hours=25), mids())

    ctx = crypto_page.context(store, "alt", T0 + timedelta(hours=25, minutes=5))

    assert ("buy", "pump.fun") not in trades(ctx["a"]) and ctx["a"]["cash"] == pytest.approx(20_000)
    card = next(c for c in ctx["cards"] if c["symbol"] == "pump.fun")
    assert card["day"] is None and card["since_start"] is None and ctx["a"]["pumpfun"]["stale"] is True
    book = crypto._Book(trend=False)
    book.pump.units = 10.0
    books = {m: (p * (1 - SPREAD / 2), p * (1 + SPREAD / 2)) for m, p in mids().items()}
    assert book._sell_part(None, 5_000.0, False, books, 0.0, T0, T0, "month", "Salg") == 0.0 and book.trades == []


# Collecting the prices

def depth(bid, ask):
    """A Firi order book, best prices not first."""
    return {"bids": [[f"{bid * 0.99:.2f}", "2.0"], [f"{bid:.2f}", "1.0"]],
            "asks": [[f"{ask * 1.01:.2f}", "2.0"], [f"{ask:.2f}", "1.0"]]}


class Sources:
    """Firi's order books and Yahoo's daily bars, as of ``now``."""

    def __init__(self, server, now):
        self.now, self.empty, self.ranges = now, set(), []
        server.add_prefix("GET", DEPTH, self.depth)
        server.add_prefix("GET", CHART, self.chart)

    def depth(self, request):
        market = request.url.path.split("/")[-2]
        if market in self.empty:
            return httpx.Response(200, json={"bids": [["1.0", "1.0"]], "asks": []})
        price = mids()[market]
        return httpx.Response(200, json=depth(price * 0.995, price * 1.005))

    def chart(self, request):
        symbol, days = request.url.path.rsplit("/", 1)[-1], {"5d": 5, "1y": 365}[request.url.params["range"]]
        self.ranges.append((symbol, request.url.params["range"]))
        today = datetime.combine(self.now.date(), time(0), timezone.utc)  # its bar is not over yet
        stamps = [int((today - timedelta(days=i)).timestamp()) for i in range(days)][::-1]
        prices = [100.0 + i for i in range(days)]
        return httpx.Response(200, json={"chart": {"error": None, "result": [{
            "meta": {"symbol": symbol, "currency": "USD", "dataGranularity": "1d"}, "timestamp": stamps,
            "indicators": {"quote": [{"open": prices, "high": prices, "low": prices, "close": prices,
                                      "volume": [0] * days}]}}]}})


def collect(server, store, now):
    with server.client() as client:
        return CryptoCollector(client, store).run(now=now)


def bar_count(store, symbol):
    bars = store.table("price_bars")
    return store.scalar(select(func.count()).select_from(bars).where(bars.c.symbol == symbol))


def test_the_collector_stores_firis_best_prices_and_finished_days(server, store):
    now = T0 + timedelta(minutes=5)
    sources = Sources(server, now)
    sources.empty = {"ADANOK"}

    summary = collect(server, store, now)

    q = store.table("crypto_quotes")
    rows = {r["market"]: r for r in store.query(select(q))}
    assert sorted(rows) == ["BTCNOK", "ETHNOK", "SOLNOK", "XRPNOK"] and summary.warnings == ["ADANOK: ingen kurs fra Firi"]
    assert (rows["BTCNOK"]["bid"], rows["BTCNOK"]["ask"]) == (796_000.0, 804_000.0)
    assert sources.ranges == [(c.yahoo, "1y") for c in crypto.COINS]  # no history yet: a year
    assert bar_count(store, "BTC-USD") == 364  # today's bar is not over, so it is not kept

    sources.ranges.clear()
    collect(server, store, now + timedelta(minutes=15))
    assert sources.ranges == []  # yesterday's close is in
    sources.now = now + timedelta(days=1)
    collect(server, store, sources.now)
    assert sources.ranges == [(c.yahoo, "5d") for c in crypto.COINS] and bar_count(store, "BTC-USD") == 365


def test_old_snapshots_keep_the_first_complete_run_of_each_hour(server, store):
    now = datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc)
    hour = now - timedelta(days=8)
    every = mids()
    some = {m: p for m, p in every.items() if m != "ADANOK"}
    for minutes, prices in ((0, some), (15, every), (30, every), (60, every), (75, some)):
        quotes(store, hour + timedelta(minutes=minutes), prices)
    quotes(store, now - timedelta(days=1), every)
    quotes(store, now - timedelta(days=1) + timedelta(minutes=15), every)  # recent: all kept

    with server.client() as client:
        CryptoCollector(client, store)._thin(now)

    q = store.table("crypto_quotes")
    left = sorted({crypto._aware(r["at"]) for r in store.query(select(q.c.at))})
    assert left == [hour + timedelta(minutes=15), hour + timedelta(minutes=60),
                    now - timedelta(days=1), now - timedelta(days=1) + timedelta(minutes=15)]


# The page

def page_client(db_url, monkeypatch, now):
    from fastapi.testclient import TestClient

    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_ID", raising=False)
    monkeypatch.setenv("SCHEDULER", "off")
    monkeypatch.setattr(crypto_page, "utcnow", lambda: now)
    return TestClient(web.create_app(db_url))


def test_the_page_marks_a_coin_the_trend_rule_has_sold(store, db_url, monkeypatch):
    btc_out_since_october_12(store)
    with page_client(db_url, monkeypatch, datetime(2026, 10, 12, 0, 15, tzinfo=timezone.utc)) as client:
        page = client.get("/krypto").text

    # The main account holds Bitcoin all along; the trend rule beside it sold it on the 12th.
    assert page.count('">solgt</span>') == 1 and "<strong>i kroner</strong>" in page
    assert "eier 4 av 5 mynter nå" in page


def test_the_page_before_the_start(store, db_url, monkeypatch):
    with page_client(db_url, monkeypatch, T0 - timedelta(hours=1)) as client:
        page = client.get("/krypto").text
        version = client.get("/krypto/version").json()
    assert "Kontoen starter" in page and "ikke kjøpt ennå" in page and 'href="/krypto" class="active"' in page
    assert 'id="pf-tape" class="tape" data-live aria-hidden="true" hidden' in page  # no prices yet
    assert version == {"v": "0.0", "updated": None}


def test_the_page_and_its_log(store, db_url, monkeypatch):
    rising(store, date(2026, 10, 5))
    pump(store, (T0 - timedelta(minutes=10), 10.0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    quotes(store, T0 + timedelta(hours=1), mids(BTC=820_000.0))
    with page_client(db_url, monkeypatch, T0 + timedelta(minutes=70)) as client:  # the last prices are 10 minutes old
        page = client.get("/krypto").text
        spreadsheet = client.get("/krypto/export.csv")
        everything = client.get("/krypto/export.json")

    assert '<body class="degen">' in page and 'data-version-url="/krypto/version"' in page
    assert '<span class="state">Live</span>' in page and 'id="pf-tape" class="tape" data-live aria-hidden="true">' in page
    assert "📈 Trendregelen" in page and "💎 Kjøp og hold" in page and "🎰 pump.fun-delen" in page
    assert "Mot trendregelen" in page and "Hvorfor kjøp og hold?" in page
    assert page.count('<article class="pos ') == 6 and "$BTC · Store mynter" in page and "SOL i lommebok" in page
    assert '">solgt</span>' not in page and "Start: 25 % av kontoen" in page  # every coin above its average
    assert 'class="chart' in page and "Ukesjekk" in page and "/krypto/export.json" in page
    assert 'data-periode="alt" class="on"' in page and 'href="/pumpfun" class=' not in page  # no pump.fun tab
    assert re.fullmatch(r'attachment; filename="krypto-\d{4}-\d\d-\d\d-\d{4}\.csv"',
                        spreadsheet.headers["content-disposition"])
    header, *rows = csv.reader(io.StringIO(spreadsheet.text.lstrip("﻿")), delimiter=";")
    assert header[:3] == ["Konto", "Tidspunkt (norsk tid)", "Bestemt (norsk tid)"] and len(rows) == 12
    first = dict(zip(header, rows[0], strict=True))
    assert first["Konto"] == "Kjøp og hold" and first["Mynt"] == "BTC" and first["Tidspunkt (norsk tid)"] == "2026-10-06 02:05:00"
    assert first["Beløp på kontoen (NOK)"] == "-25000,00"
    data = everything.json()
    assert list(data) == ["meta", "hold", "trend"] and list(data["trend"]) == ["summary", "trades", "checks", "equity"]
    assert data["meta"]["rules"]["main_account"].startswith("hold")
    assert len(data["trend"]["trades"]) == 6 and len(data["trend"]["equity"]) == 2
    assert data["meta"]["fees"]["trade"] == crypto.FEE and data["trend"]["checks"][0]["views"]["BTC"]["above"] is True


def test_the_page_and_its_log_mark_a_pump_fun_part_that_stands_still(store, db_url, monkeypatch):
    rising(store, date(2026, 10, 5))
    launch(store, T0 - timedelta(minutes=20))
    followed(store, (T0 - timedelta(hours=1), 10.0, 10.0, 0), (T0 + timedelta(minutes=30), 0.05, 0.05, 0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    quotes(store, T0 + timedelta(hours=1), mids())
    with page_client(db_url, monkeypatch, T0 + timedelta(minutes=70)) as client:
        page = client.get("/krypto").text
        spreadsheet = client.get("/krypto/export.csv")
        everything = client.get("/krypto/export.json").json()

    assert 'id="pump-stale"' in page and "<strong>pump.fun-delen står stille.</strong>" in page
    assert page.count(">står stille</span>") == 1 and "<strong>står stille</strong> ·" in page
    assert "har 0,050 SOL, mindre enn innsatsen på 0,1 SOL" in page and "har ikke funnet" not in page
    assert "samme andel i\n    begge og verdsettes med samme indeks" in page and "samme pump.fun-del" not in page
    assert "Fra 1. jan. 2027 får pump.fun-delen ikke påfyll" in page
    pump = everything["hold"]["summary"]["pumpfun"]
    assert pump["stale"] is True and pump["can_trade"] is False and len(pump["stale_reasons"]) == 1
    assert pump["newest_launch"] == (T0 - timedelta(minutes=20)).isoformat()
    assert everything["trend"]["summary"]["pumpfun"]["stale"] is True
    assert everything["meta"]["rules"]["pump_pause_from"] == "2027-01-01T00:00:00+00:00"
    assert everything["meta"]["pumpfun"]["stale_after_hours"] == 6
    header, *rows = csv.reader(io.StringIO(spreadsheet.text.lstrip("\ufeff")), delimiter=";")
    stood = {(r[0], r[5]): r[header.index("pump.fun-delen sto stille")] for r in rows}
    # When the start bought it, the account could trade and a launch was 20 minutes old.
    assert stood[("Kjøp og hold", "pump.fun")] == "nei" and stood[("Kjøp og hold", "BTC")] == ""


@pytest.mark.parametrize("now, warned", [(datetime(2026, 11, 30, 10, tzinfo=timezone.utc), False),
                                         (datetime(2026, 12, 30, 10, tzinfo=timezone.utc), True)])
def test_the_page_says_a_part_that_cannot_trade_gets_no_top_up_from_2027(store, db_url, monkeypatch, now, warned):
    """While the account cannot trade, the page warns of the next month's skipped top-up only once that month is
    under the pause (1 January 2027): not before 1 December, but before 1 January."""
    rising(store, date(2026, 10, 5))
    followed(store, (T0 - timedelta(hours=1), 10.0, 10.0, 0),
             (datetime(2026, 11, 20, 12, tzinfo=timezone.utc), 5.0, 0.057, 0))
    for at in (T0 + timedelta(minutes=5), first_of(2026, 11), first_of(2026, 12), now - timedelta(hours=1)):
        quotes(store, at, mids())
    with page_client(db_url, monkeypatch, now) as client:
        page = client.get("/krypto").text

    assert "<strong>pump.fun-delen står stille.</strong>" in page and "har 0,057 SOL" in page
    assert ("Så lenge kontoen ikke kan handle, får delen ikke påfyll ved månedsskiftet." in page) is warned


def test_the_page_and_its_log_show_a_skipped_top_up(store, db_url, monkeypatch):
    rising(store, date(2026, 10, 5))
    followed(store, (T0 - timedelta(hours=1), 10.0, 10.0, 0),
             (datetime(2026, 12, 31, 12, tzinfo=timezone.utc), 5.0, 0.05, 0))
    jan = first_of(2027, 1)
    for at in (T0 + timedelta(minutes=5), first_of(2026, 11), first_of(2026, 12), jan):
        quotes(store, at, mids())
    with page_client(db_url, monkeypatch, jan + timedelta(hours=1)) as client:
        page = client.get("/krypto").text
        everything = client.get("/krypto/export.json").json()

    # Under Sjekkene, each account's latest skip with its note; in the trend rule's table, the check marked.
    for label in ("Kjøp og hold", "Trendregelen"):
        assert f"{label}, månedsskifte 1. jan. 2027, 01:05:</strong> pump.fun-delen fikk ikke påfyll på " in page
    assert page.count("pump.fun-delen fikk ikke påfyll</div>") == 1
    for name in ("hold", "trend"):
        check = everything[name]["checks"][-1]
        assert check["note"].startswith("pump.fun-delen fikk ikke påfyll på ") and check["pumpfun_held_back"] > 0


def test_the_version_changes_with_new_prices(store):
    assert crypto.freshness(store) == ("0.0", None)
    quotes(store, T0, mids())
    first, updated = crypto.freshness(store)
    pump(store, (T0 + timedelta(minutes=5), 10.0))
    second, later = crypto.freshness(store)
    assert first != second and updated == T0 and later == T0 + timedelta(minutes=5)


def test_the_cards_show_each_coin_over_the_last_day(store):
    rising(store, date(2026, 10, 6))
    pump(store, (T0 - timedelta(minutes=10), 10.0), (T0 + timedelta(hours=20), 15.0))
    quotes(store, T0 + timedelta(minutes=5), mids())
    quotes(store, T0 + timedelta(hours=25), mids(BTC=880_000.0, SOL=900.0))

    ctx = crypto_page.context(store, "alt", T0 + timedelta(hours=25, minutes=5))

    cards = {c["symbol"]: c for c in ctx["cards"]}
    assert list(cards) == ["BTC", "ETH", "XRP", "ADA", "SOL", "pump.fun"]
    assert cards["BTC"]["day"] == pytest.approx(0.10) and cards["ETH"]["day"] == pytest.approx(0)
    assert cards["pump.fun"]["day"] == pytest.approx(1.5 * 0.9 - 1)  # the pump.fun account and SOL's price
    assert cards["BTC"]["since_start"] == pytest.approx(0.10) and 'class="chart spark spark-card"' in cards["BTC"]["chart"]
    assert [t["symbol"] for t in ctx["tape"][:6]] == list(cards) and ctx["held"] == 5
    assert crypto_page.context(store, "24t", T0 + timedelta(hours=25, minutes=5))["history"] == [
        (T0 + timedelta(hours=25), ctx["a"]["equity"])]  # one point in the last 24 hours: no chart
