import json

import pytest
from fastapi.testclient import TestClient

from main import api
from scamcheck import pipeline, ratelimit
from scamcheck.errors import BusyError
from scamcheck.models import Report, Source

client = TestClient(api)
REPORT = Report(
    company="Acme", scam_score=5, verdict="low", summary="Fine", next_steps=[], red_flags=[],
    good_signs=[], sources=[Source(id=1, title="t", url="https://a.com", snippet="s")], notes=[],
)  # fmt: skip


@pytest.fixture(autouse=True)
def limiter(monkeypatch):
    """Give each test its own counts."""
    monkeypatch.setattr(ratelimit, "LIMITER", ratelimit.RateLimiter(2, 100))


def events(response):
    return [json.loads(line) for line in response.text.splitlines()]


def test_pages_load():
    for path in ("/", "/health", "/static/app.js", "/static/style.css"):
        assert client.get(path).status_code == 200


@pytest.mark.parametrize(
    "body", [{}, {"company": "  "}, {"company": "x" * 201}, {"email_content": "x" * 20_001}]
)
def test_rejects_bad_input(body):
    assert client.post("/analyze", json=body).status_code == 422
    assert client.post("/analyze/stream", json=body).status_code == 422


def test_analyze(monkeypatch):
    monkeypatch.setattr(pipeline, "run", lambda company, message: REPORT)
    body = client.post("/analyze", json={"company": "Acme"}).json()
    assert body["scam_score"] == 5
    assert "snippet" not in body["sources"][0]


def test_analyze_reports_known_errors(monkeypatch):
    def busy(*_):
        raise BusyError("Try later")

    monkeypatch.setattr(pipeline, "run", busy)
    response = client.post("/analyze", json={"company": "Acme"})
    assert (response.status_code, response.json()) == (503, {"detail": "Try later"})


def test_stream(monkeypatch):
    updates = [("read_message", {}), ("research", {}), ("assess", {"report": REPORT})]
    monkeypatch.setattr(pipeline, "stream", lambda *_: iter(updates))
    got = events(client.post("/analyze/stream", json={"company": "Acme"}))
    assert [e.get("step", e["type"]) for e in got] == [
        "read_message", "research", "assess", "report",
    ]  # fmt: skip


def test_stream_hides_unexpected_errors(monkeypatch):
    def broken(*_):
        yield "read_message", {}
        raise RuntimeError("secret detail")

    monkeypatch.setattr(pipeline, "stream", broken)
    response = client.post("/analyze/stream", json={"company": "Acme"})
    assert events(response)[-1]["type"] == "error"
    assert "secret" not in response.text


def test_rate_limit_covers_both_endpoints(monkeypatch):
    monkeypatch.setattr(pipeline, "run", lambda *_: REPORT)
    monkeypatch.setattr(pipeline, "stream", lambda *_: iter([("assess", {"report": REPORT})]))
    body = {"company": "Acme"}
    client.post("/analyze", json={})  # Invalid requests don't count.
    assert client.post("/analyze", json=body).status_code == 200
    assert client.post("/analyze/stream", json=body).status_code == 200
    for path in ("/analyze", "/analyze/stream"):
        response = client.post(path, json=body)
        assert response.status_code == 429
        assert "Try again in 24 hours" in response.json()["detail"]
        assert int(response.headers["retry-after"]) > 0
