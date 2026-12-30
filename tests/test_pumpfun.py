"""The pump.fun measurement: discovery, scoring, following the price, labels and results."""

import csv
import html
import io
import json
import random
import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from conftest import FakeServer
from sqlalchemy import func, select

from nordic_signals import cli, jobs, pumpfun
from nordic_signals.collectors import pumpfun as collector_module
from nordic_signals.collectors.pumpfun import PumpFunCollector
from nordic_signals.http import PoliteClient
from nordic_signals.web import app as web
from nordic_signals.web import pumpfun_page

NEW_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/new_pools"
NEW_POOLS_WITH_KEY = "https://api.coingecko.com/api/v3/onchain/networks/solana/new_pools"
COIN = "https://frontend-api-v3.pump.fun/coins-v3/"
WSOL = "solana_So11111111111111111111111111111111111111112"
USDC = "solana_EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
DEX = "https://api.dexscreener.com/tokens/v1/solana/"
RPC = "https://api.mainnet-beta.solana.com/"
T0 = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc)
OLD_WALLET = [int((T0 - timedelta(days=30)).timestamp()), int((T0 - timedelta(days=29)).timestamp())]
P = 5e-8  # a price when scored, in SOL: 1.8 times pump.fun's launch price, so real money but not yet doubled


def coin(mint, creator, minutes_before=1, **extra):
    created = T0 - timedelta(minutes=minutes_before)
    return {"mint": mint, "name": f"{mint} coin", "symbol": mint.upper(), "creator": creator,
            "created_timestamp": int(created.timestamp() * 1000), "chain_id": "solana:5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp",
            "market_cap": 30.0, "usd_market_cap": 3600.0, "ath_market_cap": 3600.0, "complete": False,
            "associated_bonding_curve": f"{mint}-curve", **extra}


def pool(mint, dex="pump-fun", quote=WSOL):
    """A pool on GeckoTerminal's list of the newest Solana pools, as its API gives it."""
    return {"id": f"solana_{mint}-pool", "type": "pool",
            "attributes": {"address": f"{mint}-pool", "name": f"{mint.upper()} / SOL",
                           "pool_created_at": "2026-10-02T11:59:00Z", "fdv_usd": "4000.0"},
            "relationships": {"base_token": {"data": {"id": f"solana_{mint}", "type": "token"}},
                              "quote_token": {"data": {"id": quote, "type": "token"}},
                              "dex": {"data": {"id": dex, "type": "dex"}}}}


class Launches:
    """GeckoTerminal's newest Solana pools, page by page, and pump.fun's record of each coin, which a test can change
    between runs. ``answers`` replaces the answer for a page number or a mint with a response, or a handler."""

    def __init__(self, server: FakeServer, coins=(), *, url=NEW_POOLS):
        self.records = {c["mint"]: c for c in coins}
        self.pages = [[pool(m) for m in self.records], []]
        self.answers = {}
        server.add("GET", url, self.new_pools)
        server.add_prefix("GET", COIN, self.coin)

    def new_pools(self, request):
        page = int(request.url.params["page"])
        if page in self.answers:
            return answer(self.answers[page], request)
        return httpx.Response(200, json={"data": self.pages[page - 1] if page <= len(self.pages) else []})

    def coin(self, request):
        mint = request.url.path.rsplit("/", 1)[-1]
        if mint in self.answers:
            return answer(self.answers[mint], request)
        if mint not in self.records:
            return httpx.Response(404, json={"message": "Not found"})
        return httpx.Response(200, json=self.records[mint])


def answer(given, request):
    return given(request) if callable(given) else given


def no_answer(request):
    raise httpx.ConnectError("connection refused", request=request)


class Market:
    """DexScreener and Solana RPC answers that a test can change between runs."""

    def __init__(self, server: FakeServer):
        self.prices: dict[str, float] = {}
        self.untraded: set[str] = set()  # no trades in the last 5 minutes
        self.profiles: set[str] = set()  # a paid DexScreener token profile
        self.boosts: dict[str, int] = {}  # active paid DexScreener boosts
        self.dex: dict[str, str] = {}
        self.wallets: dict[str, list[int]] = {}  # creator -> blockTimes of its transactions
        self.holders: dict[str, list[tuple[str, float]]] = {}
        server.add_prefix("GET", DEX, self.pairs)
        server.add("POST", RPC, self.rpc)
        server.add("POST", "https://rpc.example/", self.rpc)

    def pairs(self, request):
        mints = request.url.path.rsplit("/", 1)[-1].split(",")
        return httpx.Response(200, json=[{
            "chainId": "solana", "dexId": self.dex.get(m, "pumpfun"), "baseToken": {"address": m},
            "quoteToken": {"symbol": "SOL"}, "priceNative": str(self.prices[m]), "marketCap": 4000.0,
            "txns": {"m5": {"buys": 0, "sells": 0} if m in self.untraded else {"buys": 3, "sells": 1},
                     "h1": {"buys": 20, "sells": 9}},
            "volume": {"h1": 900.0, "h24": 2000.0},
            **({"info": {"socials": [{"type": "twitter", "url": "https://x.com/example"}]}} if m in self.profiles else {}),
            **({"boosts": {"active": self.boosts[m]}} if m in self.boosts else {}),
        } for m in mints if m in self.prices])

    def rpc(self, request):
        body = json.loads(request.content)
        method, params = body["method"], body["params"]
        if method == "getSignaturesForAddress":
            result = [{"signature": f"s{i}", "blockTime": t} for i, t in enumerate(self.wallets.get(params[0], []))]
        else:  # getTokenLargestAccounts
            accounts = self.holders.get(params[0], [])
            result = {"value": [{"address": a, "uiAmountString": str(amount)} for a, amount in accounts]}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": result})


def run(server, store, at, sample=20):
    with server.client() as client:
        return PumpFunCollector(client, store).run(sample=sample, now=at, rng=random.Random(0))


def tokens(store):
    t = store.table("pf_tokens")
    return {r["mint"]: dict(r) for r in store.query(select(t))}


@pytest.fixture(autouse=True)
def public_sources(monkeypatch):
    """The public Solana node and GeckoTerminal without a key, whatever the machine running the tests has set."""
    monkeypatch.delenv("SOLANA_RPC_URL", raising=False)
    monkeypatch.delenv("COINGECKO_API_KEY", raising=False)


def test_discovery_samples_launches_and_keeps_the_rest(server, store):
    Launches(server, [coin(f"m{i}", f"c{i % 3}") for i in range(6)])
    Market(server)

    run(server, store, T0, sample=2)
    run(server, store, T0 + timedelta(minutes=5), sample=2)  # the same list again: nothing new

    rows = tokens(store)
    assert len(rows) == 6
    assert sorted(r["status"] for r in rows.values()) == ["new", "new", "skipped", "skipped", "skipped", "skipped"]
    assert all(r["peak_before"] == pytest.approx(3600 * 30 / 3600 / 1e9) for r in rows.values())


def test_tokens_are_scored_followed_and_labelled(server, store):
    day_ago = int((T0 - timedelta(days=30)).timestamp())
    Launches(server, [
        coin("good", "alice"), coin("dumpy", "bob"), coin("dumpy2", "bob", minutes_before=2)])
    market = Market(server)
    market.wallets = {"alice": [day_ago, day_ago + 3600],  # an ordinary month-old wallet
                      "bob": [int((T0 - timedelta(hours=2)).timestamp())]}  # created two hours before the launch
    market.prices = {"good": P, "dumpy": P, "dumpy2": P}

    scored = T0 + timedelta(minutes=11)
    run(server, store, T0)
    run(server, store, scored)
    rows = tokens(store)
    assert rows["good"]["status"] == "tracking" and rows["good"]["passed"] is True and rows["good"]["warnings"] == []
    assert rows["dumpy"]["warnings"] == ["serial", "fresh_wallet"] and rows["dumpy"]["passed"] is False
    assert rows["dumpy"]["features"]["creator_age_h"] == pytest.approx(2 - 1 / 60, abs=0.01)

    for after, good, dumpy in ((timedelta(hours=1), 1.2 * P, 3.0 * P), (timedelta(hours=6), 1.5 * P, 0.5 * P),
                               (timedelta(hours=24), 1.3 * P, 0.2 * P)):
        market.prices = {"good": good, "dumpy": dumpy, "dumpy2": dumpy}
        run(server, store, scored + after)

    rows = tokens(store)
    assert rows["good"]["status"] == "done" and rows["good"]["collapsed"] is False
    assert (rows["good"]["price_1h"], rows["good"]["price_6h"], rows["good"]["price_24h"]) == (1.2 * P, 1.5 * P, 1.3 * P)
    assert rows["dumpy"]["collapsed"] is True  # 0.2 is at most 10 % of the 3.0 peak
    assert rows["dumpy"]["peak_after"] == 3.0 * P and rows["dumpy"]["low_after"] == 0.2 * P
    assert (rows["dumpy"]["peak_1h"], rows["dumpy"]["peak_6h"]) == (3.0 * P, 3.0 * P)

    r = pumpfun.results(store)
    one_hour, six_hours, day = r["horizons"]
    assert r["measured"] and one_hour["measured"] == six_hours["measured"] == day["measured"] == 3
    assert one_hour["collapse_rate"] == 0 and six_hours["collapse_rate"] == 0  # 0.5 is still above 10 % of 3.0
    assert day["collapse_rate"] == pytest.approx(2 / 3)
    assert day["caught"] == 1.0 and day["kept"] == 1.0 and day["passed"] == 1 and day["passed_collapse_rate"] == 0.0
    assert day["passed_returns"]["median"] == pytest.approx(1.3 * (1 - pumpfun.FEE) ** 2 - 1)
    assert r["warnings_horizon"] == "24 timer"
    serial = next(w for w in r["warnings"] if w["key"] == "serial")
    assert (serial["n"], serial["collapse_with"], serial["collapse_without"]) == (2, 1.0, 0.0)

    # The fake-money portfolio bought the one token that passed and sold it after 24 hours.
    p = pumpfun.paper(store)
    assert p["trades"] == 1 and p["open"] == [] and p["win_rate"] == 1.0
    assert p["equity"] == pytest.approx(10 - 0.1 + 0.1 * 1.3 * (1 - pumpfun.FEE) ** 2)
    assert len(pumpfun.equity_history(store)) == 4  # recorded after each run since it bought


def test_slow_phase_and_missing_prices(server, store):
    Launches(server, [coin("a", "x"), coin("gone", "y")])
    market = Market(server)
    market.wallets = {"x": OLD_WALLET, "y": OLD_WALLET}
    market.prices = {"a": P, "gone": P}
    scored = T0 + timedelta(minutes=10)
    run(server, store, T0)
    run(server, store, scored)

    market.prices = {"a": 2 * P}  # "gone" disappears from DexScreener
    for minutes in range(5, 65, 5):
        run(server, store, scored + timedelta(minutes=minutes))
    rows = tokens(store)
    assert rows["gone"]["status"] == "missing" and rows["gone"]["misses"] == 12
    assert rows["a"]["price_1h"] == 2 * P

    # After 6 hours a token is checked every 30 minutes, not every run.
    run(server, store, scored + timedelta(hours=6, minutes=1))
    checked = tokens(store)["a"]["last_checked_at"]
    run(server, store, scored + timedelta(hours=6, minutes=6))
    assert tokens(store)["a"]["last_checked_at"] == checked
    run(server, store, scored + timedelta(hours=6, minutes=31))
    assert tokens(store)["a"]["last_checked_at"] != checked


def test_misses_count_in_a_row_so_a_token_dexscreener_skips_now_and_then_is_kept(server, store):
    Launches(server, [coin("a", "x"), coin("b", "y")])
    market = Market(server)
    market.wallets = {"x": OLD_WALLET, "y": OLD_WALLET}
    market.prices = {"a": P, "b": P}
    scored = T0 + timedelta(minutes=10)
    run(server, store, T0)
    run(server, store, scored)
    for minutes in range(5, 125, 5):  # "a" is left out of every second answer: 12 misses, never two in a row
        market.prices = {"b": P} if minutes % 10 else {"a": P, "b": P}
        run(server, store, scored + timedelta(minutes=minutes))
    assert tokens(store)["a"]["status"] == "tracking"


def test_an_empty_answer_for_several_tokens_is_an_outage(server, store):
    Launches(server, [coin(m, "x") for m in "abcde"])
    market = Market(server)
    market.wallets = {"x": OLD_WALLET}
    market.prices = {m: P for m in "abcde"}
    scored = T0 + timedelta(minutes=10)
    run(server, store, T0)
    run(server, store, scored)
    market.prices = {}  # DexScreener answers with an empty list
    for minutes in range(5, 125, 5):
        run(server, store, scored + timedelta(minutes=minutes))
    assert {r["status"] for r in tokens(store).values()} == {"tracking"}


def test_an_outage_is_judged_on_the_whole_run_not_one_batch(server, store, monkeypatch):
    """With 7 tokens asked in batches of 3, DexScreener's empty answers count against none, short last batch too."""
    monkeypatch.setattr(collector_module, "DEX_BATCH", 3)
    Launches(server, [coin(m, "x") for m in "abcdefg"])
    market = Market(server)
    market.wallets = {"x": OLD_WALLET}
    market.prices = {m: P for m in "abcdefg"}
    scored = T0 + timedelta(minutes=10)
    run(server, store, T0)
    run(server, store, scored)
    market.prices = {}
    for minutes in range(5, 125, 5):
        run(server, store, scored + timedelta(minutes=minutes))
    assert {r["status"] for r in tokens(store).values()} == {"tracking"}


def test_a_dexscreener_outage_counts_against_no_token(server, store):
    Launches(server, [coin("a", "x")])
    market = Market(server)
    market.wallets = {"x": OLD_WALLET}
    market.prices = {"a": P}
    scored = T0 + timedelta(minutes=10)
    run(server, store, T0)
    run(server, store, scored)

    server.prefix_routes.clear()
    server.add_prefix("GET", DEX, lambda _r: httpx.Response(503))
    for minutes in range(5, 125, 5):
        summary = run(server, store, scored + timedelta(minutes=minutes))
    row = tokens(store)["a"]
    assert row["status"] == "tracking" and row["misses"] == 0
    assert any("503" in w for w in summary.warnings)


def test_a_failed_wallet_lookup_leaves_the_token_out(server, store):
    Launches(server, [coin("a", "x")])
    market = Market(server)
    market.prices = {"a": P}
    server.add("POST", RPC, lambda _r: httpx.Response(429))
    scored = T0 + timedelta(minutes=10)
    run(server, store, T0)
    run(server, store, scored)

    row = tokens(store)["a"]
    assert row["complete"] is False and row["passed"] is False and row["warnings"] == []
    market.prices = {"a": 1e-8}
    run(server, store, scored + timedelta(hours=24))
    r = pumpfun.results(store)
    assert r["incomplete"] == 1 and not r["measured"]


def test_holder_concentration_needs_a_private_rpc(server, store, monkeypatch):
    monkeypatch.setenv("SOLANA_RPC_URL", "https://rpc.example/")
    Launches(server, [coin("whale", "w")])
    market = Market(server)
    market.prices = {"whale": P}
    market.holders = {"whale": [("whale-curve", 600e6), ("big", 250e6), ("small", 100e6)]}  # the curve is not a holder

    run(server, store, T0)
    run(server, store, T0 + timedelta(minutes=10))

    row = tokens(store)["whale"]
    assert row["features"]["top10_share"] == pytest.approx(0.35)
    assert "concentrated" in row["warnings"]
    assert not any(r.url.host == "api.mainnet-beta.solana.com" for r in server.requests)


@pytest.mark.parametrize("features, expected", [
    ({"serial": 0, "creator_tx": 40, "creator_history_complete": True, "creator_age_h": 500, "creator_tx_per_h": 0.1,
      "price": P, "peak_before": P}, []),
    ({"serial": 3}, ["serial"]),
    ({"creator_tx": 12, "creator_history_complete": True, "creator_age_h": 3}, ["fresh_wallet"]),
    # A full page of transactions: the wallet's age is unknown, but its pace is a robot's.
    ({"creator_tx": 200, "creator_history_complete": False, "creator_age_h": 3, "creator_tx_per_h": 300},
     ["busy_wallet"]),
    ({"creator_tx": 8, "creator_history_complete": True, "creator_age_h": 30, "creator_tx_per_h": 80}, []),
    ({"top10_share": 0.31}, ["concentrated"]),
    ({"price": 0.5 * P, "peak_before": P}, ["dumped"]),
    ({"price": 1.99 * pumpfun.LAUNCH_PRICE}, []),
    ({"price": 2 * pumpfun.LAUNCH_PRICE}, ["pumped"]),  # already doubled since launch
    ({"price": 3 * pumpfun.LAUNCH_PRICE, "peak_before": 8 * pumpfun.LAUNCH_PRICE}, ["dumped", "pumped"]),
    ({"graduated": True}, ["instant_graduation"]),
])
def test_warning_signs(features, expected):
    assert pumpfun.warning_signs(features) == expected


def test_only_tokens_with_real_money_are_measured(server, store):
    """At pump.fun's launch price a token has had no net buying; such tokens are scored but not followed."""
    Launches(server, [coin("flat", "a"), coin("bought", "b"), coin("idle", "c")])
    market = Market(server)
    market.wallets = {"a": OLD_WALLET, "b": OLD_WALLET, "c": OLD_WALLET}
    market.prices = {"flat": pumpfun.LAUNCH_PRICE * 1.02, "bought": pumpfun.LAUNCH_PRICE * 1.2,
                     "idle": pumpfun.LAUNCH_PRICE * 1.5}
    market.untraded = {"idle"}
    run(server, store, T0)
    run(server, store, T0 + timedelta(minutes=11))

    rows = tokens(store)
    assert (rows["bought"]["active"], rows["bought"]["passed"], rows["bought"]["status"]) == (True, True, "tracking")
    assert (rows["flat"]["active"], rows["flat"]["passed"], rows["flat"]["status"]) == (False, False, "scored")
    assert (rows["idle"]["active"], rows["idle"]["status"]) == (False, "scored")
    assert rows["flat"]["features"]["launch_multiple"] == pytest.approx(1.02)

    server.requests.clear()
    run(server, store, T0 + timedelta(minutes=16))
    followed = [m for r in server.requests if r.url.path.startswith("/tokens/v1/solana/")
                for m in r.url.path.rsplit("/", 1)[-1].split(",")]
    assert followed == ["bought"]
    r = pumpfun.results(store)
    assert r["inactive"] == 2 and r["status"]["scored"] == 2


def test_tokens_that_already_doubled_are_followed_but_not_bought(server, store):
    Launches(server, [coin("calm", "a"), coin("doubled", "b")])
    market = Market(server)
    market.wallets = {"a": OLD_WALLET, "b": OLD_WALLET}
    market.prices = {"calm": pumpfun.LAUNCH_PRICE * 1.9, "doubled": pumpfun.LAUNCH_PRICE * 2}
    run(server, store, T0)
    run(server, store, T0 + timedelta(minutes=11))

    rows = tokens(store)
    assert (rows["calm"]["passed"], rows["calm"]["warnings"]) == (True, [])
    assert (rows["doubled"]["passed"], rows["doubled"]["warnings"]) == (False, ["pumped"])
    assert rows["doubled"]["status"] == "tracking"  # still measured, so the page can show what the rule stopped
    assert [o["mint"] for o in pumpfun.paper(store)["open"]] == ["calm"]


def test_tokens_nobody_traded_after_scoring_are_quiet(store):
    add_token(store, "still", T0, "done", price_1h=1.0, peak_1h=1.0, price_24h=1.0, peak_after=1.0)
    add_token(store, "traded", T0, "done", price_1h=1.3, peak_1h=1.5, price_24h=1.2, peak_after=1.6)
    add_token(store, "rugged", T0, "done", price_1h=0.05, peak_1h=2.0, price_24h=0.01, peak_after=2.0, passed=False,
              collapsed=True)

    r = pumpfun.results(store)

    one_hour = r["horizons"][0]
    assert one_hour["measured"] == 3 and one_hour["collapse_rate"] == pytest.approx(1 / 3)
    assert one_hour["quiet_rate"] == pytest.approx(1 / 3)
    assert one_hour["kept"] == 1.0 and one_hour["caught"] == 1.0  # of the tokens that held up and were traded
    assert {t["mint"]: t["quiet"] for t in r["recent"]} == {"still": True, "traded": False, "rugged": False}


def test_each_screen_version_and_main_account_has_its_own_history(store):
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_equity").insert(), [
            # an earlier version's portfolio, and this version's before the main account took profit
            {"at": T0 - timedelta(hours=2), "cash": 5.0, "positions": 0.0, "equity": 5.0, "open_positions": 0,
             "screen_version": "pf1"},
            {"at": T0 - timedelta(hours=1), "cash": 6.0, "positions": 0.0, "equity": 6.0, "open_positions": 0,
             "screen_version": pumpfun.SCREEN_VERSION}])
    add_token(store, "a", T0, "tracking", last_price=1.0)
    pumpfun.snapshot(store, T0)
    assert [v for _, v in pumpfun.equity_history(store)] == [pytest.approx(10 - 0.1 + 0.1 * (1 - pumpfun.FEE) ** 2)]


def test_cli_runs_and_logs_the_collector(server, db_url, monkeypatch):
    Launches(server, [coin("a", "x")])
    Market(server)
    monkeypatch.setattr(cli, "PoliteClient", server.client)

    assert jobs.options_for(None, "pumpfun", {}) == {"sample": 50}  # every new launch in the list
    assert cli.main(["--db", db_url, "collect", "pumpfun", "--sample", "1"]) == 0
    from nordic_signals.store import Store
    with Store(db_url) as store:
        (run_row,) = store.last_runs()
        assert run_row["source"] == "pumpfun" and run_row["ok"] is True
        assert run_row["summary"]["tables"]["pf_tokens"]["inserted"] == 1


LOCKED = httpx.Response(403, json={"statusCode": 403, "path": "/coins-v3/x", "message": "Client not allowed"})


def break_discovery(launches, kind):
    """Discovery broken in one of the ways it can be: GeckoTerminal's page 1, or pump.fun's lookups of four new
    launches."""
    page_1 = {
        "HTTP 404": httpx.Response(404, json={"errors": [{"status": "404", "title": "Not Found"}]}),
        "HTTP 503": httpx.Response(503, headers={"Retry-After": "0"}),  # never retried, Retry-After or not
        "no answer": no_answer,
        "not JSON": httpx.Response(200, text="<html>Down for maintenance</html>"),
        "no list of pools": httpx.Response(200, json={"errors": [{"title": "Bad request"}]}),
        "no pools": httpx.Response(200, json={"data": []}),
        "no pump.fun launch": httpx.Response(200, json={"data": [
            pool("grad", dex="pumpswap"), pool("dbc", dex="meteora-dbc"),
            pool("usd", quote=USDC), pool("pq", quote="solana_Hcjgpump")]}),
    }
    if kind in page_1:
        launches.answers[1] = page_1[kind]
        return
    new = [coin(m, "z") for m in ("n1", "n2", "n3", "n4")]
    launches.records.update({c["mint"]: c for c in new})
    launches.pages[0] = [pool(c["mint"]) for c in new]
    for c in new:
        launches.answers[c["mint"]] = LOCKED if kind == "lookups refused" else httpx.Response(200, json={
            **c, "chain_id": "eth:1"})


@pytest.mark.parametrize("kind, reason", [
    ("HTTP 404", "GET https://api.geckoterminal.com/api/v2/networks/solana/new_pools?page=1 -> HTTP 404"),
    ("HTTP 503", "new_pools?page=1 -> HTTP 503"),
    ("no answer", "connection refused"),
    ("not JSON", "new_pools?page=1 answered something that is not JSON"),
    ("no list of pools", "new_pools?page=1 answered without a list of pools"),
    ("no pools", "listed no pump.fun launch quoted in SOL among 0 new pools"),
    ("no pump.fun launch", "listed no pump.fun launch quoted in SOL among 4 new pools"),
    ("lookups refused", "coins-v3/{mint} failed for the first 3 of 4 new launches (3 × HTTP 403), so pump.fun may "
                        "have locked the lookup; the rest were not tried"),
    ("no usable record", "coins-v3/{mint} failed for the first 3 of 4 new launches (3 × no usable record)")])
def test_a_failed_discovery_fails_the_run_once_the_rest_is_done(server, store, kind, reason):
    """From 2 December 2026 pump.fun's list answered HTTP 404 and every run was logged as a success, with a warning.
    Nothing in discovery is asked twice in a run: page 1 once, and the lookups stop after 3 failures in a row."""
    market = held_and_other(server, store)  # "held" was bought at T0 + 11 minutes
    break_discovery(market.launches, kind)
    market.prices["held"] = 2 * P
    later = T0 + timedelta(minutes=16)
    server.requests.clear()

    with server.client() as client:
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=later, rng=random.Random(0)) is None

    (logged,) = store.last_runs()
    assert logged["ok"] is False and logged["error"].startswith("DiscoveryFailed: no new launches: ")
    assert reason in logged["error"]
    asked = [r.url.path for r in server.requests if r.url.host != "api.dexscreener.com"]
    if kind.startswith("lookups") or kind == "no usable record":  # page 2 is not read once the lookup is locked
        assert asked == [urlpath(NEW_POOLS), "/coins-v3/n1", "/coins-v3/n2", "/coins-v3/n3"]
    else:
        assert asked == [urlpath(NEW_POOLS)]
    # The rest of the run was done: the open position was followed, and the account's value recorded.
    held = tokens(store)["held"]
    assert held["last_price"] == 2 * P and pumpfun._aware(held["last_checked_at"]) == later
    e = store.table("pf_equity")
    assert pumpfun._aware(store.scalar(select(func.max(e.c.at)))) == later
    assert logged["summary"]["tables"]["pf_tokens"] == {"inserted": 0, "updated": 2}  # both measured tokens followed


def urlpath(url):
    return httpx.URL(url).path


def test_discovery_takes_pump_fun_launches_quoted_in_sol_from_geckoterminal_and_pump_funs_records(server, store):
    mayhem = {"state": "active", "mode": "auto"}
    launches = Launches(server, [
        coin("a", "x", twitter="https://x.com/a", reply_count=7, real_sol_reserves=1e9, mayhem=mayhem,
             mayhem_state="active", quote_mint="11111111111111111111111111111111", protocol="pump"),
        coin("b", "y", mayhem=None), coin("c", "z", minutes_before=-0.25)])  # c: created after the run began
    launches.pages = [
        [pool("a"), pool("grad", dex="pumpswap"), pool("b"), pool("a"), pool("dbc", dex="meteora-dbc"),
         pool("usdc", quote=USDC), pool("pq", quote="solana_Hcjgpump"),
         # Addresses that are not letters and digits would change the lookup's path or break the request.
         pool("a/../../coins?x=1"), pool("bad\nmint"), pool("bad\x00mint"), pool("")],
        [pool("b"), pool("c"), {"id": "odd"}, "not a pool"],  # pages overlap, and an odd entry is passed over
    ]

    summary = run(server, store, T0)

    asked = [(r.url.host, r.url.path, dict(r.url.params)) for r in server.requests]
    assert asked == [("api.geckoterminal.com", urlpath(NEW_POOLS), {"page": "1"}),
                     *(("frontend-api-v3.pump.fun", f"/coins-v3/{m}", {}) for m in "ab"),  # a once, though listed twice
                     ("api.geckoterminal.com", urlpath(NEW_POOLS), {"page": "2"}),
                     ("frontend-api-v3.pump.fun", "/coins-v3/c", {})]  # page 1's launches are looked up first
    gecko, lookup = server.requests[0], server.requests[1]
    assert gecko.headers["accept"] == "application/json;version=20230203" and "x-cg-demo-api-key" not in gecko.headers
    assert "origin" not in lookup.headers and lookup.headers["user-agent"].startswith("Mozilla/5.0 (compatible; nordic")
    assert summary.fetches == 5 and summary.warnings == [] and summary.tables["pf_tokens"].inserted == 3
    assert summary.as_dict()["discovery"] == {"via": "geckoterminal", "pages": 2, "listed": 3, "new": 3, "found": 3,
                                              "failed": {}, "skipped": 0}
    rows = tokens(store)
    assert sorted(rows) == ["a", "b", "c"]
    assert rows["a"]["launch"] == {"market_cap": 30.0, "usd_market_cap": 3600.0, "ath_market_cap": 3600.0,
                                   "complete": False, "associated_bonding_curve": "a-curve",
                                   "twitter": "https://x.com/a", "mayhem": mayhem,
                                   "quote_mint": "11111111111111111111111111111111", "protocol": "pump",
                                   "discovered_via": "geckoterminal", "discovery_pages": 2}
    assert "mayhem" not in rows["b"]["launch"]  # a launch that is not in Mayhem mode
    assert rows["a"]["creator"] == "x" and pumpfun._aware(rows["a"]["created_at"]) == T0 - timedelta(minutes=1)
    assert rows["a"]["peak_before"] == pytest.approx(30 / 1e9) and rows["a"]["status"] == "new"
    assert pumpfun._aware(rows["a"]["discovered_at"]) == T0
    # A page read later in the run can list a launch created after it began: found no earlier than created.
    assert pumpfun._aware(rows["c"]["discovered_at"]) == pumpfun._aware(rows["c"]["created_at"]) > T0


def test_launches_already_stored_are_not_looked_up_again(server, store):
    launches = Launches(server, [coin("a", "x"), coin("b", "y")])
    run(server, store, T0)
    launches.records["c"] = coin("c", "z")
    launches.pages[1] = [pool("b"), pool("c")]
    server.requests.clear()

    run(server, store, T0 + timedelta(minutes=5))

    assert [r.url.path for r in server.requests if r.url.host == "frontend-api-v3.pump.fun"] == ["/coins-v3/c"]
    assert sorted(tokens(store)) == ["a", "b", "c"]


def test_discovery_keeps_its_distance_and_never_asks_twice(server, store):
    """GeckoTerminal's keyless limit is about 5 calls a minute, shared by everyone on the IP address, and it sends
    Retry-After: 0 with a 429, which the shared client would take as leave to ask again at once."""
    launches = Launches(server, [coin("a", "x"), coin("b", "y")])
    waits = []
    with PoliteClient(transport=httpx.MockTransport(server), sleep=waits.append, clock=lambda: 0.0) as client:
        PumpFunCollector(client, store).run(sample=20, now=T0, rng=random.Random(0))
        assert waits == [0.5, 15.0]  # the second lookup half a second after the first; page 2 15 s after page 1
        # Short timeouts, so a source that hangs holds up the lane's other jobs only briefly.
        assert [(r.url.host, r.extensions["timeout"]["read"]) for r in server.requests] == [
            ("api.geckoterminal.com", 20.0), ("frontend-api-v3.pump.fun", 10.0), ("frontend-api-v3.pump.fun", 10.0),
            ("api.geckoterminal.com", 20.0)]

        launches.answers[1] = httpx.Response(429, headers={"Retry-After": "0"})
        server.requests.clear()
        summary = PumpFunCollector(client, store).run(sample=20, now=T0 + timedelta(minutes=5), rng=random.Random(0))
    assert [r.url.host for r in server.requests if r.url.host != "api.dexscreener.com"] == ["api.geckoterminal.com"]
    assert summary.warnings[0] == ("GeckoTerminal svarte HTTP 429 (for mange forespørsler), så ingen nye lanseringer "
                                   "ble hentet denne gangen. Neste kjøring prøver igjen.")


def test_a_429_on_page_1_skips_the_run_with_a_warning(server, store):
    """A rate limit shared with strangers says nothing about the source; pump.fun goes stale if it lasts 6 hours."""
    market = held_and_other(server, store)
    market.launches.answers[1] = httpx.Response(429, json={"status": {"error_code": 429}})
    market.prices["held"] = 2 * P
    later = T0 + timedelta(minutes=16)

    with server.client() as client:
        summary = jobs.run_source(store, client, "pumpfun", sample=20, now=later, rng=random.Random(0))

    (logged,) = store.last_runs()
    assert logged["ok"] is True and logged["error"] is None
    assert logged["summary"]["warnings"] == summary.warnings and "GeckoTerminal svarte HTTP 429" in summary.warnings[0]
    assert tokens(store)["held"]["last_price"] == 2 * P  # the rest of the run was done


@pytest.mark.parametrize("page_2, why", [
    (httpx.Response(429, headers={"Retry-After": "0"}), None),
    (httpx.Response(500), "HTTP 500"), (no_answer, "ikke noe svar"), (httpx.Response(200, text="<html>"), "ikke JSON"),
    (httpx.Response(200, json={"data": {"id": "x"}}), "ingen liste over pooler")])
def test_paging_stops_at_the_first_page_that_cannot_be_read(server, store, monkeypatch, page_2, why):
    monkeypatch.setattr(collector_module, "PAGES", 3)
    launches = Launches(server, [coin("a", "x"), coin("b", "y")])
    launches.pages = [[pool("a")], [pool("b")], [pool("b")]]
    launches.answers[2] = page_2

    with server.client() as client:
        summary = jobs.run_source(store, client, "pumpfun", sample=20, now=T0, rng=random.Random(0))

    assert summary is not None and sorted(tokens(store)) == ["a"]  # page 1's launches are kept
    assert [r.url.params["page"] for r in server.requests if r.url.host == "api.geckoterminal.com"] == ["1", "2"]
    (warning,) = summary.warnings
    if why is None:
        assert warning == ("GeckoTerminal svarte HTTP 429 (for mange forespørsler) på side 2 av de nye poolene, så "
                           "denne kjøringen bruker bare side 1.")
    else:
        assert warning == (f"GeckoTerminals side 2 av de nye poolene kunne ikke leses ({why}), så denne kjøringen "
                           "bruker bare side 1.")


def test_launches_pump_fun_cannot_look_up_are_skipped_with_a_warning(server, store):
    launches = Launches(server, [coin(m, "x") for m in ("a", "b", "c", "d", "e")])
    launches.answers.update({"a": LOCKED, "c": no_answer, "d": httpx.Response(200, json=coin("other", "x"))})

    with server.client() as client:
        summary = jobs.run_source(store, client, "pumpfun", sample=20, now=T0, rng=random.Random(0))

    assert sorted(tokens(store)) == ["b", "e"]
    assert summary.warnings == ["3 av 5 nye lanseringer ble hoppet over fordi pump.fun-oppslaget feilet (1 × HTTP "
                                "403, 1 × ikke noe svar, 1 × ingen brukbar oppføring)."]
    assert summary.as_dict()["discovery"] == {
        "via": "geckoterminal", "pages": 2, "listed": 5, "new": 5, "found": 2, "skipped": 0,
        "failed": {"HTTP 403": 1, "no answer": 1, "no usable record": 1}}


def test_too_few_lookups_to_tell_a_lock_from_a_blip_only_warn(server, store):
    launches = Launches(server, [coin("a", "x"), coin("b", "y")])
    launches.answers.update({"a": LOCKED, "b": LOCKED})

    with server.client() as client:
        summary = jobs.run_source(store, client, "pumpfun", sample=20, now=T0, rng=random.Random(0))

    assert summary is not None and tokens(store) == {}
    assert summary.warnings == ["2 av 2 nye lanseringer ble hoppet over fordi pump.fun-oppslaget feilet (2 × HTTP "
                                "403)."]


def test_a_429_from_pump_fun_stops_the_lookups_for_the_run(server, store):
    launches = Launches(server, [coin(m, "x") for m in ("a", "b", "c", "d")])
    launches.answers["b"] = httpx.Response(429, headers={"Retry-After": "0"})

    summary = run(server, store, T0)

    assert [r.url.path for r in server.requests if r.url.host == "frontend-api-v3.pump.fun"] == ["/coins-v3/a",
                                                                                                "/coins-v3/b"]
    assert sorted(tokens(store)) == ["a"]
    assert summary.warnings == ["pump.fun svarte HTTP 429 (for mange forespørsler), så 3 av 4 nye lanseringer ble "
                                "hoppet over denne gangen."]


def test_a_lock_is_told_apart_from_a_blip_at_exactly_three_lookups(server, store):
    launches = Launches(server, [coin(m, "x") for m in ("a", "b", "c")])
    launches.answers.update({m: LOCKED for m in "abc"})

    with server.client() as client:
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=T0, rng=random.Random(0)) is None

    (logged,) = store.last_runs()
    assert logged["error"].endswith("coins-v3/{mint} failed for all 3 new launches (3 × HTTP 403), so pump.fun may "
                                    "have locked the lookup; the next try is after 2026-10-02 13:00 UTC")
    assert logged["summary"]["discovery"]["skipped"] == 0


def pumpfun_run(server, store, at):
    """One scheduled run, logged in runs: what it asked GeckoTerminal and pump.fun, and how it was logged."""
    server.requests.clear()
    with server.client() as client:
        jobs.run_source(store, client, "pumpfun", sample=20, now=at, rng=random.Random(0))
    asked = [r.url.path for r in server.requests if r.url.host != "api.dexscreener.com"]
    return asked, [r for r in store.last_runs() if r["source"] == "pumpfun"][0]


def test_a_locked_lookup_is_asked_again_only_after_an_hour(server, store):
    """pump.fun answered every lookup with HTTP 403, "Client not allowed", from 30 December 2026: a client it has
    turned away does not knock every 5 minutes, and the runs in between fail, saying until when."""
    launches = Launches(server, [coin(m, "x") for m in ("a", "b", "c", "d")])
    launches.answers.update({m: LOCKED for m in "abcd"})
    looked_up = [urlpath(NEW_POOLS), "/coins-v3/a", "/coins-v3/b", "/coins-v3/c"]
    first = {"since": T0.isoformat(), "probed": T0.isoformat(), "reason": "3 × HTTP 403"}

    asked, logged = pumpfun_run(server, store, T0)
    assert asked == looked_up and logged["ok"] is False
    assert logged["error"].endswith("the rest were not tried; the next try is after 2026-10-02 13:00 UTC")
    assert logged["summary"]["discovery"]["locked"] == first

    asked, logged = pumpfun_run(server, store, T0 + timedelta(minutes=55))
    assert asked == [] and logged["ok"] is False
    assert logged["error"] == ("DiscoveryFailed: no new launches: pump.fun's lookup has refused this client since "
                               "2026-10-02 12:00 UTC (3 × HTTP 403 at the last try, 2026-10-02 12:00 UTC), so "
                               "discovery is paused until 2026-10-02 13:00 UTC")
    assert logged["summary"]["discovery"]["locked"] == first

    # An hour on, it asks again; a run that cannot tell (GeckoTerminal busy) keeps the record, and the next one asks.
    launches.answers[1] = httpx.Response(429)
    asked, logged = pumpfun_run(server, store, T0 + timedelta(hours=1))
    assert asked == [urlpath(NEW_POOLS)] and logged["ok"] is True
    assert logged["summary"]["discovery"]["locked"] == first
    del launches.answers[1]
    asked, logged = pumpfun_run(server, store, T0 + timedelta(minutes=65))
    assert asked == looked_up and logged["ok"] is False
    again = {**first, "probed": (T0 + timedelta(minutes=65)).isoformat()}
    assert logged["summary"]["discovery"]["locked"] == again
    assert logged["error"].endswith("; the next try is after 2026-10-02 14:05 UTC")
    asked, logged = pumpfun_run(server, store, T0 + timedelta(minutes=70))
    assert asked == [] and "since 2026-10-02 12:00 UTC" in logged["error"] and "13:05 UTC)" in logged["error"]

    # Once pump.fun answers again, the launches are stored and the record ends.
    launches.answers.clear()
    launches.records = {"e": coin("e", "x", minutes_before=-124)}
    launches.pages = [[pool("e")], []]
    asked, logged = pumpfun_run(server, store, T0 + timedelta(minutes=125))
    assert asked == [urlpath(NEW_POOLS), "/coins-v3/e", urlpath(NEW_POOLS)] and logged["ok"] is True
    assert "locked" not in logged["summary"]["discovery"] and "e" in tokens(store)
    asked, logged = pumpfun_run(server, store, T0 + timedelta(minutes=130))
    assert asked == [urlpath(NEW_POOLS), urlpath(NEW_POOLS)] and logged["ok"] is True


def hangs(request):
    raise httpx.ReadTimeout("timed out", request=request)


@pytest.mark.parametrize("failure, reason", [
    (httpx.Response(503), "3 × HTTP 503"),
    (hangs, "3 × no answer"),
    (httpx.Response(200, json={"mint": "other"}), "3 × no usable record"),
    ("mixed", "2 × HTTP 403, 1 × HTTP 502")])
def test_a_lookup_that_is_down_rather_than_refused_is_asked_again_at_the_next_run(server, store, failure, reason):
    """Only a refusal says pump.fun has turned this client away; a timeout or a 5xx (pump.fun or Cloudflare having a
    bad minute) pausing discovery for an hour would lose some 300 launches for nothing."""
    launches = Launches(server, [coin(m, "x") for m in ("a", "b", "c", "d")])
    launches.answers.update({"a": LOCKED, "b": httpx.Response(502), "c": LOCKED} if failure == "mixed" else
                            {m: failure for m in "abcd"})
    looked_up = [urlpath(NEW_POOLS), "/coins-v3/a", "/coins-v3/b", "/coins-v3/c"]

    asked, logged = pumpfun_run(server, store, T0)
    assert asked == looked_up and logged["ok"] is False
    assert logged["error"].endswith(f"({reason}), so pump.fun may be down; the rest were not tried")
    assert "locked" not in logged["summary"]["discovery"]

    launches.answers.clear()
    asked, logged = pumpfun_run(server, store, T0 + timedelta(minutes=5))
    assert asked[:2] == [urlpath(NEW_POOLS), "/coins-v3/a"] and logged["ok"] is True
    assert sorted(tokens(store)) == ["a", "b", "c", "d"]


def test_lookups_stop_after_three_unanswered_once_one_was_answered(server, store):
    """pump.fun answering every other lookup and hanging on the rest never fails 3 in a row, but each hang waits
    LOOKUP_TIMEOUT, so 3 unanswered in all end the lookups for the run."""
    mints = [f"m{i}" for i in range(27)]
    launches = Launches(server, [coin(m, "x") for m in mints])
    launches.answers.update({m: hangs for m in mints[1::2]})

    with server.client() as client:
        summary = jobs.run_source(store, client, "pumpfun", sample=50, now=T0, rng=random.Random(0))

    assert [r.url.path for r in server.requests] == [urlpath(NEW_POOLS), *(f"/coins-v3/{m}" for m in mints[:6])]
    assert sorted(tokens(store)) == ["m0", "m2", "m4"]
    assert summary.warnings == [
        "pump.fun svarte ikke på 3 oppslag, så 21 av 27 nye lanseringer ble hoppet over denne gangen.",
        "3 av 27 nye lanseringer ble hoppet over fordi pump.fun-oppslaget feilet (3 × ikke noe svar)."]
    assert summary.as_dict()["discovery"]["skipped"] == 21


@pytest.mark.parametrize("locked", [
    {"since": "yesterday", "probed": "2026-10-02T11:59:00+00:00", "reason": "3 × HTTP 403"},
    {"since": "2026-10-02T11:00:00", "probed": "2026-10-02T11:59:00", "reason": "3 × HTTP 403"},  # no time zone
    {"since": "2026-10-02T11:00:00+00:00", "probed": "2026-10-02T11:59:00+00:00"},
    "locked"])
def test_a_lock_record_this_code_did_not_write_is_ignored(server, store, locked):
    Launches(server, [coin("a", "x")])
    run_id = store.start_run("pumpfun")
    store.finish_run(run_id, ok=False, summary={"discovery": {"locked": locked}}, error="DiscoveryFailed: ...")

    asked, logged = pumpfun_run(server, store, T0)

    assert asked == [urlpath(NEW_POOLS), "/coins-v3/a", urlpath(NEW_POOLS)] and logged["ok"] is True
    assert "a" in tokens(store)


def test_lookups_stop_after_three_failures_in_a_row_once_one_was_answered(server, store):
    """pump.fun answering one lookup (a cached answer, say) and hanging on the rest: each would wait for the
    timeout, and the pumpfun lane's other jobs (the quotes every minute) would wait behind them."""
    mints = [f"m{i}" for i in range(27)]
    launches = Launches(server, [coin(m, "x") for m in mints])

    def hangs(request):
        raise httpx.ReadTimeout("timed out", request=request)

    launches.answers.update({m: hangs for m in mints[1:]})

    with server.client() as client:
        summary = jobs.run_source(store, client, "pumpfun", sample=50, now=T0, rng=random.Random(0))

    assert [r.url.path for r in server.requests] == [urlpath(NEW_POOLS), *(f"/coins-v3/{m}" for m in mints[:4])]
    assert sorted(tokens(store)) == ["m0"]  # page 2 is not read either: its lookups would go the same way
    assert summary.warnings == [
        "pump.fun-oppslaget feilet 3 ganger på rad, så 23 av 27 nye lanseringer ble hoppet over denne gangen.",
        "3 av 27 nye lanseringer ble hoppet over fordi pump.fun-oppslaget feilet (3 × ikke noe svar)."]
    assert summary.as_dict()["discovery"] == {"via": "geckoterminal", "pages": 1, "listed": 27, "new": 27,
                                              "found": 1, "failed": {"no answer": 3}, "skipped": 23}


def corrupt_gzip(request):
    return httpx.Response(200, headers={"Content-Encoding": "gzip"}, content=b"not gzip at all")


@pytest.mark.parametrize("odd, why", [
    (corrupt_gzip, "ikke noe svar"),
    (httpx.Response(302, headers={"Location": "https://frontend-api-v3.pump.fun/coins-v3/n2"}), "HTTP 302"),
    ({"created_timestamp": "1790000000000"}, "ingen brukbar oppføring"),
    ({"created_timestamp": None}, "ingen brukbar oppføring"),
    ({"created_timestamp": 0}, "ingen brukbar oppføring"),
    ({"created_timestamp": True}, "ingen brukbar oppføring"),
    ({"created_timestamp": 1e300}, "ingen brukbar oppføring"),
    ("no created_timestamp", "ingen brukbar oppføring")])
def test_an_odd_answer_from_pump_fun_skips_that_launch_only(server, store, odd, why):
    """Answers of a shape the lookup did not expect used to end the whole run, so the open positions went
    unfollowed; a redirect is not followed, so it cannot skip the host's interval."""
    market = held_and_other(server, store)
    launches = market.launches
    new = {"n1": coin("n1", "z"), "n2": coin("n2", "z")}
    launches.records.update(new)
    launches.pages[0] = [pool("n1"), pool("n2")]
    if odd == "no created_timestamp":
        launches.answers["n2"] = httpx.Response(200, json={k: v for k, v in new["n2"].items()
                                                           if k != "created_timestamp"})
    elif isinstance(odd, dict):
        launches.answers["n2"] = httpx.Response(200, json={**new["n2"], **odd})
    else:
        launches.answers["n2"] = odd
    market.prices["held"] = 2 * P
    later = T0 + timedelta(minutes=16)
    server.requests.clear()

    with server.client() as client:
        summary = jobs.run_source(store, client, "pumpfun", sample=20, now=later, rng=random.Random(0))

    assert summary is not None and "n1" in tokens(store) and "n2" not in tokens(store)
    assert summary.warnings == [f"1 av 2 nye lanseringer ble hoppet over fordi pump.fun-oppslaget feilet (1 × {why})."]
    assert [r.url.path for r in server.requests if r.url.host == "frontend-api-v3.pump.fun"] == ["/coins-v3/n1",
                                                                                                "/coins-v3/n2"]
    assert tokens(store)["held"]["last_price"] == 2 * P


def test_anything_else_wrong_in_discovery_fails_it_once_the_rest_is_done(server, store):
    """A record of a shape nobody foresaw, here a name the database cannot store: discovery fails, naming the
    error, and the open positions are still followed."""
    market = held_and_other(server, store)
    market.launches.records["n1"] = coin("n1", "z", name={"text": "not a string"})
    market.launches.pages[0] = [pool("n1")]
    market.prices["held"] = 2 * P
    later = T0 + timedelta(minutes=16)

    with server.client() as client:
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=later, rng=random.Random(0)) is None

    (logged, *_) = store.last_runs()
    assert logged["error"].startswith("DiscoveryFailed: no new launches: ") and "n1" not in tokens(store)
    held = tokens(store)["held"]
    assert held["last_price"] == 2 * P and pumpfun._aware(held["last_checked_at"]) == later
    e = store.table("pf_equity")
    assert pumpfun._aware(store.scalar(select(func.max(e.c.at)))) == later


def test_the_clients_retries_are_left_on_for_the_rest_of_the_run(server, store):
    """Discovery asks once, but DexScreener and Solana RPC are still asked again after a 503 in the same run."""
    market = held_and_other(server, store)
    market.launches.answers[1] = httpx.Response(503, headers={"Retry-After": "0"})
    market.prices["held"] = 2 * P
    dex = []

    def flaky(handler):
        def answer(request):
            dex.append(request)
            return httpx.Response(503, headers={"Retry-After": "0"}) if len(dex) == 1 else handler(request)
        return answer

    server.prefix_routes = [(m, host, prefix, flaky(h) if host == "api.dexscreener.com" else h)
                            for m, host, prefix, h in server.prefix_routes]
    server.requests.clear()

    with server.client() as client:
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=T0 + timedelta(minutes=16),
                               rng=random.Random(0)) is None  # page 1's 503 fails discovery

    assert [r.url.host for r in server.requests].count("api.geckoterminal.com") == 1  # not asked again
    assert len(dex) == 2 and tokens(store)["held"]["last_price"] == 2 * P  # asked again, and followed


SECRET = "CG-test-key-that-must-never-show"


@pytest.mark.parametrize("refused", [401, 403])
def test_a_coingecko_key_switches_to_its_api_and_never_shows(server, store, monkeypatch, caplog, refused):
    monkeypatch.setenv("COINGECKO_API_KEY", SECRET)
    launches = Launches(server, [coin("a", "x"), coin("b", "y")], url=NEW_POOLS_WITH_KEY)
    market = Market(server)
    market.prices = {"a": P, "b": P}

    with server.client() as client:
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=T0, rng=random.Random(0)) is not None
        launches.answers[1] = httpx.Response(429)
        rate_limited = jobs.run_source(store, client, "pumpfun", sample=20, now=T0 + timedelta(minutes=11),
                                       rng=random.Random(0))  # a and b are scored: DexScreener and RPC are asked
        launches.answers[1] = httpx.Response(refused, json={"status": {"error_code": 10002, "error_message": "bad"}})
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=T0 + timedelta(minutes=16),
                               rng=random.Random(0)) is None

    gecko = [r for r in server.requests if r.url.host in ("api.coingecko.com", "api.geckoterminal.com")]
    assert [(r.url.host, r.url.path, dict(r.url.params)) for r in gecko] == [
        ("api.coingecko.com", "/api/v3/onchain/networks/solana/new_pools", {"page": "1"})] * 3  # one page a run
    assert all(r.headers["x-cg-demo-api-key"] == SECRET and SECRET not in str(r.url) for r in gecko)
    # The key goes to CoinGecko only: not to pump.fun, DexScreener or Solana RPC.
    others = [r for r in server.requests if r.url.host != "api.coingecko.com"]
    assert {"frontend-api-v3.pump.fun", "api.dexscreener.com", "api.mainnet-beta.solana.com"} <= {
        r.url.host for r in others}
    assert not any("x-cg-demo-api-key" in r.headers or SECRET in str(r.headers) for r in others)
    rows = tokens(store)
    assert sorted(rows) == ["a", "b"]
    assert {r["launch"]["discovered_via"] for r in rows.values()} == {"coingecko"}  # not the keyless list's name
    assert {r["launch"]["discovery_pages"] for r in rows.values()} == {1}
    assert rate_limited.warnings[0].startswith("CoinGecko svarte HTTP 429")
    refused_run, *_ = store.last_runs()
    assert refused_run["error"] == ("DiscoveryFailed: no new launches: CoinGecko refused the key in "
                                    "COINGECKO_API_KEY (GET https://api.coingecko.com/api/v3/onchain/networks/solana/"
                                    f"new_pools?page=1 -> HTTP {refused}); check the variable")
    runs = store.query(select(store.table("runs")))
    assert len(runs) == 3 and SECRET not in json.dumps([dict(r) for r in runs], default=str)
    assert SECRET not in json.dumps(list(rows.values()), default=str)
    assert SECRET not in caplog.text


@pytest.mark.parametrize("key", ["CG-secret-key\nX-Other: 1", "\u201cCG-secret-key\u201d", "CG-secret key", "CG-a"])
def test_a_key_that_is_not_a_plain_key_is_never_sent_and_never_shows(server, store, monkeypatch, caplog, key):
    """A line break or smart quotes pasted into the Railway variable: a header cannot carry them, and the error
    would quote the key in full on the Data page and in the log."""
    market = held_and_other(server, store)
    Launches(server, [coin("n1", "z")], url=NEW_POOLS_WITH_KEY)
    monkeypatch.setenv("COINGECKO_API_KEY", key)
    market.prices["held"] = 2 * P
    server.requests.clear()

    with server.client() as client:
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=T0 + timedelta(minutes=16),
                               rng=random.Random(0)) is None

    assert [r for r in server.requests if r.url.host != "api.dexscreener.com"] == []  # nothing sent at all
    (logged, *_) = store.last_runs()
    assert logged["error"] == ("DiscoveryFailed: no new launches: COINGECKO_API_KEY does not hold a plain CoinGecko "
                               "key (only letters, digits, - and _), so it was not sent; check the variable")
    assert tokens(store)["held"]["last_price"] == 2 * P  # the rest of the run was done
    runs = json.dumps([dict(r) for r in store.query(select(store.table("runs")))], default=str)
    assert key.strip() not in runs and key.strip() not in caplog.text


def test_an_error_that_quotes_the_key_is_stored_without_it(server, store, monkeypatch, caplog):
    monkeypatch.setenv("COINGECKO_API_KEY", SECRET)
    launches = Launches(server, [coin("a", "x")], url=NEW_POOLS_WITH_KEY)

    def quoting(request):
        raise httpx.ConnectError(f"refused {request.headers['x-cg-demo-api-key']}", request=request)

    launches.answers[1] = quoting
    with server.client() as client:
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=T0, rng=random.Random(0)) is None

    (logged,) = store.last_runs()
    assert logged["error"].endswith("new_pools: refused ***") and SECRET not in caplog.text


def test_discovery_follows_no_redirect(server, store, monkeypatch):
    """A redirect would skip the host's interval and could take the key to another host."""
    monkeypatch.setenv("COINGECKO_API_KEY", SECRET)
    launches = Launches(server, [coin("a", "x")], url=NEW_POOLS_WITH_KEY)
    launches.answers[1] = httpx.Response(302, headers={"Location": "https://elsewhere.example/new_pools"})

    with server.client() as client:
        assert jobs.run_source(store, client, "pumpfun", sample=20, now=T0, rng=random.Random(0)) is None

    assert "elsewhere.example" not in {r.url.host for r in server.requests}
    (logged,) = store.last_runs()
    assert logged["error"].endswith("new_pools?page=1 -> HTTP 302")


def test_an_account_below_one_stake_with_nothing_open_cannot_trade_and_discovery_goes_stale(store):
    assert pumpfun.can_trade(pumpfun.PAPER_STAKE, 0) and pumpfun.can_trade(0.05, 1)  # a sale can bring cash back
    assert not pumpfun.can_trade(0.0999, 0)
    assert pumpfun.newest_launch(store) is None and pumpfun.discovery_stale(None, T0)
    add_token(store, "a", T0, "done")
    add_token(store, "b", T0 + timedelta(hours=2), "done")
    assert pumpfun.newest_launch(store) == T0 + timedelta(hours=2)
    assert pumpfun.newest_launch(store, T0 + timedelta(hours=1)) == T0  # what had been found by then
    assert not pumpfun.discovery_stale(T0, T0 + pumpfun.STALE_AFTER)
    assert pumpfun.discovery_stale(T0, T0 + pumpfun.STALE_AFTER + timedelta(seconds=1))


def test_the_page_says_when_discovery_or_the_main_account_has_stopped(store, db_url, monkeypatch):
    monkeypatch.setattr(pumpfun, "PAPER_START", 0.05)  # less than one stake: the token that passes is skipped
    add_token(store, "a", T0, "done", price_24h=1.0)
    with page_client(db_url, monkeypatch) as client:
        stopped = client.get("/pumpfun").text
        monkeypatch.setattr(pumpfun, "PAPER_START", 10.0)
        add_token(store, "fresh", datetime.now(timezone.utc) - timedelta(hours=1), "new", passed=False)
        working = client.get("/pumpfun").text

    assert 'id="pf-discovery-stale"' in stopped and "Ingen nye lanseringer funnet siden" in stopped
    assert 'id="pf-stuck"' in stopped and "0,050&nbsp;SOL, mindre enn innsatsen på 0,1&nbsp;SOL" in stopped
    assert 'id="pf-discovery-stale"' not in working and 'id="pf-stuck"' not in working


def test_the_page_says_when_discovery_has_found_nothing_yet(store, db_url, monkeypatch):
    with page_client(db_url, monkeypatch) as client:
        never_ran = client.get("/pumpfun").text
        run_id = store.start_run("pumpfun")
        store.finish_run(run_id, ok=False, summary={}, error="DiscoveryFailed: no new launches: ...")
        failing = client.get("/pumpfun").text

    assert 'id="pf-discovery-stale"' not in never_ran
    assert 'id="pf-discovery-stale"' in failing and "Ingen lanseringer funnet ennå." in failing


def test_measurement_page(server, store, db_url, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_ID", raising=False)
    monkeypatch.setenv("SCHEDULER", "off")
    with TestClient(web.create_app(db_url)) as client:
        page = client.get("/pumpfun").text
    assert "Ingen målinger ennå" in page and "Ingen bags akkurat nå" in page and 'class="degen"' in page
    # GeckoTerminal's and CoinGecko's terms: a credit beside the launch figures, the CoinGecko phrase as they give it.
    credit = re.search(r'<p class="small muted" id="pf-sources">(.*?)</p>', page, re.S).group(1)
    assert re.sub(r"\s+", " ", credit).startswith(
        'Nye lanseringer finnes via <a href="https://www.geckoterminal.com" target="_blank" rel="noopener">'
        'GeckoTerminal</a>. Powered by <a href="https://www.coingecko.com/en/api/" target="_blank" '
        'rel="noopener">Coingecko API</a>.')
    assert page.index("Lanseringer sett") < page.index('id="pf-sources"')

    test_tokens_are_scored_followed_and_labelled(server, store)
    with TestClient(web.create_app(db_url)) as client:
        page = client.get("/pumpfun?periode=alt").text  # all of the account's history, whatever the date
    assert "Siste ferdig målte tokens" in page and "good coin" in page and "Kollapset" in page
    assert "Utstederen har lansert andre tokens det siste døgnet" in page
    assert "Siste salg" in page and 'class="chart spark spark-mini"' in page and "Lenker ved lanseringen" in page
    assert page.count("<svg") == 3  # account value, the sold position's path and results per trade


def add_token(store, mint, scored, status, *, price_24h=None, last_price=None, last_checked=None, passed=True,
              price_t=1.0, **columns):
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_tokens").insert().values(
            mint=mint, name=f"{mint} coin", symbol=mint.upper(), creator="c", created_at=scored, discovered_at=scored,
            sampled=True, status=status, scored_at=scored, screen_version=pumpfun.SCREEN_VERSION, active=True,
            complete=True, passed=passed, warnings=[], price_t=price_t, price_24h=price_24h, last_price=last_price,
            last_checked_at=last_checked, misses=0, **columns))


def test_paper_portfolio_replays_the_tokens_that_passed(store, monkeypatch):
    monkeypatch.setattr(pumpfun, "PAPER_START", 0.3)  # room for three positions
    add_token(store, "won", T0, "done", price_24h=2.0)
    add_token(store, "lost", T0 + timedelta(hours=1), "missing", last_checked=T0 + timedelta(hours=3),
              last_price=0.4)  # gone from DexScreener: sold at the last price seen
    add_token(store, "open", T0 + timedelta(hours=2), "tracking", last_price=0.5)
    add_token(store, "late", T0 + timedelta(hours=2, minutes=30), "tracking", last_price=1.0)  # no cash left
    add_token(store, "stopped", T0, "done", price_24h=9.0, passed=False)  # never bought

    p = pumpfun.paper(store)

    kept = (1 - pumpfun.FEE) ** 2
    won = next(c for c in p["closed"] if c["mint"] == "won")
    assert won["result"] == pytest.approx(2.0 * kept - 1)
    lost = next(c for c in p["closed"] if c["mint"] == "lost")
    assert lost["lost"] and lost["result"] == pytest.approx(0.4 * kept - 1)
    assert [o["mint"] for o in p["open"]] == ["open"] and p["open"][0]["result"] == pytest.approx(0.5 * kept - 1)
    assert p["skipped"] == 1 and p["trades"] == 2 and p["win_rate"] == 0.5
    assert p["cash"] == pytest.approx(0.1 * 2.0 * kept + 0.1 * 0.4 * kept)
    assert p["equity"] == pytest.approx(0.1 * 2.0 * kept + 0.1 * 0.4 * kept + 0.1 * 0.5 * kept)
    counts = {b["label"]: b["count"] for b in p["bins"]}
    assert counts["≤ −90"] == 0 and counts["+50…+100"] == 1 and sum(counts.values()) == 2


def test_a_token_gone_without_a_price_sells_at_the_launch_price_on_the_curve(store, monkeypatch):
    monkeypatch.setattr(pumpfun, "PAPER_START", 0.1)
    add_token(store, "gone", T0, "missing", last_checked=T0 + timedelta(hours=2), price_t=2 * pumpfun.LAUNCH_PRICE)
    (sold,) = pumpfun.paper(store)["closed"]
    assert sold["exit_price"] == pumpfun.LAUNCH_PRICE  # the bonding curve's floor


def test_a_24_hour_price_seen_late_sells_then_and_does_not_rewrite_the_buys_before(store, monkeypatch):
    """A token whose 24-hour price came some runs late frees its cash only then: a buy in between found no cash."""
    monkeypatch.setattr(pumpfun, "PAPER_START", 0.1)
    add_token(store, "a", T0, "done", price_24h=2.0, last_checked=T0 + timedelta(hours=24, minutes=20))
    add_token(store, "b", T0 + timedelta(hours=24), "done", price_24h=3.0,
              last_checked=T0 + timedelta(hours=48))
    p = pumpfun.paper(store)
    assert [c["mint"] for c in p["closed"]] == ["a"] and p["skipped"] == 1
    assert p["closed"][0]["closed_at"] == T0 + timedelta(hours=24, minutes=20)


def test_tokens_scored_in_the_same_run_are_bought_in_the_same_order_whatever_the_database(store, monkeypatch):
    """With cash for one of two tokens scored together, the replay must not depend on the row order."""
    monkeypatch.setattr(pumpfun, "PAPER_START", 0.1)
    results = []
    for order in (("aaa", "zzz"), ("zzz", "aaa")):
        with store.engine.begin() as conn:
            conn.execute(store.table("pf_tokens").delete())
        for mint in order:
            add_token(store, mint, T0, "done", price_24h={"aaa": 0.2, "zzz": 3.0}[mint])
        p = pumpfun.paper(store)
        results.append(([c["mint"] for c in p["closed"]], p["equity"]))
    assert results[0] == results[1] and results[0][0] == ["aaa"]


def test_account_value_is_recorded_and_thinned_for_the_chart(store):
    pumpfun.snapshot(store, T0)
    assert pumpfun.equity_history(store) == []  # nothing bought yet, nothing recorded
    add_token(store, "a", T0, "tracking", last_price=1.0)
    for minutes in range(0, 50, 5):
        pumpfun.snapshot(store, T0 + timedelta(minutes=minutes))
    history = pumpfun.equity_history(store, points=4)
    assert len(history) <= 5 and history[-1][0] == T0 + timedelta(minutes=45)
    assert history[0][1] == pytest.approx(10 - 0.1 + 0.1 * (1 - pumpfun.FEE) ** 2)


def test_new_columns_are_added_to_an_existing_table(db_url):
    from nordic_signals.store import Store
    with Store(db_url) as store, store.engine.begin() as conn:
        conn.exec_driver_sql('ALTER TABLE pf_tokens DROP COLUMN peak_6h')
    with Store(db_url) as store:
        from sqlalchemy import inspect
        assert "peak_6h" in {c["name"] for c in inspect(store.engine).get_columns("pf_tokens")}


def test_charts():
    from nordic_signals.web import charts

    assert charts.account_chart([(T0, 10.0)], 10.0) == ""
    svg = charts.account_chart([(T0, 10.0), (T0 + timedelta(hours=1), 9.5), (T0 + timedelta(hours=2), 10.4)], 10.0)
    assert 'class="line up"' in svg and "data-points" in svg and "10,400\u00a0SOL" in svg and 'class="ref"' in svg
    assert 'clip-path="url(#acct-down)"' in svg
    live = charts.account_chart([(T0, 10.0), (T0 + timedelta(hours=1), 9.5)], 10.0, live=True)
    tooltips = json.loads(html.unescape(re.search(r"data-points='([^']*)'", live).group(1)))
    assert tooltips[-1]["t"] == "nå · 9,500\u00a0SOL" and ">nå</text>" in live and 'class="dot down"' in live

    path = [(T0, -0.025), (T0 + timedelta(hours=1), 0.4), (T0 + timedelta(hours=2), -0.3)]
    card = charts.sparkline(path, opened=T0, until=T0 + timedelta(hours=24), key="abc")
    assert 'class="chart spark spark-card"' in card and 'id="card-abc-up"' in card and 'class="dot down"' in card
    assert "nå -30\u00a0%, høyeste +40\u00a0%, laveste -30\u00a0%" in card and "data-points" in card
    mini = charts.sparkline(path[:2], opened=T0, until=T0 + timedelta(hours=24), key="abc", size="mini", closed=True)
    assert "endte på +40\u00a0%" in mini and "data-points" not in mini and 'id="mini-abc-up"' in mini
    assert charts.sparkline([], opened=T0, until=T0 + timedelta(hours=24), key="x") == ""
    bars = charts.result_bars(pumpfun._bins([-1.0, -0.95, 0.0, 0.7]))
    assert [bars.count(f'class="bar {kind}"') for kind in ("neg", "mid", "pos")] == [1, 1, 1]
    assert "2 handler" in bars


def prices(store):
    p = store.table("pf_prices")
    return [dict(r) for r in store.query(select(p).order_by(p.c.at))]


def test_prices_of_tokens_that_passed_are_kept_for_a_week(server, store):
    test_tokens_are_scored_followed_and_labelled(server, store)
    rows = prices(store)
    assert {r["mint"] for r in rows} == {"good"}  # the others did not pass
    assert [r["price"] for r in rows] == [P, 1.2 * P, 1.5 * P, 1.3 * P]  # when scored and at each check

    run(server, store, T0 + timedelta(days=9))
    assert prices(store) == [] and tokens(store)["good"]["price_24h"] == 1.3 * P  # the checkpoints stay


def held_and_other(server, store):
    """Two tokens scored at T0 + 11 minutes: "held" passes and is bought, "other" (a fresh wallet) does not."""
    month_ago = int((T0 - timedelta(days=30)).timestamp())
    launches = Launches(server, [coin("held", "alice"), coin("other", "bob")])
    market = Market(server)
    market.launches = launches
    market.wallets = {"alice": [month_ago, month_ago + 3600], "bob": [int((T0 - timedelta(hours=2)).timestamp())]}
    market.prices = {"held": P, "other": P}
    run(server, store, T0)
    run(server, store, T0 + timedelta(minutes=11))
    return market


def quote(server, store, at):
    with server.client() as client:
        return PumpFunCollector(client, store).quote(at)


def test_quotes_move_the_open_positions_but_not_the_measurement(server, store):
    market = held_and_other(server, store)
    scored = T0 + timedelta(minutes=11)
    market.prices = {"held": 2 * P, "other": 5 * P}
    server.requests.clear()
    assert quote(server, store, scored + timedelta(minutes=1)) == 1
    assert [r.url.path.rsplit("/", 1)[-1] for r in server.requests] == ["held"]  # only what the portfolio holds
    assert quote(server, store, scored + timedelta(minutes=2)) == 0  # unchanged: nothing new to store
    market.prices["held"] = 3 * P
    assert quote(server, store, scored + timedelta(minutes=3)) == 1

    (position,) = pumpfun.paper(store)["open"]
    assert position["price"] == 3 * P and position["price_at"] == scored + timedelta(minutes=3)
    assert position["result"] == pytest.approx(3 * (1 - pumpfun.FEE) ** 2 - 1)
    row = tokens(store)["held"]  # the measurement keeps to the collector's own checks
    assert row["last_price"] == P and row["peak_after"] == P
    assert pumpfun._aware(row["last_checked_at"]) == scored


def test_position_histories(store):
    now = T0 + timedelta(hours=3)
    sold_at = T0 - timedelta(days=2)
    add_token(store, "open", T0, "tracking", last_price=1.5, last_checked=T0 + timedelta(hours=2))
    add_token(store, "won", sold_at, "done", price_24h=2.0)
    add_token(store, "old", T0 - timedelta(hours=10), "tracking", last_price=0.5,  # from before pf_prices
              last_checked=T0 - timedelta(hours=9))
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_prices").insert(), [
            *({"mint": "open", "at": T0 + timedelta(minutes=m), "price": 1 + m / 100} for m in range(1, 121)),
            *({"mint": "won", "at": sold_at + timedelta(hours=h), "price": 1 + h / 10} for h in range(1, 24))])

    p = pumpfun.paper(store)
    paths = pumpfun.histories(store, [*p["open"], *p["closed"]], now, slices=10)

    kept = (1 - pumpfun.FEE) ** 2
    opened = paths["open"]
    assert opened[0] == (T0, pytest.approx(kept - 1))  # just bought: down by the fees
    assert opened[-1] == (now, pytest.approx(2.2 * kept - 1))  # the latest price, until now
    assert len(opened) <= 2 * 10 + 2 and max(v for _, v in opened) == pytest.approx(2.2 * kept - 1)
    assert paths["won"][-1] == (sold_at + timedelta(hours=24), pytest.approx(2.0 * kept - 1))
    assert [t for t, _ in paths["old"]] == [T0 - timedelta(hours=10), T0 - timedelta(hours=9), now]


def test_the_stamp_changes_with_runs_and_quotes(store):
    first, updated = pumpfun.freshness(store)
    assert updated is None
    run_id = store.start_run("pumpfun")
    started, _ = pumpfun.freshness(store)
    store.finish_run(run_id, ok=True, summary={})
    finished, updated = pumpfun.freshness(store)
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_prices").insert().values(mint="a", at=updated + timedelta(minutes=1), price=1.0))
    quoted, latest = pumpfun.freshness(store)
    assert len({first, started, finished, quoted}) == 4 and latest == updated + timedelta(minutes=1)


def measured_tokens(store, n=80):
    """``n`` tokens measured at 24 hours: the 30 with the lowest market value collapsed, the rest rose 50 %."""
    rows = [dict(mint=f"t{i:03}", creator="c", created_at=T0, discovered_at=T0, sampled=True, status="done",
                 scored_at=T0, screen_version=pumpfun.SCREEN_VERSION, active=True, complete=True, passed=i % 2 == 0,
                 warnings=[], features={"market_cap_usd": 1000 + i * 100, "trades_5m": 5}, price_t=1.0,
                 price_1h=1.0, price_6h=1.0, price_24h=0.05 if i < 30 else 1.5, peak_1h=1.0, peak_6h=1.0,
                 peak_after=1.0 if i < 30 else 2.0, misses=0) for i in range(n)]
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_tokens").insert(), rows)


def test_patterns_split_each_feature_into_quarters(store):
    assert pumpfun.patterns(store) == {"label": None, "populations": {}}
    measured_tokens(store)

    found = pumpfun.patterns(store)

    assert found["label"] == "24 timer"
    every = found["populations"]["all"]
    assert every["n"] == 80 and every["collapse_rate"] == pytest.approx(30 / 80)
    market = every["features"][0]  # the feature whose quarters differ most comes first
    assert market["key"] == "market_cap_usd" and market["spread"] == 1.0
    assert [q["n"] for q in market["quarters"]] == [20, 20, 20, 20]
    assert [q["collapse_rate"] for q in market["quarters"]] == [1.0, 0.5, 0.0, 0.0]
    assert market["quarters"][3]["median_return"] == pytest.approx(1.5 * (1 - pumpfun.FEE) ** 2 - 1)
    same = next(f for f in every["features"] if f["key"] == "trades_5m")  # every token had 5 trades
    assert same["spread"] is None and [q["collapse_rate"] for q in same["quarters"]][:3] == [None] * 3
    missing = next(f for f in every["features"] if f["key"] == "top10_share")
    assert missing["n"] == 0 and missing["quarters"] == [] and every["features"][-1]["spread"] is None
    assert found["populations"]["passed"]["n"] == 40


def page_client(db_url, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.delenv("APP_PASSWORD", raising=False)
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_ID", raising=False)
    monkeypatch.setenv("SCHEDULER", "off")
    return TestClient(web.create_app(db_url))


def test_the_log_downloads(server, store, db_url, monkeypatch):
    test_tokens_are_scored_followed_and_labelled(server, store)
    with page_client(db_url, monkeypatch) as client:
        spreadsheet = client.get("/pumpfun/export.csv")
        everything = client.get("/pumpfun/export.json")

    assert re.fullmatch(r'attachment; filename="pumpfun-logg-\d{4}-\d\d-\d\d-\d{4}\.csv"',
                        spreadsheet.headers["content-disposition"])
    assert spreadsheet.text.startswith("﻿Token (adresse);Navn;")
    header, *rows = csv.reader(io.StringIO(spreadsheet.text.lstrip("﻿")), delimiter=";")
    assert len(rows) == 3  # every sampled token
    good = dict(zip(header, next(r for r in rows if r[0] == "good"), strict=True))
    assert good["Bestod filteret"] == "ja" and good["Kollapset etter 24 t"] == "nei"
    assert good["Markedsverdi ved vurdering (SOL)"] == "50,000"  # a price of 5e-8 SOL times a billion tokens
    assert good["Avkastning etter 24 t (%)"] == f"{(1.3 * (1 - pumpfun.FEE) ** 2 - 1) * 100:.2f}".replace(".", ",")
    assert good["Fiktiv handel"] == "kjøpt og solgt" and good["Lansert (norsk tid)"] == "2026-10-02 13:59:00"
    dumpy = dict(zip(header, next(r for r in rows if r[0] == "dumpy"), strict=True))
    assert dumpy["Varseltegn"].startswith("Utstederen har lansert") and dumpy["Fiktiv handel"] == ""

    data = everything.json()
    assert list(data) == ["meta", "tokens", "trades", "equity", "price_history"]
    assert [t["mint"] for t in data["tokens"]] == ["dumpy2", "dumpy", "good"]  # oldest first
    token = data["tokens"][2]
    assert token["paper"] == "sold" and token["collapsed_24h"] is False and token["features"]["trades_5m"] == 4
    assert token["return_24h"] == pytest.approx(1.3 * (1 - pumpfun.FEE) ** 2 - 1)
    assert list(data["trades"]) == ["take_profit", "hold", "trailing"]
    (sold,) = data["trades"]["take_profit"]  # it never reached +100 %, so it was sold after 24 hours
    assert sold["mint"] == "good" and sold["sell_price"] == 1.3 * P and sold["profit"] is False
    assert len(data["equity"]) == 4 and len(data["price_history"]) == 4
    assert data["meta"]["screen_version"] == pumpfun.SCREEN_VERSION


def test_the_live_page(server, store, db_url, monkeypatch):
    market = held_and_other(server, store)
    with page_client(db_url, monkeypatch) as client:
        page = client.get("/pumpfun").text
        stamp = client.get("/pumpfun/version").json()["v"]
        market.prices["held"] = 2 * P
        quote(server, store, T0 + timedelta(minutes=12))
        moved = client.get("/pumpfun/version").json()["v"]
        six_hours = client.get("/pumpfun?periode=6t").text
        unknown = client.get("/pumpfun?periode=1y").text
        assets = [client.get(path) for path in ("/static/live.js", "/static/pumpfun-hero.webp")]

    assert 'class="degen"' in page and 'data-live-page data-version="' in page and "/static/live.js" in page
    assert '<nav class="crumbs"' in page and 'href="/krypto" class="active"' in page  # under Krypto, no tab of its own
    assert page.count('class="chart spark spark-card"') == 1 and "$HELD" in page and 'id="pf-tape"' in page
    assert page.count("data-live") >= 8 and "Mønstre i galskapen" in page and "/pumpfun/export.json" in page
    assert moved != stamp
    assert 'data-periode="6t" class="on"' in six_hours and 'data-periode="24t" class="on"' in unknown
    assert [a.status_code for a in assets] == [200, 200] and assets[1].headers["content-type"] == "image/webp"


def test_the_cliff_is_recorded_once_by_follows_and_quotes(server, store):
    market = held_and_other(server, store)  # "held" passed at T0 + 11 minutes, at P
    scored = T0 + timedelta(minutes=11)
    market.prices = {"held": 0.6 * P, "other": 0.4 * P}
    run(server, store, scored + timedelta(minutes=5))
    rows = tokens(store)
    assert rows["held"]["cliff_at"] is None  # down 40 %: not yet halved
    assert pumpfun._aware(rows["other"]["cliff_at"]) == scored + timedelta(minutes=5)  # every measured token
    assert rows["other"]["cliff_price"] == 0.4 * P

    market.prices["held"] = 0.45 * P
    quote(server, store, scored + timedelta(minutes=7))  # the quotes catch it between runs
    market.prices["held"] = 0.1 * P
    run(server, store, scored + timedelta(minutes=10))
    held = tokens(store)["held"]
    assert pumpfun._aware(held["cliff_at"]) == scored + timedelta(minutes=7) and held["cliff_price"] == 0.45 * P


def test_exit_prices_are_found_in_the_price_history_of_older_positions(server, store):
    add_token(store, "fell", T0, "tracking", last_price=0.3, low_after=0.3)
    add_token(store, "fine", T0, "tracking", last_price=0.9, low_after=0.8)
    add_token(store, "rose", T0, "tracking", last_price=1.8)  # its rise was seen only by the quotes
    add_token(store, "late", T0 - timedelta(hours=25), "done", price_24h=1.0)  # got there after its 24 hours
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_prices").insert(), [
            *({"mint": "fell", "at": T0 + timedelta(minutes=m), "price": price}
              for m, price in ((5, 0.8), (20, 0.45), (40, 0.3))),
            *({"mint": "rose", "at": T0 + timedelta(minutes=m), "price": price}
              for m, price in ((5, 1.5), (15, 2.2), (30, 3.0), (50, 1.8))),
            {"mint": "late", "at": T0 - timedelta(minutes=30), "price": 2.5}])
    with server.client() as client:
        PumpFunCollector(client, store)._backfill_exits(T0 + timedelta(hours=1))
    rows = tokens(store)
    assert pumpfun._aware(rows["fell"]["cliff_at"]) == T0 + timedelta(minutes=20) and rows["fell"]["cliff_price"] == 0.45
    assert rows["fine"]["cliff_at"] is None and rows["fell"]["profit_at"] is None
    assert pumpfun._aware(rows["rose"]["profit_at"]) == T0 + timedelta(minutes=15) and rows["rose"]["profit_price"] == 2.2
    assert rows["late"]["profit_at"] is None


def test_the_trailing_account_sells_at_the_price_seen_and_buys_again(store, monkeypatch):
    monkeypatch.setattr(pumpfun, "PAPER_START", 0.26)  # two positions, and a little cash left over
    add_token(store, "a", T0, "tracking", last_price=1.5, profit_at=T0 + timedelta(minutes=20), profit_price=2.5,
              trail_peak=6.0, trail_at=T0 + timedelta(minutes=40), trail_price=4.2)
    add_token(store, "b", T0 + timedelta(minutes=10), "tracking", last_price=1.0)
    add_token(store, "c", T0 + timedelta(hours=1), "tracking", last_price=1.2)

    trailing, main, hold = pumpfun.paper(store, trail=True), pumpfun.paper(store, take_profit=True), pumpfun.paper(store)

    kept = (1 - pumpfun.FEE) ** 2
    (sold,) = trailing["closed"]
    assert sold["mint"] == "a" and sold["trail"] and not sold["profit"]
    assert sold["exit_price"] == 4.2 and sold["result"] == pytest.approx(4.2 * kept - 1)  # the price seen, not the top
    assert sorted(o["mint"] for o in trailing["open"]) == ["b", "c"]  # the sale paid for "c"
    assert trailing["trail_sales"] == 1 and trailing["trail_result"] == pytest.approx(4.2 * kept - 1)
    assert trailing["trail_level"] == pumpfun.TRAIL and trailing["profit_sales"] == 0
    (taken,) = main["closed"]  # the main account sold the same position at the line, 20 minutes in
    assert taken["mint"] == "a" and taken["result"] == 1.0 and main["trail_sales"] == 0
    assert sorted(o["mint"] for o in hold["open"]) == ["a", "b"] and hold["skipped"] == 1  # the yardstick holds on
    assert trailing["equity"] > main["equity"] > hold["equity"]


def test_the_trailing_sale_is_found_in_the_price_history(server, store):
    add_token(store, "ran", T0, "tracking", last_price=1.0)  # past the line, a new top, then a quarter down
    add_token(store, "short", T0, "tracking", last_price=1.0)  # a quarter down from a top below the line
    add_token(store, "late", T0 - timedelta(hours=30), "done", price_24h=1.0)  # it fell after its 24 hours
    add_token(store, "climbing", T0, "tracking", last_price=3.0)
    add_token(store, "stopped", T0, "tracking", passed=False, last_price=3.0)  # no price history: not bought
    with store.engine.begin() as conn:
        conn.execute(store.table("pf_prices").insert(), [
            *({"mint": "ran", "at": T0 + timedelta(minutes=m), "price": price}
              for m, price in ((0, 1.0), (5, 1.5), (10, 2.5), (20, 4.0), (25, 3.1), (30, 2.9), (40, 1.0))),
            *({"mint": "short", "at": T0 + timedelta(minutes=m), "price": price} for m, price in ((5, 1.9), (10, 1.2))),
            *({"mint": "late", "at": T0 - timedelta(hours=30) + timedelta(minutes=m), "price": price}
              for m, price in ((30, 3.0), (25 * 60, 1.0))),
            *({"mint": "climbing", "at": T0 + timedelta(minutes=m), "price": price} for m, price in ((5, 2.5), (10, 3.0))),
        ])

    def trail(at):
        with server.client() as client:
            PumpFunCollector(client, store)._trail_exits(at)
        return tokens(store)

    rows = trail(T0 + timedelta(hours=1))
    ran = rows["ran"]
    assert pumpfun._aware(ran["trail_at"]) == T0 + timedelta(minutes=30)  # 3.1 is not yet a quarter below 4.0
    assert ran["trail_price"] == 2.9 and ran["trail_peak"] == 4.0
    assert rows["short"]["trail_at"] is None and rows["short"]["trail_peak"] == 1.9
    assert rows["late"]["trail_at"] is None and rows["late"]["trail_peak"] == 3.0  # once, although older
    assert rows["climbing"]["trail_at"] is None and rows["climbing"]["trail_peak"] == 3.0
    assert rows["stopped"]["trail_peak"] is None

    with store.engine.begin() as conn:  # the climber turns, and a price turns up for the old token's day
        conn.execute(store.table("pf_prices").insert(), [
            {"mint": "climbing", "at": T0 + timedelta(hours=2), "price": 2.2},
            {"mint": "late", "at": T0 - timedelta(hours=29), "price": 0.5}])
    rows = trail(T0 + timedelta(hours=2, minutes=5))
    assert pumpfun._aware(rows["climbing"]["trail_at"]) == T0 + timedelta(hours=2)
    assert rows["climbing"]["trail_price"] == 2.2
    assert rows["late"]["trail_at"] is None  # past its 24 hours and an hour more, it is not worked out again
    assert rows["ran"] == ran


def test_the_main_account_takes_profit_at_the_line(store, monkeypatch):
    monkeypatch.setattr(pumpfun, "PAPER_START", 0.26)  # two positions, and a little cash left over
    add_token(store, "a", T0, "tracking", last_price=1.5, profit_at=T0 + timedelta(minutes=20), profit_price=5.0)
    add_token(store, "b", T0 + timedelta(minutes=10), "tracking", last_price=1.0)
    add_token(store, "c", T0 + timedelta(hours=1), "tracking", last_price=1.2)

    main, hold = pumpfun.paper(store, take_profit=True), pumpfun.paper(store)

    (sold,) = main["closed"]
    assert sold["mint"] == "a" and sold["profit"] and not sold["trail"]
    assert sold["result"] == 1.0  # exactly +100 %: the 5.0 it jumped to between two looks is not credited
    assert sold["exit_price"] == pytest.approx(pumpfun.PROFIT_LINE) and sold["proceeds"] == pytest.approx(0.2)
    assert sorted(o["mint"] for o in main["open"]) == ["b", "c"]  # the sale paid for "c"
    assert main["profit_sales"] == 1 and main["profit_minutes"] == 20 and main["equity"] > hold["equity"]
    assert sorted(o["mint"] for o in hold["open"]) == ["a", "b"] and hold["skipped"] == 1  # the yardstick holds on
    assert list(pumpfun.accounts(store)) == ["take_profit", "hold", "trailing"]


def test_the_take_profit_line_is_recorded_by_follows_and_quotes(server, store, db_url, monkeypatch):
    market = held_and_other(server, store)  # "held" passed at T0 + 11 minutes, at P
    scored = T0 + timedelta(minutes=11)
    market.prices["held"] = 2 * P  # doubled, but not yet worth twice its cost after fees
    quote(server, store, scored + timedelta(minutes=1))
    assert tokens(store)["held"]["profit_at"] is None
    market.prices["held"] = 2.1 * P
    quote(server, store, scored + timedelta(minutes=2))
    market.prices = {"held": 3 * P, "other": 2.5 * P}
    run(server, store, scored + timedelta(minutes=5))

    rows = tokens(store)
    assert pumpfun._aware(rows["held"]["profit_at"]) == scored + timedelta(minutes=2)  # the first time only
    assert rows["held"]["profit_price"] == 2.1 * P
    assert rows["other"]["profit_price"] == 2.5 * P  # every measured token, as for the stup line
    (sold,) = pumpfun.paper(store, take_profit=True)["closed"]
    assert sold["mint"] == "held" and sold["result"] == 1.0
    with page_client(db_url, monkeypatch) as client:
        page = client.get("/pumpfun").text
    assert "gevinst sikret" in page and "1 solgt ved +100" in page and "💎 Holdt i 24 timer" in page
    assert "Ingen bags akkurat nå" in page  # the main account sold its only position


def test_hype_is_recorded_when_scored(server, store):
    Launches(server, [
        coin("loud", "a", twitter="https://x.com/loud", telegram="https://t.me/loud"), coin("calm", "b")])
    market = Market(server)
    market.wallets = {"a": OLD_WALLET, "b": OLD_WALLET}
    market.prices = {"loud": P, "calm": P}
    market.profiles, market.boosts = {"loud"}, {"loud": 10}
    run(server, store, T0)
    run(server, store, T0 + timedelta(minutes=11))
    loud, calm = (tokens(store)[m]["features"] for m in ("loud", "calm"))
    assert (loud["links"], loud["dex_profile"], loud["boosts"]) == (2, True, 10)
    assert (calm["links"], calm["dex_profile"], calm["boosts"]) == (0, False, 0)


def test_hype_groups_in_the_patterns(store):
    measured_tokens(store)  # no launch links, and scored before DexScreener promotion was recorded
    every = pumpfun.patterns(store)["populations"]["all"]
    links, profile, boosts = every["hype"]
    assert [(g["label"], g["n"]) for g in links["groups"]] == [("Ingen", 80), ("1", 0), ("2–3", 0)]
    assert links["groups"][0]["collapse_rate"] == pytest.approx(30 / 80) and links["groups"][1]["collapse_rate"] is None
    assert [g["n"] for g in profile["groups"]] == [0, 0] and [g["n"] for g in boosts["groups"]] == [0, 0]


def test_the_page_compares_the_trailing_account(server, store, db_url, monkeypatch):
    market = held_and_other(server, store)  # "held" passed at T0 + 11 minutes, at P
    scored = T0 + timedelta(minutes=11)
    for minutes, price in ((1, 3 * P), (2, 4 * P), (3, 2.9 * P)):  # the quotes see it run and turn
        market.prices["held"] = price
        quote(server, store, scored + timedelta(minutes=minutes))
    run(server, store, scored + timedelta(minutes=5))  # the run works the trailing sale out

    held = tokens(store)["held"]
    assert pumpfun._aware(held["trail_at"]) == scored + timedelta(minutes=3) and held["trail_price"] == 2.9 * P
    assert held["trail_peak"] == 4 * P and pumpfun._aware(held["profit_at"]) == scored + timedelta(minutes=1)
    with page_client(db_url, monkeypatch) as client:
        page = client.get("/pumpfun").text
    assert "🎢 Følger toppen" in page and "1 solgt 25&nbsp;% under toppen" in page and "stup" not in page
    assert f"typisk på&nbsp;+{round((2.9 * (1 - pumpfun.FEE) ** 2 - 1) * 100)}\u00a0%" in page


def test_the_small_analysis_log(server, store, db_url, monkeypatch):
    kept = (1 - pumpfun.FEE) ** 2
    test_tokens_are_scored_followed_and_labelled(server, store)
    after = pumpfun.NEW_POOLS_FROM + timedelta(days=30)
    with store.engine.begin() as conn:  # dead tokens, scored but never measured: one from the old list, one since
        for mint, created in (("dead", T0), ("dead2", after)):
            conn.execute(store.table("pf_tokens").insert().values(
                mint=mint, creator="c", created_at=created, discovered_at=created, sampled=True, status="scored",
                scored_at=created, screen_version=pumpfun.SCREEN_VERSION, active=False, complete=True, passed=False,
                price_t=1.0, misses=0))
    with page_client(db_url, monkeypatch) as client:
        small = client.get("/pumpfun/export-analyse.json")
        full = client.get("/pumpfun/export.json")

    assert re.fullmatch(r'attachment; filename="pumpfun-analyse-\d{4}-\d\d-\d\d-\d{4}\.json"',
                        small.headers["content-disposition"])
    data = small.json()
    assert list(data) == ["meta", "funnel", "tokens", "trades", "equity", "price_paths"]
    assert [t["mint"] for t in data["tokens"]] == ["dumpy2", "dumpy", "good"]  # measured only, oldest first
    assert all("launch" not in t and t["links"] == 0 for t in data["tokens"])
    # How each was discovered, and whether it is a Mayhem launch (unknown for the old list's launches).
    assert all(t["discovered_via"] == "geckoterminal" and t["mayhem"] is False for t in data["tokens"])
    assert pumpfun_page._compact({"launch": {"twitter": "x"}})["mayhem"] is None  # the old list's
    assert pumpfun_page._compact({"launch": {"discovered_via": "coingecko", "mayhem": {"state": "active"}}})[
        "mayhem"] is True
    dead = [f for f in data["funnel"] if f["status"] == "scored"]
    assert dead == [{"screen_version": pumpfun.SCREEN_VERSION, "discovery": discovery, "status": "scored",
                     "active": False, "complete": True, "passed": False, "tokens": 1}
                    for discovery in ("new_pools", "old_list")]  # before and after pump.fun's own list closed
    assert sum(f["tokens"] for f in data["funnel"]) == 5
    assert list(data["trades"]) == ["take_profit", "hold", "trailing"]
    assert [t["mint"] for t in data["trades"]["hold"]] == ["good"] and data["trades"]["trailing"][0]["trail"] is False
    hours = [round(seconds / 3600) for seconds, _ in data["price_paths"]["good"]]
    assert list(data["price_paths"]) == ["good"] and hours == [0, 1, 6, 24]  # [seconds after scoring, price]
    assert data["price_paths"]["good"][-1][1] == 1.3 * P
    good = data["tokens"][2]
    assert good["paper_take_profit"] == "sold" and good["paper_take_profit_result"] == pytest.approx(1.3 * kept - 1)
    assert data["meta"]["paper"]["take_profit"] == 1.0
    assert len(small.content) < len(full.content)
