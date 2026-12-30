"""Collectors end to end against a fake server serving recorded responses."""

from datetime import date, datetime, timedelta, timezone

import httpx
import pytest
from conftest import FI_AGGREGATE_ROWS, FI_POSITION_ROWS, fixture_bytes, fixture_json, make_ods
from sqlalchemy import select

from nordic_signals import cli
from nordic_signals.collectors import COLLECTORS, fi_insider, yahoo
from nordic_signals.http import FetchError, FetchedResponse
from nordic_signals.store import Store

NEWSWEB = "https://api3.oslo.oslobors.no/v1/newsreader"
FI_SHORT = "https://www.fi.se/BlankningsRegister"
SSR = "https://ssr.finanstilsynet.no/api/v2/instruments"
STOCKLIST = "https://www.nordnet.no/api/2/instrument_search/query/stocklist"
MFN_FEED = "https://feed.mfn.se/v1/feed/f9cedcd2-6006-4325-bb43-6ffb51e93b6b.json"
CHART = "https://query1.finance.yahoo.com/v8/finance/chart"


def run(source, server, store, **options):
    with server.client() as client:
        return COLLECTORS[source](client, store).run(**options)


def add_newsweb_routes(server, *, overflow_on_unfiltered=False):
    listing = fixture_json("newsweb_list.json")

    def list_handler(request):
        if overflow_on_unfiltered and "category" not in request.url.params:
            first_only = listing["data"]["messages"][:1]
            return httpx.Response(200, json={"data": {"messages": first_only, "overflow": True}})
        category = request.url.params.get("category")
        messages = [m for m in listing["data"]["messages"]
                    if category is None or m["category"][0]["id"] == int(category)]
        return httpx.Response(200, json={"data": {"messages": messages, "overflow": False}})

    def message_handler(request):
        payload = fixture_json("newsweb_message.json")
        payload["data"]["message"]["messageId"] = int(request.url.params["messageId"])
        return httpx.Response(200, json=payload)

    server.add("POST", f"{NEWSWEB}/categories", httpx.Response(200, json=fixture_json("newsweb_categories.json")))
    server.add("GET", f"{NEWSWEB}/list", list_handler)
    server.add("GET", f"{NEWSWEB}/message", message_handler)
    server.add("GET", f"{NEWSWEB}/attachment", httpx.Response(200, content=b"%PDF-1.4 fake"))


def test_newsweb_fetches_details_only_for_key_categories(server, store):
    add_newsweb_routes(server)

    summary = run("newsweb", server, store, start=date(2026, 10, 1), end=date(2026, 10, 1), attachments=True)

    paths = [(r.method, r.url.path.rsplit("/", 1)[-1]) for r in server.requests]
    assert paths.count(("GET", "list")) == 1
    # insider trade (1102) and flagging (1006) get full text; the press release (1104) does not
    detailed = sorted(int(r.url.params["messageId"]) for r in server.requests if r.url.path.endswith("/message"))
    assert detailed == [683454, 683462]
    assert paths.count(("GET", "attachment")) == 2
    assert summary.tables["newsweb_messages"].inserted == 3
    assert store.table_counts()["newsweb_attachments"] == 2

    # A second run re-lists the day but does not re-fetch stored bodies.
    server.requests.clear()
    run("newsweb", server, store, start=date(2026, 10, 1), end=date(2026, 10, 1))
    assert not [r for r in server.requests if r.url.path.endswith("/message")]


def test_newsweb_splits_an_overflowing_day_by_category(server, store):
    add_newsweb_routes(server, overflow_on_unfiltered=True)

    run("newsweb", server, store, start=date(2026, 10, 1), end=date(2026, 10, 1))

    per_category = [r for r in server.requests if r.url.path.endswith("/list") and "category" in r.url.params]
    assert len(per_category) == 25
    assert store.table_counts()["newsweb_messages"] == 3


def test_fi_insider_halves_windows_that_hit_the_row_cap(server, store, monkeypatch):
    monkeypatch.setattr(fi_insider, "ROW_CAP", 3)
    full = fixture_bytes("fi_insider.csv")  # header + 3 rows: "full" at a cap of 3
    header_only = full.decode("utf-16-le").splitlines()[0].encode("utf-16-le")
    windows = []

    def handler(request):
        start, end = request.url.params["Publiceringsdatum.From"], request.url.params["Publiceringsdatum.To"]
        windows.append((start, end))
        return httpx.Response(200, content=full if start != end else header_only)

    server.add("GET", fi_insider.EXPORT_URL, handler)
    summary = run("fi-insider", server, store, start=date(2026, 9, 28), end=date(2026, 10, 1))

    assert windows == [
        ("2026-09-28", "2026-10-01"),
        ("2026-09-28", "2026-09-29"), ("2026-09-28", "2026-09-28"), ("2026-09-29", "2026-09-29"),
        ("2026-09-30", "2026-10-01"), ("2026-09-30", "2026-09-30"), ("2026-10-01", "2026-10-01"),
    ]
    assert summary.warnings == []


def test_fi_short_reads_both_files(server, store):
    server.add("GET", f"{FI_SHORT}/GetAktuellFile", httpx.Response(200, content=make_ods(FI_POSITION_ROWS)))
    server.add("GET", f"{FI_SHORT}/GetBlankningsregisterAggregat",
               httpx.Response(200, content=make_ods(FI_AGGREGATE_ROWS)))

    summary = run("fi-short", server, store)

    assert summary.tables["se_short_positions"].inserted == 2
    assert summary.tables["se_short_aggregate"].inserted == 2


def test_fi_short_asks_again_when_a_file_answers_404(server, store):
    answers = iter([404, 404, 200])

    def flaky(request):
        status = next(answers)
        return httpx.Response(status, content=make_ods(FI_POSITION_ROWS) if status == 200 else b"Not Found")

    server.add("GET", f"{FI_SHORT}/GetAktuellFile", flaky)
    server.add("GET", f"{FI_SHORT}/GetBlankningsregisterAggregat",
               httpx.Response(200, content=make_ods(FI_AGGREGATE_ROWS)))

    summary = run("fi-short", server, store)

    assert summary.tables["se_short_positions"].inserted == 2
    assert summary.fetches == 2  # failed attempts are not recorded as fetches


def test_fi_short_gives_up_after_eight_404s_and_does_not_retry_other_errors(server, store):
    calls = []

    def missing(request):
        calls.append(request.url.path)
        return httpx.Response(404, content=b"Not Found")

    server.add("GET", f"{FI_SHORT}/GetAktuellFile", missing)
    with pytest.raises(FetchError, match="404"):
        run("fi-short", server, store)
    assert len(calls) == 8

    forbidden = []
    server.add("GET", f"{FI_SHORT}/GetAktuellFile", lambda request: forbidden.append(1) or httpx.Response(403))
    with pytest.raises(FetchError, match="403"):
        run("fi-short", server, store)
    assert len(forbidden) == 1


def test_nordnet_pages_through_each_country(server, store):
    page = fixture_json("nordnet_stocklist.json")
    offsets = []

    def handler(request):
        assert request.headers["client-id"] == "NEXT"
        offsets.append((request.url.params["apply_filters"], int(request.url.params["offset"])))
        offset = int(request.url.params["offset"])
        results = page["results"][offset:offset + 1]
        return httpx.Response(200, json={"total_hits": 2, "rows": len(results), "results": results})

    server.add("GET", STOCKLIST, handler)
    run("nordnet", server, store, countries=["NO"], page_size=1)

    assert offsets == [("exchange_country=NO", 0), ("exchange_country=NO", 1)]
    assert store.table_counts()["instruments"] == 2
    assert store.table_counts()["nordnet_observations"] == 2


def test_nordnet_fails_when_a_page_comes_back_empty_partway(server, store):
    """A list cut short must fail the run, so the nightly set is tried again before the account decides."""
    page = fixture_json("nordnet_stocklist.json")

    def handler(request):
        offset = int(request.url.params["offset"])
        results = page["results"][:1] if offset == 0 else []
        return httpx.Response(200, json={"total_hits": 2, "rows": len(results), "results": results})

    server.add("GET", STOCKLIST, handler)
    with pytest.raises(RuntimeError, match="tom side ved 1 av 2"):
        run("nordnet", server, store, countries=["NO"], page_size=1)


def test_mfn_resolves_slugs_once_and_caches_misses(server, store):
    page = fixture_bytes("mfn_company_page.html")
    server.add("GET", "https://mfn.se/all/a/nibe-industrier", httpx.Response(200, content=page))
    feed = fixture_json("mfn_feed.json")
    feed["next_url"] = None
    server.add("GET", MFN_FEED, httpx.Response(200, json=feed))

    summary = run("mfn", server, store, slugs=["nibe-industrier", "no-such-company"])

    assert summary.tables["mfn_items"].inserted == 2
    assert summary.warnings == ["no MFN company page found for slug 'no-such-company'"]

    server.requests.clear()
    run("mfn", server, store, slugs=["nibe-industrier", "no-such-company"])
    assert [r.url.host for r in server.requests] == ["feed.mfn.se"]  # both slugs answered from the cache


SEARCH = "https://query2.finance.yahoo.com/v1/finance/search"


def test_sectors_from_yahoos_search_once_a_month(server, store):
    answers = {
        "FRO.OL": {"quotes": [{"symbol": "FRO", "sector": "Energy"},  # the US listing comes first
                              {"symbol": "FRO.OL", "sector": "Energy", "industry": "Oil & Gas Midstream"}]},
        "OET.OL": {"quotes": [{"symbol": "OET.OL", "sector": "Industrials", "industry": "Marine Shipping"}]},
        "GONE.OL": {"quotes": []},
    }
    server.add("GET", SEARCH, lambda request: httpx.Response(200, json=answers[request.url.params["q"]]))
    now = datetime(2026, 10, 9, 22, tzinfo=timezone.utc)

    summary = run("yahoo-sektor", server, store, symbols=["FRO.OL", "OET.OL", "GONE.OL"], limit=2, now=now)

    rows = {r["symbol"]: (r["sector"], r["industry"]) for r in store.query(store.table("sectors").select())}
    assert rows == {"FRO.OL": ("Energy", "Oil & Gas Midstream"), "OET.OL": ("Industrials", "Marine Shipping")}
    assert summary.fetches == 2  # the limit
    run("yahoo-sektor", server, store, symbols=["FRO.OL", "OET.OL", "GONE.OL"], now=now)
    rows = {r["symbol"]: r["sector"] for r in store.query(store.table("sectors").select())}
    assert rows == {"FRO.OL": "Energy", "OET.OL": "Industrials", "GONE.OL": None}  # looked up once: not listed


def test_a_search_miss_keeps_a_known_sector_and_waits_a_month(server, store):
    """A lookup that finds no sector (HTTP 404, or an answer that lists the share without one) must not blank the
    sector the share had: a blank lifts the advisor's cap on one sector for it."""
    answers = {"EQNR.OL": {"quotes": [{"symbol": "EQNR.OL", "sector": "Energy", "industry": "Oil & Gas Integrated"}]},
               "OET.OL": {"quotes": [{"symbol": "OET.OL", "sector": "Industrials", "industry": "Marine Shipping"}]},
               "NEW.OL": {"quotes": []}}
    server.add("GET", SEARCH, lambda request: httpx.Response(200, json=answers[request.url.params["q"]])
               if request.url.params["q"] in answers else httpx.Response(404))
    symbols = ["EQNR.OL", "OET.OL", "NEW.OL"]
    run("yahoo-sektor", server, store, symbols=symbols[:2])
    sectors = store.table("sectors")
    with store.engine.begin() as conn:  # a month and a day later: due again
        conn.execute(sectors.update().values(last_seen_at=datetime.now(timezone.utc) - timedelta(days=31)))
    del answers["EQNR.OL"]  # Yahoo's search answers 404
    answers["OET.OL"] = {"quotes": [{"symbol": "OET.OL"}]}  # listed, without a sector

    summary = run("yahoo-sektor", server, store, symbols=symbols)

    rows = {r["symbol"]: (r["sector"], r["industry"]) for r in store.query(sectors.select())}
    assert rows == {"EQNR.OL": ("Energy", "Oil & Gas Integrated"), "OET.OL": ("Industrials", "Marine Shipping"),
                    "NEW.OL": (None, None)}
    assert summary.warnings == ["EQNR.OL: ikke i Yahoos søk, beholder sektoren Energy",
                                "OET.OL: uten sektor i Yahoos søk, beholder sektoren Industrials",
                                "NEW.OL: ikke i Yahoos søk"]
    assert run("yahoo-sektor", server, store, symbols=symbols).fetches == 0  # looked up: tried again in 30 days


def test_yahoo_warns_on_bad_symbol_and_continues(server, store):
    server.add("GET", f"{CHART}/MOWI.OL", httpx.Response(200, json=fixture_json("yahoo_chart.json")))
    server.add("GET", f"{CHART}/NOPE.OL",
               httpx.Response(200, json={"chart": {"result": None, "error": {"code": "Not Found"}}}))

    server.add("GET", f"{CHART}/GONE.OL", httpx.Response(404, json={"chart": {"result": None}}))

    summary = run("yahoo", server, store, symbols=["NOPE.OL", "GONE.OL", "MOWI.OL"])

    assert summary.tables["price_bars"].inserted == 2
    assert [w.split(":")[0] for w in summary.warnings] == ["NOPE.OL", "GONE.OL"]  # a 404 does not stop the run



def test_yahoo_fetches_a_longer_range_for_the_symbols_given_one(server, store):
    """The nightly prices fill a short history: a year for some symbols, still one request each."""
    for symbol in ("MOWI.OL", "EQNR.OL"):
        server.add("GET", f"{CHART}/{symbol}", httpx.Response(200, json=fixture_json("yahoo_chart.json")))

    summary = run("yahoo", server, store, symbols=["MOWI.OL", "EQNR.OL"], range_="5d", ranges={"EQNR.OL": "1y"})

    assert [(r.url.path.rsplit("/", 1)[-1], r.url.params["range"]) for r in server.requests] == [
        ("MOWI.OL", "5d"), ("EQNR.OL", "1y")]
    assert summary.fetches == 2

def chart(symbol, closes, splits=()):
    """A daily chart answer: ``closes`` per timestamp, and split events as (timestamp, numerator, denominator)."""
    stamps = sorted(closes)
    return {"chart": {"error": None, "result": [{
        "meta": {"symbol": symbol, "currency": "NOK", "dataGranularity": "1d"},
        "timestamp": stamps,
        "events": {"splits": {str(ts): {"date": ts, "numerator": num, "denominator": den,
                                        "splitRatio": f"{num}:{den}"} for ts, num, den in splits}},
        "indicators": {"quote": [{"open": [closes[t] for t in stamps], "close": [closes[t] for t in stamps],
                                  "high": [None] * len(stamps), "low": [None] * len(stamps),
                                  "volume": [1000] * len(stamps)}],
                       "adjclose": [{"adjclose": [closes[t] for t in stamps]}]}}]}}


def test_a_new_split_fetches_the_shares_history_again_on_its_new_basis(server, store):
    """Yahoo halves every price before a 2:1 split once it knows of it, but the nightly fetch rewrites only its
    5 days: a year is fetched again, so the bars the volatility reads have no jump on the ex-date."""
    day = 86_400
    ex = 1_790_924_400  # a Tuesday, 07:00 UTC
    older = {ex - k * day: 100.0 for k in range(7, 30)}  # stored before, as traded then
    store.upsert("price_bars", [{"symbol": "MOWI.OL", "interval": "1d", "ts": ts, "close": close, "adjclose": close}
                                for ts, close in older.items()],
                 fetch_id=store.record_fetch("yahoo", FetchedResponse("GET", CHART, 200, "", b"x",
                                                                      datetime(2026, 9, 20, tzinfo=timezone.utc))))
    recent = {ex - k * day: 50.0 for k in range(1, 5)} | {ex: 51.0}
    history = {ts: 50.0 for ts in older} | recent

    def answer(request):
        closes = history if request.url.params["range"] == "1y" else recent
        return httpx.Response(200, json=chart("MOWI.OL", closes, [(ex, 2, 1)]))
    server.add("GET", f"{CHART}/MOWI.OL", answer)
    server.add("GET", f"{CHART}/EQNR.OL", httpx.Response(200, json=chart("EQNR.OL", {ex: 10.0}, [(ex, 1, 10)])))

    summary = run("yahoo", server, store, symbols=["MOWI.OL", "EQNR.OL"], ranges={"EQNR.OL": "1y"})

    # EQNR's year already has the split in it: no second request.
    assert [(r.url.path.rsplit("/", 1)[-1], r.url.params["range"]) for r in server.requests] == [
        ("MOWI.OL", "5d"), ("MOWI.OL", "1y"), ("EQNR.OL", "1y")]
    assert summary.tables["splits"].inserted == 2
    bars = store.table("price_bars")
    closes = [r["close"] for r in store.query(select(bars.c.close).where(bars.c.symbol == "MOWI.OL")
                                              .order_by(bars.c.ts))]
    assert closes == [50.0] * (len(closes) - 1) + [51.0]

    server.requests.clear()
    run("yahoo", server, store, symbols=["MOWI.OL"])  # the next night: the split is stored, one request
    assert [r.url.params["range"] for r in server.requests] == ["5d"]


def test_a_splits_year_that_failed_is_fetched_on_the_next_run(server, store):
    """The year after a new split can fail (four 503s in a row): the run warns and goes on with the other shares,
    and the next run fetches the year, because bars before the split were not seen after it was stored. A split
    stored before splits were followed by a year's fetch is put right the same way."""
    day = 86_400
    now = datetime.now(timezone.utc)
    ex = int(datetime(now.year, now.month, now.day, 7, tzinfo=timezone.utc).timestamp()) - 20 * day  # 10 for 1
    older = {ex - k * day: 1_000.0 for k in range(5, 40)}  # stored before, as traded then
    store.upsert("price_bars", [{"symbol": "ATORX.ST", "interval": "1d", "ts": ts, "close": close, "adjclose": close}
                                for ts, close in older.items()],
                 fetch_id=store.record_fetch("yahoo", FetchedResponse("GET", CHART, 200, "", b"x",
                                                                      now - timedelta(days=30))))
    recent = {ex - k * day: 100.0 for k in range(5)}
    year = {"fails": True}

    def answer(request):
        if request.url.params["range"] != "1y":
            return httpx.Response(200, json=chart("ATORX.ST", recent, [(ex, 10, 1)]))
        if year["fails"]:
            return httpx.Response(503)
        return httpx.Response(200, json=chart("ATORX.ST", dict.fromkeys(older, 100.0) | recent, [(ex, 10, 1)]))
    server.add("GET", f"{CHART}/ATORX.ST", answer)
    server.add("GET", f"{CHART}/EQNR.OL", httpx.Response(200, json=chart("EQNR.OL", {ex: 10.0})))
    bars = store.table("price_bars")

    def requests():
        sent = [(r.url.path.rsplit("/", 1)[-1], r.url.params["range"]) for r in server.requests]
        server.requests.clear()
        return sent

    def closes():
        return {r["close"] for r in store.query(select(bars.c.close).where(bars.c.symbol == "ATORX.ST"))}

    summary = run("yahoo", server, store, symbols=["ATORX.ST", "EQNR.OL"])

    assert requests() == [("ATORX.ST", "5d"), *[("ATORX.ST", "1y")] * 4, ("EQNR.OL", "5d")]
    (warning,) = summary.warnings
    assert warning.startswith("ATORX.ST: fikk ikke hentet et år med kurser etter splitten, prøver igjen neste gang (")
    assert closes() == {1_000.0, 100.0}  # the bars before the split on the old basis: a 10x jump

    year["fails"] = False
    run("yahoo", server, store, symbols=["ATORX.ST", "EQNR.OL"])  # the next night: the split is not new
    assert requests() == [("ATORX.ST", "5d"), ("ATORX.ST", "1y"), ("EQNR.OL", "5d")]
    assert closes() == {100.0}

    run("yahoo", server, store, symbols=["ATORX.ST", "EQNR.OL"])
    assert requests() == [("ATORX.ST", "5d"), ("EQNR.OL", "5d")]


def test_yahoo_keeps_a_settled_dividend_but_a_new_one_moves(server, store, monkeypatch):
    """Yahoo converts a foreign-currency dividend at the rate when it is fetched; two weeks after its ex-date the
    stored amount is kept."""
    payload = fixture_json("yahoo_chart.json")
    (event,) = payload["chart"]["result"][0]["events"]["dividends"].values()  # ex-date 28 Aug 2026
    server.add("GET", f"{CHART}/MOWI.OL", httpx.Response(200, json=payload))
    monkeypatch.setattr(yahoo, "utcnow", lambda: datetime(2026, 9, 1, tzinfo=timezone.utc))
    run("yahoo", server, store, symbols=["MOWI.OL"])
    event["amount"] = 2.25
    server.add("GET", f"{CHART}/MOWI.OL", httpx.Response(200, json=payload))
    run("yahoo", server, store, symbols=["MOWI.OL"])  # 4 days after: still moves
    (row,) = store.query(store.table("dividends").select())
    assert row["amount"] == 2.25

    monkeypatch.setattr(yahoo, "utcnow", lambda: datetime(2026, 10, 1, tzinfo=timezone.utc))
    event["amount"] = 2.2
    server.add("GET", f"{CHART}/MOWI.OL", httpx.Response(200, json=payload))
    run("yahoo", server, store, symbols=["MOWI.OL"])
    (row,) = store.query(store.table("dividends").select())
    assert row["amount"] == 2.25  # settled


def test_cli_daily_runs_every_source_and_logs_runs(server, db_url, monkeypatch, capsys):
    add_newsweb_routes(server)
    server.add("GET", fi_insider.EXPORT_URL, httpx.Response(200, content=fixture_bytes("fi_insider.csv")))
    server.add("GET", f"{FI_SHORT}/GetAktuellFile", httpx.Response(200, content=make_ods(FI_POSITION_ROWS)))
    server.add("GET", f"{FI_SHORT}/GetBlankningsregisterAggregat",
               httpx.Response(200, content=make_ods(FI_AGGREGATE_ROWS)))
    server.add("GET", SSR, httpx.Response(200, json=fixture_json("ssr_instruments.json")))
    server.add("GET", STOCKLIST,
               httpx.Response(200, json=fixture_json("nordnet_stocklist.json") | {"total_hits": 2}))
    for symbol in ("SEKNOK=X", "OSEBX.OL", "^OMXSBGI"):  # the rate, and the play-money account's yardstick
        server.add("GET", f"{CHART}/{symbol}", httpx.Response(200, json=fixture_json("yahoo_chart.json")))
    monkeypatch.setattr(cli, "PoliteClient", server.client)
    assert cli.main(["--db", db_url, "collect", "daily"]) == 0
    assert cli.main(["--db", db_url, "status"]) == 0

    out = capsys.readouterr().out
    assert "fi-insider: 1 requests; se_insider_trades +3 new" in out
    with Store(db_url) as store:
        runs = {r["source"]: r for r in store.last_runs()}
        assert set(runs) == {"nordnet", "newsweb", "fi-insider", "fi-short", "no-short", "yahoo"}
        assert all(r["ok"] is True for r in runs.values())
        assert runs["no-short"]["summary"]["tables"]["no_short_totals"]["inserted"] == 4


def test_cli_records_failed_runs(server, db_url, monkeypatch):
    server.add("GET", SSR, httpx.Response(500))
    monkeypatch.setattr(cli, "PoliteClient", server.client)

    assert cli.main(["--db", db_url, "collect", "no-short"]) == 1
    with Store(db_url) as store:
        (run_row,) = store.last_runs()
        assert run_row["ok"] is False and "HTTP 500" in run_row["error"]


@pytest.mark.parametrize("source", sorted(COLLECTORS))
def test_every_collector_has_a_source_name(source):
    assert COLLECTORS[source].source == source


def test_cli_refuses_to_run_on_railway_without_a_database(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "env-123")

    assert cli.main(["status"]) == 2
    assert not (tmp_path / "data").exists()  # no throwaway SQLite file was created


def test_one_failing_mfn_feed_does_not_stop_the_others(server, store):
    """feed.mfn.se answers HTTP 400 for some companies' feeds (Actic Group's, 5 Nov 2026); the rest are still read."""
    page = fixture_bytes("mfn_company_page.html")
    other = page.replace(b"f9cedcd2-6006-4325-bb43-6ffb51e93b6b", b"00000000-0000-0000-0000-000000000400")
    server.add("GET", "https://mfn.se/all/a/actic-group", httpx.Response(200, content=other))
    server.add("GET", "https://mfn.se/all/a/nibe-industrier", httpx.Response(200, content=page))
    server.add("GET", "https://feed.mfn.se/v1/feed/00000000-0000-0000-0000-000000000400.json",
               httpx.Response(400, content=b"400 Bad Request"))
    feed = fixture_json("mfn_feed.json")
    feed["next_url"] = None
    server.add("GET", MFN_FEED, httpx.Response(200, json=feed))

    summary = run("mfn", server, store, slugs=["actic-group", "nibe-industrier"])

    assert summary.tables["mfn_items"].inserted == 2
    assert any("HTTP 400" in w for w in summary.warnings)


def test_mfn_stops_at_once_when_mfn_itself_is_down(server, store):
    """A server error is MFN's, not one company's: the run fails at the first feed instead of retrying them all."""
    page = fixture_bytes("mfn_company_page.html")
    other = page.replace(b"f9cedcd2-6006-4325-bb43-6ffb51e93b6b", b"00000000-0000-0000-0000-000000000503")
    server.add("GET", "https://mfn.se/all/a/actic-group", httpx.Response(200, content=other))
    server.add("GET", "https://mfn.se/all/a/nibe-industrier", httpx.Response(200, content=page))
    server.add("GET", "https://feed.mfn.se/v1/feed/00000000-0000-0000-0000-000000000503.json", httpx.Response(503))
    server.add("GET", MFN_FEED, httpx.Response(200, json=fixture_json("mfn_feed.json") | {"next_url": None}))

    with pytest.raises(FetchError):
        run("mfn", server, store, slugs=["actic-group", "nibe-industrier"])
    assert not any("f9cedcd2" in str(r.url) for r in server.requests)  # the company after it was not asked


def test_mfn_fails_when_most_feeds_fail(server, store):
    page = fixture_bytes("mfn_company_page.html")
    for n in range(3):
        entity = f"00000000-0000-0000-0000-00000000040{n}".encode()
        server.add("GET", f"https://mfn.se/all/a/bad-{n}",
                   httpx.Response(200, content=page.replace(b"f9cedcd2-6006-4325-bb43-6ffb51e93b6b", entity)))
        server.add("GET", f"https://feed.mfn.se/v1/feed/{entity.decode()}.json", httpx.Response(400))
    server.add("GET", "https://mfn.se/all/a/nibe-industrier", httpx.Response(200, content=page))
    server.add("GET", MFN_FEED, httpx.Response(200, json=fixture_json("mfn_feed.json") | {"next_url": None}))

    with pytest.raises(RuntimeError, match="3 of 4 MFN feeds failed"):
        run("mfn", server, store, slugs=["bad-0", "bad-1", "bad-2", "nibe-industrier"])
    assert store.table_counts()["mfn_items"] == 2  # what the working feed brought is kept


def test_a_company_page_mfn_refuses_is_skipped_and_asked_again_next_run(server, store):
    server.add("GET", "https://mfn.se/all/a/acme", httpx.Response(403))
    server.add("GET", "https://mfn.se/all/a/nibe-industrier",
               httpx.Response(200, content=fixture_bytes("mfn_company_page.html")))
    server.add("GET", MFN_FEED, httpx.Response(200, json=fixture_json("mfn_feed.json") | {"next_url": None}))

    summary = run("mfn", server, store, company_names=["Acme", "NIBE Industrier"])

    assert summary.tables["mfn_items"].inserted == 2 and any("Acme" in w for w in summary.warnings)
    assert store.get("mfn_entities", slug="acme") is None  # not cached as missing: tried again next run
