import httpx
import pytest

from nordic_signals.http import FetchError, PoliteClient


def make_client(handler, *, sleeps, clock=None, **kwargs):
    return PoliteClient(
        transport=httpx.MockTransport(handler),
        sleep=sleeps.append,
        clock=clock or (lambda: 0.0),
        **kwargs,
    )


def test_retries_429_using_retry_after():
    responses = iter([httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, text="ok")])
    sleeps: list[float] = []
    client = make_client(lambda _r: next(responses), sleeps=sleeps, min_interval=0)

    resp = client.get("https://example.no/x")

    assert resp.status == 200 and resp.body == b"ok"
    assert 7.0 in sleeps


def test_gives_up_after_max_retries():
    sleeps: list[float] = []
    client = make_client(lambda _r: httpx.Response(503), sleeps=sleeps, min_interval=0, max_retries=2)

    with pytest.raises(FetchError) as excinfo:
        client.get("https://example.no/x")

    assert excinfo.value.response.status == 503
    assert sleeps == [5.0, 10.0]  # exponential backoff from backoff_base=5


def test_http_errors_raise_unless_allowed():
    client = make_client(lambda _r: httpx.Response(404, text="nope"), sleeps=[], min_interval=0)

    with pytest.raises(FetchError):
        client.get("https://example.no/missing")
    assert client.get("https://example.no/missing", allow_status=(404,)).status == 404


def test_spaces_requests_to_the_same_host():
    now = [100.0]
    sleeps: list[float] = []
    client = make_client(lambda _r: httpx.Response(200), sleeps=sleeps, clock=lambda: now[0],
                         host_intervals={"slow.example": 4.0}, min_interval=1.0)

    client.get("https://slow.example/a")
    now[0] += 1.5
    client.get("https://slow.example/b")
    client.get("https://other.example/c")

    assert sleeps == [2.5]  # 4 s interval minus the 1.5 s already elapsed; other host not delayed


def test_sends_identifying_user_agent():
    seen = {}

    def handler(request):
        seen["ua"] = request.headers["user-agent"]
        return httpx.Response(200)

    make_client(handler, sleeps=[]).get("https://example.no/")
    assert "nordic-signals" in seen["ua"]


def test_retries_timeout_and_redirects_can_be_set_for_one_request():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        if request.url.path == "/moved":
            return httpx.Response(302, headers={"Location": "https://elsewhere.example/x"})
        return httpx.Response(503, headers={"Retry-After": "0"})

    sleeps: list[float] = []
    client = make_client(handler, sleeps=sleeps, min_interval=0, timeout=60.0)

    assert client.get("https://example.no/x", retries=0, timeout=7.0, allow_status=(503,)).status == 503
    assert len(seen) == 1 and sleeps == [] and seen[0].extensions["timeout"]["read"] == 7.0
    assert client.get("https://example.no/moved", follow_redirects=False).status == 302
    assert [r.url.host for r in seen] == ["example.no", "example.no"]  # the redirect was not followed

    seen.clear()  # the client's own settings are untouched
    with pytest.raises(FetchError):
        client.get("https://example.no/x")
    assert len(seen) == 4 and seen[0].extensions["timeout"]["read"] == 60.0
    client.get("https://example.no/moved", allow_status=(503,))
    assert seen[-1].url.host == "elsewhere.example"
