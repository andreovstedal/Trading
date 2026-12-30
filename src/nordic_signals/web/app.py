"""The web app: account value in, suggested split out, with every recommendation logged.

Single-user by design. Set APP_PASSWORD to require a login (mandatory on
Railway) and SECRET_KEY to keep sessions valid across restarts. Set API_TOKEN
to let a program (such as Claude) read the pages and downloads without the
login: GET requests with "Authorization: Bearer <API_TOKEN>"; it can change
nothing. /api/status lists the downloads and each data source's last run.
"""

from __future__ import annotations

import csv
import hmac
import io
import logging
import math
import os
import secrets
import threading
import time
from collections import Counter
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, Form, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import (HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response,
                               StreamingResponse)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from jinja2 import Undefined
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.sessions import SessionMiddleware

from .. import crypto, jobs, pumpfun, scheduler, text
from ..advisor import MODEL_VERSION, Policy, coverage, paper, recommend
from ..advisor import evaluate as evaluation
from ..advisor.scoring import PARAMS
from ..http import PoliteClient
from ..store import Store
from . import crypto_page, exports, paper_page, pumpfun_page, queries

log = logging.getLogger("nordic_signals.web")

HERE = Path(__file__).parent
OPEN_PATHS = ("/health", "/login", "/static/")


class Runner:
    """Runs one long job at a time (a recommendation, a refresh or a backfill) in a background thread."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.current: str | None = None
        self.started: float | None = None

    def start(self, label: str, job: Callable[[], Any]) -> bool:
        if not self._lock.acquire(blocking=False):
            return False
        self.current, self.started = label, time.monotonic()

        def target() -> None:
            try:
                job()
            except Exception:
                log.exception("%s failed", label)
            finally:
                self.current, self.started = None, None
                self._lock.release()

        threading.Thread(target=target, name=label, daemon=True).start()
        return True


def create_app(db: str | None = None) -> FastAPI:
    store = Store(db)
    runner = Runner()
    password = os.environ.get("APP_PASSWORD")
    api_token = os.environ.get("API_TOKEN")
    on_railway = bool(os.environ.get("RAILWAY_ENVIRONMENT_ID"))

    schedule = scheduler.Scheduler(store, busy=lambda: runner.current is not None) \
        if scheduler.enabled(os.environ) else None

    @asynccontextmanager
    async def lifespan(_app: FastAPI):  # noqa: ANN202
        if schedule:
            schedule.start()
        yield
        if schedule:
            schedule.stop()
        store.close()

    app = FastAPI(title="Nordic signals", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.store, app.state.runner = store, runner
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.filters.update(nok=fmt_nok, pct=fmt_pct, points=fmt_points, num=fmt_num, when=fmt_when,
                                 day=fmt_day, ago=fmt_ago, label=fmt_label, clock=fmt_clock)
    templates.env.globals.update(model_version=MODEL_VERSION, runner=runner, auth_enabled=bool(password),
                                 scheduler_on=schedule is not None)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    @app.middleware("http")
    async def require_login(request: Request, call_next):  # noqa: ANN001, ANN202
        path = request.url.path
        if path.startswith(OPEN_PATHS):
            return await call_next(request)
        given = _bearer(request)
        if api_token and given is not None:  # a program reading with the API token, instead of a login
            if not hmac.compare_digest(given.encode(), api_token.encode()):
                return JSONResponse({"error": "invalid token"}, status_code=401)
            if request.method not in ("GET", "HEAD"):
                return JSONResponse({"error": "the API token can only read"}, status_code=403)
            return await call_next(request)
        if on_railway and not password:
            return templates.TemplateResponse(request, "error.html", {
                "title": "Sett et passord først",
                "message": "Appen er tilgjengelig fra internett. Legg til variabelen APP_PASSWORD (og SECRET_KEY)"
                           " på web-tjenesten i Railway, og deploy på nytt.",
            }, status_code=503)
        if password and not request.session.get("signed_in"):
            return RedirectResponse(f"/login?next={quote(_return_path(request))}", status_code=303)
        return await call_next(request)

    # Added after the login check so it wraps it, and request.session is available there.
    app.add_middleware(SessionMiddleware, secret_key=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
                       same_site="lax", https_only=on_railway, max_age=30 * 24 * 3600)
    # The pump.fun page fetches itself again whenever its data changes, about once a minute.
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    pf_cache = pumpfun_page.Cache()

    def render(request: Request, name: str, **context: Any) -> HTMLResponse:
        return templates.TemplateResponse(request, name, context)

    def refresh_data() -> dict[str, Any]:
        with PoliteClient() as client:
            results = jobs.run_set(store, client, "refresh")
        return {source: (summary.as_dict() if summary else "failed") for source, summary in results}

    @app.get("/health")
    def health() -> JSONResponse:
        return JSONResponse({"ok": True})

    @app.get("/api/status")
    def api_status() -> Response:
        """What a program reading with the API token needs first: the downloads and each source's last run."""
        accounts = [{"account": v.name, "first_evening": v.first_evening,
                     "json": f"/lekepenger/export.json?konto={v.name}", "csv": f"/lekepenger/export.csv?konto={v.name}"}
                    for v in paper.VERSIONS if paper_page.find(v.name)]
        body = {"now": queries.utcnow(), "model_version": MODEL_VERSION,
                "downloads": {"lekepenger": accounts,
                              "krypto": {"json": "/krypto/export.json", "csv": "/krypto/export.csv"},
                              "pumpfun": {"analysis_json": "/pumpfun/export-analyse.json", "csv": "/pumpfun/export.csv",
                                          "json": "/pumpfun/export.json (large: every launch)"}},
                "coverage": "/api/coverage (the play-money account's theme coverage per country now, and its "
                            "rebalance as if decided now; reads only)",
                "sources": queries.source_status(store)}
        return Response(exports.to_json(body), media_type="application/json")

    @app.get("/api/coverage")
    def api_coverage() -> Response:
        """The share of the eligible stocks with each theme, per country, as the account deciding tonight would
        score them now; the stocks without a volatility and their price history; the same for its last rebalance;
        and that account's rebalance as if decided now (``paper.preview``). Reads only: nothing is stored."""
        now = queries.utcnow()
        rule = {"low_vol_min_coverage": PARAMS["low_vol_min_coverage"],
                "volatility_window_days": coverage.VOLATILITY_WINDOW.days,
                "volatility_min_returns": coverage.VOLATILITY_MIN_RETURNS}
        body = {"now": now, "model_version": MODEL_VERSION, "rule": rule, **paper.preview(store, now)}
        return Response(exports.to_json(body), media_type="application/json")

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request, next: str = "/") -> Response:
        if request.session.get("signed_in"):
            return RedirectResponse(_safe_next(next), 303)
        return render(request, "login.html", next=next, error=None)

    @app.post("/login")
    def login(request: Request, password_input: str = Form(alias="password"), next: str = Form("/")) -> Response:
        if password and hmac.compare_digest(password_input.encode(), password.encode()):
            request.session["signed_in"] = True
            return RedirectResponse(_safe_next(next), 303)
        time.sleep(1)  # slow down guessing
        return templates.TemplateResponse(request, "login.html", {"next": next, "error": "Feil passord"},
                                          status_code=401)

    @app.post("/logout")
    def logout(request: Request) -> RedirectResponse:
        request.session.clear()
        return RedirectResponse("/login", 303)

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request, error: str | None = None) -> HTMLResponse:
        statuses = queries.source_status(store)
        policy = queries.last_policy(store) or Policy(300_000).as_dict()
        # Earlier recommendations kept a cash share; the form no longer has one, so it goes to the long-term part.
        policy = {**policy, "long_pct": policy["long_pct"] + policy.get("cash_pct", 0), "cash_pct": 0}
        return render(request, "dashboard.html", policy=policy,
                      recommendations=queries.recent_recommendations(store), statuses=statuses,
                      stale=queries.stale_sources(statuses), error=error)

    @app.post("/recommendations")
    def create_recommendation(
        request: Request,
        account_value: float = Form(...),
        long_pct: float = Form(90.0),
        short_pct: float = Form(10.0),
        max_positions: int = Form(12),
        min_position: float = Form(20_000.0),
        ask_only: bool = Form(False),
        paper_short: bool = Form(False),
        refresh: bool = Form(False),
    ) -> Response:
        try:
            policy = Policy(account_value=account_value, long_pct=long_pct, short_pct=short_pct,
                            max_positions=max_positions, min_position=min_position, ask_only=ask_only,
                            short_paper_only=paper_short)
        except ValueError as exc:
            return RedirectResponse(f"/?error={quote(str(exc))}", 303)
        if runner.current:
            return RedirectResponse(f"/?error={quote(f'Opptatt: {runner.current} pågår fortsatt')}", 303)
        rec_id = recommend.create(store, policy)
        started = runner.start(f"Anbefaling {rec_id}",
                               lambda: recommend.run(store, rec_id, refresh=refresh_data if refresh else None))
        if not started:
            return RedirectResponse(f"/?error={quote('En annen jobb startet akkurat; prøv igjen om litt')}", 303)
        return RedirectResponse(f"/recommendations/{rec_id}", 303)

    @app.get("/recommendations/{rec_id}", response_class=HTMLResponse)
    def recommendation(request: Request, rec_id: int) -> HTMLResponse:
        rec = store.get("recommendations", id=rec_id)
        if rec is None:
            return render_error(request, "Fant ikke siden", f"Det finnes ingen anbefaling nr. {rec_id}.", 404)
        lines = queries.recommendation_lines(store, rec_id) if rec["status"] == "done" else []
        picks = [line for line in lines if line["long_shares"]]
        eligible = [line for line in lines if line["eligible"]]
        runners_up = [line for line in eligible if not line["long_shares"]][:8]
        if rec["model_version"] not in ("v1", "v2", "v3"):  # from v4, at most 3 picks from one sector
            chosen = Counter((line["features"] or {}).get("sector") for line in picks)
            for line in runners_up:
                sector = (line["features"] or {}).get("sector")
                line["full_sector"] = sector if sector and chosen[sector] >= PARAMS["max_per_sector"] else None
        return render(request, "recommendation.html", rec=rec, picks=picks, runners_up=runners_up,
                      signals=queries.short_signal_lines(store, rec_id) if lines else [],
                      exclusions=queries.exclusion_counts(lines), universe=len(lines), eligible=len(eligible),
                      max_per_sector=PARAMS["max_per_sector"])

    @app.get("/recommendations/{rec_id}/export.csv")
    def recommendation_csv(rec_id: int) -> PlainTextResponse:
        # Semicolons, decimal commas and a byte-order mark, so Excel with Norwegian settings opens it directly.
        out = io.StringIO()
        writer = csv.writer(out, delimiter=";")
        writer.writerow(["Plass", "Ticker", "Navn", "ISIN", "Land", "Antall", "Beløp (NOK)", "Vekt", "Kurs",
                         "Valuta", "Poeng", "Begrunnelse"])
        for line in queries.recommendation_lines(store, rec_id):
            if line["long_shares"]:
                writer.writerow([line["rank"], line["symbol"], line["name"], line["isin"], line["country"],
                                 line["long_shares"], round(line["long_amount"]), _decimal(line["long_weight"], 4),
                                 _decimal(line["ref_price"], 2), line["currency"], _decimal(line["score"], 3),
                                 " | ".join(line["reasons"] or [])])
        return PlainTextResponse("\ufeff" + out.getvalue(), media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="anbefaling-{rec_id}.csv"'})

    @app.get("/stocks/{instrument_id}", response_class=HTMLResponse)
    def stock(request: Request, instrument_id: int) -> HTMLResponse:
        page = queries.stock_page(store, instrument_id)
        if page is None:
            return render_error(request, "Fant ikke siden", "Aksjen finnes ikke i det lagrede universet.", 404)
        return render(request, "stock.html", **page)

    @app.get("/signals", response_class=HTMLResponse)
    def signals(request: Request) -> HTMLResponse:
        return render(request, "signals.html", groups=queries.signals(store))

    @app.get("/track-record", response_class=HTMLResponse)
    def track_record(request: Request) -> HTMLResponse:
        return render(request, "track_record.html", record=evaluation.track_record(store))

    # ?konto= shows an earlier version of the account; without it, the current one.
    @app.get("/lekepenger", response_class=HTMLResponse)
    def paper_view(request: Request, konto: str | None = None) -> HTMLResponse:
        version = paper_page.find(konto)
        if version is None:
            return render_error(request, "Fant ikke kontoen", "Det finnes ingen lekepengekonto med det navnet.", 404)
        return render(request, "lekepenger.html", **paper_page.context(store, version=version))

    @app.get("/lekepenger/export.csv")
    def paper_csv(konto: str | None = None) -> Response:
        version = paper_page.find(konto)
        if version is None:
            return PlainTextResponse("Fant ikke kontoen", status_code=404)
        name = exports.filename("csv", queries.utcnow(), version.name)
        return StreamingResponse(paper_page.export_csv(store, version=version), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/lekepenger/export.json")
    def paper_json(konto: str | None = None) -> Response:
        version = paper_page.find(konto)
        if version is None:
            return PlainTextResponse("Fant ikke kontoen", status_code=404)
        name = exports.filename("json", queries.utcnow(), version.name)
        return StreamingResponse(paper_page.export_json(store, version=version), media_type="application/json",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/krypto", response_class=HTMLResponse)
    def crypto_view(request: Request, periode: str = crypto_page.DEFAULT_PERIOD) -> HTMLResponse:
        return render(request, "krypto.html", **crypto_page.context(store, periode))

    @app.get("/krypto/version")
    def crypto_version() -> JSONResponse:
        """Polled by the page: it reloads its live parts when this changes."""
        version, updated = crypto.freshness(store)
        return JSONResponse({"v": version, "updated": updated.isoformat() if updated else None},
                            headers={"Cache-Control": "no-store"})

    @app.get("/krypto/export.csv")
    def crypto_csv() -> StreamingResponse:
        name = exports.filename("csv", queries.utcnow(), "krypto")
        return StreamingResponse(crypto_page.export_csv(store), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/krypto/export.json")
    def crypto_json() -> StreamingResponse:
        name = exports.filename("json", queries.utcnow(), "krypto")
        return StreamingResponse(crypto_page.export_json(store), media_type="application/json",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/pumpfun", response_class=HTMLResponse)
    def pumpfun_view(request: Request, periode: str = pumpfun_page.DEFAULT_PERIOD) -> HTMLResponse:
        return render(request, "pumpfun.html", **pumpfun_page.context(store, periode, pf_cache))

    @app.get("/pumpfun/version")
    def pumpfun_version() -> JSONResponse:
        """Polled by the page: it reloads its live parts when this changes."""
        version, updated = pumpfun.freshness(store)
        return JSONResponse({"v": version, "updated": updated.isoformat() if updated else None},
                            headers={"Cache-Control": "no-store"})

    @app.get("/pumpfun/export.csv")
    def pumpfun_csv() -> StreamingResponse:
        name = exports.filename("csv", queries.utcnow())
        return StreamingResponse(pumpfun_page.export_csv(store), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/pumpfun/export-analyse.json")
    def pumpfun_analysis_json() -> StreamingResponse:
        name = exports.filename("json", queries.utcnow(), "pumpfun-analyse")
        return StreamingResponse(pumpfun_page.export_analysis_json(store), media_type="application/json",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/pumpfun/export.json")
    def pumpfun_json() -> StreamingResponse:
        name = exports.filename("json", queries.utcnow())
        return StreamingResponse(pumpfun_page.export_json(store), media_type="application/json",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/data", response_class=HTMLResponse)
    def data(request: Request, message: str | None = None) -> HTMLResponse:
        return render(request, "data.html", statuses=queries.source_status(store), counts=store.table_counts(),
                      backfill=queries.backfill_summary(), message=message)

    @app.post("/data/{action}")
    def data_action(action: str) -> RedirectResponse:
        def run_set(name: str) -> Callable[[], None]:
            def job() -> None:
                with PoliteClient() as client:
                    jobs.run_set(store, client, name)
            return job

        actions = {
            "refresh": ("Oppdatering av data", run_set("refresh")),
            "backfill": ("Henting av historikk", run_set("backfill")),
            "evaluate": ("Evaluering av utfall", lambda: evaluation.evaluate(store)),
        }
        if action not in actions:
            return RedirectResponse("/data", 303)
        label, job = actions[action]
        started = runner.start(label, job)
        message = f"{label} har startet" if started else f"Opptatt: {runner.current} pågår fortsatt"
        return RedirectResponse(f"/data?message={quote(message)}", 303)

    # The forms post to these addresses. Opened as a page (a bookmark, the browser history, or an old link back
    # after signing in) they lead to the page the form is on instead of a bare "Method Not Allowed".
    @app.get("/recommendations")
    def recommendations_page() -> RedirectResponse:
        return RedirectResponse("/", 303)

    @app.get("/data/{action}")
    def data_action_page(action: str) -> RedirectResponse:
        return RedirectResponse("/data", 303)

    @app.get("/logout")
    def logout_page() -> RedirectResponse:
        return RedirectResponse("/", 303)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        fallback = ("Noe gikk galt", f"Serveren svarte med feilkode {exc.status_code}.")
        title, message = ERRORS.get(exc.status_code, fallback)
        return render_error(request, title, message, exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> Response:
        return render_error(request, "Ugyldig forespørsel", "Noe i adressen eller skjemaet var ikke gyldig.", 400)

    def render_error(request: Request, title: str, message: str, status: int) -> HTMLResponse:
        return templates.TemplateResponse(request, "error.html", {"title": title, "message": message},
                                          status_code=status)

    return app


ERRORS = {
    404: ("Fant ikke siden", "Adressen finnes ikke i appen."),
    405: ("Siden kan ikke åpnes slik", "Adressen tar bare imot skjemaer. Gå tilbake og prøv igjen."),
}


def _return_path(request: Request) -> str:
    """Where to go after signing in: the page itself, or for a form, the page the form was on.

    A form's own address only accepts the form, so sending the browser back to it would fail.
    """
    if request.method in ("GET", "HEAD"):
        query = request.url.query
        return request.url.path + (f"?{query}" if query else "")
    referer = urlsplit(request.headers.get("referer", ""))
    if referer.netloc == request.url.netloc and referer.path.startswith("/") and referer.path != "/login":
        return referer.path + (f"?{referer.query}" if referer.query else "")
    return "/"


def _bearer(request: Request) -> str | None:
    """The token in an "Authorization: Bearer ..." header, or None."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def _safe_next(next: str) -> str:
    """Only paths on this site, never another host ("//host" or "/\\host")."""
    return next if next.startswith("/") and not next.startswith(("//", "/\\")) else "/"


def serve(*, db: str | None, host: str, port: int) -> None:
    import uvicorn

    uvicorn.run(create_app(db), host=host, port=port, proxy_headers=True, forwarded_allow_ips="*")


# Formatting helpers used by the templates (Norwegian number and date formats).

def _missing(value: Any) -> bool:
    return value is None or isinstance(value, Undefined) or (isinstance(value, float) and not math.isfinite(value))


def fmt_nok(value: float | None, digits: int = 0) -> str:
    return "–" if _missing(value) else text.nok(value, digits)


def fmt_num(value: float | None, digits: int = 0, signed: bool = False) -> str:
    if _missing(value):
        return "–"
    return ("+" if signed and value > 0 else "") + text.number(value, digits)


def fmt_pct(value: float | None, digits: int = 1, signed: bool = False) -> str:
    return "–" if _missing(value) else text.percent(value, digits, signed)


def fmt_points(value: float | None, digits: int = 2) -> str:
    return "–" if _missing(value) else text.points(value, digits)


def fmt_when(value: datetime | str | None) -> str:
    if _missing(value):
        return "–"
    return text.date_time(datetime.fromisoformat(value) if isinstance(value, str) else value)


def fmt_day(value: date | str | None) -> str:
    if _missing(value) or value == "":
        return "–"
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value[:10])
        except ValueError:
            return value
    return text.day(value)


def fmt_ago(value: datetime | None) -> str:
    return "aldri" if _missing(value) else text.ago(value, queries.utcnow())


def fmt_clock(value: datetime | None) -> str:
    """The time of day in Oslo, "14:05"."""
    return "–" if _missing(value) else text.clock(value)


# Display names for the model's internal keys.
LABELS = {
    # Themes and overlays (stock page).
    "value": "Verdi", "quality": "Kvalitet", "momentum": "Momentum", "low_vol": "Lav volatilitet",
    "insider": "Innsidehandel", "buyback": "Tilbakekjøp", "short": "Shortandel",
    # Short-term signal types (track record page).
    "buyback_start": "Nytt tilbakekjøp", "insider_cluster": "Flere innsidekjøp", "short_increase": "Økt shortandel",
}


def fmt_label(key: str) -> str:
    return LABELS.get(key, key.replace("_", " ").capitalize())


def _decimal(value: float | None, digits: int) -> str:
    return "" if _missing(value) else f"{value:.{digits}f}".replace(".", ",")
