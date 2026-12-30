"""What the app says about its own rules must match the code and the law it describes (the deep review of 30 December
2026): the ASK filter's scope from income year 2027, the low-volatility rule's history, and the stale-source rules."""

import sys
import time
from datetime import time as clock
from pathlib import Path

import pytest
from conftest import seed_universe
from fastapi.testclient import TestClient

from nordic_signals import cli
from nordic_signals.advisor import paper
from nordic_signals.advisor.features import Stock
from nordic_signals.web import app as web

RESEARCH = Path(__file__).resolve().parents[1] / "research"


@pytest.fixture
def make_client(db_url, monkeypatch):
    def make() -> TestClient:
        for name in ("APP_PASSWORD", "RAILWAY_ENVIRONMENT_ID", "SECRET_KEY", "API_TOKEN"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("SCHEDULER", "off")
        return TestClient(web.create_app(db_url))
    return make


def _stock(instrument_type: str) -> Stock:
    return Stock(instrument_id=1, symbol="CLAV", name="Clavister Holding", country="SE", isin="SE0005308558",
                 issuer_id=1, segments=[], instrument_type=instrument_type, currency="SEK", observed_at=None,
                 price=10.0)


def test_the_ask_filter_says_it_is_narrower_than_the_2027_law_and_excludes_the_same_stocks():
    """From income year 2027 (LOV-2026-12-21-95) an ASK may hold EEA shares on an MTF, so "ikke tillatt på ASK" would
    be false for them; the filter itself keeps regulated markets only, as lekepenger-2 started with."""
    mtf = _stock("ESHMTF").ask_exclusion
    assert mtf.startswith("Ikke notert på regulert marked") and "ikke tillatt" not in mtf and "2027" in mtf
    assert _stock("ESH").ask_exclusion is None  # a regulated-market share in an EEA company still passes


def test_the_pages_describe_the_ask_option_and_the_stale_rules_as_the_code_has_them(make_client):
    with make_client() as client:
        page = client.get("/").text
    assert "ikke Euronext Growth, First North, Spotlight eller NGM" not in page
    assert "Fra 2027 kan en ASK også eie aksjer på Euronext Growth" in page
    # An empty database: every core source is stale. The banner gives both rules, not only the core sources' four days.
    assert "mer enn fire dager gamle" not in page
    assert "pump.fun etter seks timer uten en ny lansering" in page


def test_the_method_text_gives_the_volatility_rule_the_code_uses(store, make_client):
    seed_universe(store)
    with make_client() as client:
        url = client.post("/recommendations", data={"account_value": "200000", "long_pct": "90", "short_pct": "10",
                                                    "max_positions": "4", "min_position": "20000", "ask_only": "on"},
                          follow_redirects=False).headers["location"]
        for _ in range(100):
            page = client.get(url).text
            if 'http-equiv="refresh"' not in page:
                break
            time.sleep(0.1)
    assert "60 dager med kurshistorikk" not in page
    assert "minst 41 sluttkurser fra de siste 100 dagene" in page  # features: >= 40 log returns in 100 days
    assert "strengere enn ASK-reglene fra 2027" in page


def test_the_cli_help_says_the_ask_filter_is_narrower_than_the_law(capsys):
    with pytest.raises(SystemExit):
        cli.main(["recommend", "--help"])
    assert "from 2027 an ASK may also hold shares on MTFs" in " ".join(capsys.readouterr().out.split())


def test_b1_keeps_the_decision_time_it_was_run_with():
    """B1 ran on 8 October 2026 with a 20:45 UTC decision; paper.EVENING moved to 21:00 on 29 October."""
    sys.path.insert(0, str(RESEARCH / "b1_events"))
    try:
        import b1_build
    finally:
        sys.path.remove(str(RESEARCH / "b1_events"))
    assert b1_build.EVENING == clock(20, 45) and paper.EVENING == clock(21, 0)
