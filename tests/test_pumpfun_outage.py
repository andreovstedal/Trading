"""A pump.fun outage shows: the run is logged as failed, the source is flagged stale on the Data page, in
/api/status and in ``stale_sources``, and the crypto lane carries on at its own pace."""

from datetime import timedelta

import httpx
from sqlalchemy import insert, select

from nordic_signals import scheduler
from nordic_signals.scheduler import Job, Scheduler
from nordic_signals.store import utcnow
from nordic_signals.web import app as web
from nordic_signals.web import queries

NEW_POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/new_pools"
NOT_FOUND = f"DiscoveryFailed: no new launches: GET {NEW_POOLS}?page=1 -> HTTP 404"


def logged(store, source, started, *, ok=True, error=None):
    with store.engine.begin() as conn:
        conn.execute(insert(store.table("runs")).values(source=source, started_at=started, ok=ok, error=error,
                                                        finished_at=started + timedelta(minutes=1), summary={}))


def launch(store, mint, created):
    with store.engine.begin() as conn:
        conn.execute(insert(store.table("pf_tokens")).values(mint=mint, created_at=created, discovered_at=created,
                                                             sampled=False, status="skipped", misses=0))


def test_stale_sources_keep_the_core_rule_and_add_pumpfun_by_its_newest_launch(store):
    now = utcnow()
    assert "pumpfun" not in queries.stale_sources(queries.source_status(store))  # never run: not collected here
    logged(store, "nordnet", now - timedelta(days=5))
    logged(store, "newsweb", now - timedelta(days=3))
    logged(store, "mfn", now - timedelta(days=30))  # not a core source: never stale
    logged(store, "pumpfun", now - timedelta(minutes=3))  # its runs succeed ...
    launch(store, "old", now - timedelta(hours=7))  # ... but its newest launch is seven hours old

    statuses = queries.source_status(store)

    assert queries.stale_sources(statuses) == ["nordnet", "fi-insider", "fi-short", "no-short", "pumpfun"]
    reasons = {s["source"]: s["stale"] for s in statuses}
    assert reasons["nordnet"] == "Ingen vellykket kjøring på over 4 dager" and reasons["newsweb"] is None
    assert reasons["pumpfun"] == "Ingen ny lansering funnet på over 6 timer" and reasons["mfn"] is None
    assert queries.stale_sources(statuses, max_age=timedelta(days=6))[0] == "fi-insider"  # nordnet's 5 days pass
    launch(store, "new", now - timedelta(hours=5))
    assert "pumpfun" not in queries.stale_sources(queries.source_status(store))


def test_the_data_page_and_api_status_show_the_failed_run_and_the_stale_source(store, db_url, monkeypatch):
    for name in ("APP_PASSWORD", "RAILWAY_ENVIRONMENT_ID", "API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SCHEDULER", "off")
    now = utcnow()
    logged(store, "pumpfun", now - timedelta(days=1))
    logged(store, "pumpfun", now - timedelta(minutes=2), ok=False, error=NOT_FOUND)
    launch(store, "last", now - timedelta(days=27))

    from fastapi.testclient import TestClient
    with TestClient(web.create_app(db_url)) as client:
        page = client.get("/data").text
        status = client.get("/api/status").json()

    pumpfun = next(s for s in status["sources"] if s["source"] == "pumpfun")
    assert pumpfun["state"] == "failed" and pumpfun["error"] == NOT_FOUND
    assert pumpfun["stale"] == "Ingen ny lansering funnet på over 6 timer" and pumpfun["newest_launch"]
    assert '<span class="status failed">⚠ Utdatert:</span> Ingen ny lansering funnet på over 6 timer' in page
    assert "Nyeste lansering funnet:" in page and "✕ Feilet" in page and "-&gt; HTTP 404" in page


def test_a_failed_pumpfun_run_neither_blocks_the_lane_nor_runs_again_at_once(server, store, monkeypatch):
    monkeypatch.delenv("SOLANA_RPC_URL", raising=False)
    monkeypatch.delenv("COINGECKO_API_KEY", raising=False)
    server.add("GET", NEW_POOLS, httpx.Response(404, json={"errors": [{"status": "404", "title": "Not Found"}]}))
    ran = []

    def stub(name):
        return Job(name, "pumpfun", lambda *_: True, lambda *_: ran.append(name) or True)

    (collector,) = [job for job in scheduler.JOBS if job.name == "pumpfun"]
    monkeypatch.setattr(scheduler, "JOBS", [collector, stub("pumpfun-quotes"), stub("krypto")])
    clock = [utcnow()]
    schedule = Scheduler(store, client_factory=server.client, clock=lambda: clock[0])

    assert schedule.run_due("pumpfun") == ["pumpfun", "pumpfun-quotes", "krypto"]  # the quotes and Krypto still run
    (run,) = store.last_runs()
    assert run["ok"] is False and run["error"].endswith("-> HTTP 404")
    s = store.table("schedule")
    assert store.query(select(s.c.ok).where(s.c.job == "pumpfun"))[0]["ok"] is False

    clock[0] += timedelta(minutes=1)
    assert schedule.run_due("pumpfun") == ["pumpfun-quotes", "krypto"]  # not tried again before its 5 minutes
    clock[0] += timedelta(minutes=4)
    assert schedule.run_due("pumpfun") == ["pumpfun", "pumpfun-quotes", "krypto"]
    assert ran == ["pumpfun-quotes", "krypto"] * 3
