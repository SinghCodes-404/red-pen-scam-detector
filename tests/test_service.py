"""Behaviour of the whole app. Needs the trained models."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).parents[1]
pytestmark = pytest.mark.skipif(not (ROOT / "models/links.joblib").exists(), reason="models are not trained yet")
EXAMPLES = json.loads((ROOT / "tests/examples.json").read_text())


@pytest.fixture(scope="module")
def client():
    from server.main import app
    with TestClient(app) as found:
        yield found


@pytest.fixture(autouse=True)
def fresh_limit():
    from server.main import recent
    recent.clear()


def check(client, text, **more):
    response = client.post("/api/check", json={"text": text, **more})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("text", EXAMPLES["scam"])
def test_scams_get_a_warning(client, text):
    assert check(client, text)["level"] != "clear"


@pytest.mark.parametrize("text", EXAMPLES["normal"])
def test_normal_messages_are_never_called_scams(client, text):
    assert check(client, text)["level"] != "scam"


def test_every_reason_quotes_the_message(client):
    text = "🎉 Dear customer, your SBI account is blocked. Share the OTP at http://sbi-kyc.xyz now"
    result = check(client, text)
    assert result["level"] == "scam" and result["reasons"]
    for reason in result["reasons"] + result["more_reasons"]:
        assert reason["quote"] and text[reason["start"]:reason["end"]] == reason["quote"]


def test_nothing_goes_online_unless_asked(client, monkeypatch):
    from detector import live

    def fail(*args, **kwargs):
        raise AssertionError("went online")
    monkeypatch.setattr(live, "follow", fail)
    monkeypatch.setattr(live, "domain_age", fail)
    check(client, "see http://sbi-kyc.xyz/a")


def test_a_failed_look_up_is_unknown_and_not_reassuring(client, monkeypatch):
    from detector import live
    monkeypatch.setattr(live, "follow", lambda url: dict(status="unknown", hops=[url], final=None, detail="No answer."))
    monkeypatch.setattr(live, "domain_age", lambda d: dict(status="unknown", days=None, registered=None))
    before = check(client, "see http://sbi-kyc.xyz/a")
    after = check(client, "see http://sbi-kyc.xyz/a", look_up=True)
    assert after["points"] == before["points"] and after["links"][0]["age"]["status"] == "unknown"


def test_a_new_website_adds_a_reason(client, monkeypatch):
    from detector import live
    monkeypatch.setattr(live, "follow", lambda url: dict(status="ok", hops=[url], final=url))
    monkeypatch.setattr(live, "domain_age", lambda d: dict(status="ok", days=5, registered="2026-12-17"))
    assert "new_domain" in {r["code"] for r in check(client, "see http://some-shop.example.com/a", look_up=True)["reasons"]}


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "   "}, {"text": "a" * 5001}])
def test_bad_requests_are_refused(client, body):
    assert client.post("/api/check", json=body).status_code == 422


def test_odd_text_does_not_crash(client):
    for text in ["?", "\u200b", "http://", "😀" * 50, "xn--", "a" * 5000, "\n\n.", "http://[::1"]:
        check(client, text)


def test_too_many_checks_are_slowed_down(client, monkeypatch):
    import server.main
    monkeypatch.setattr(server.main, "PER_MINUTE", 2)
    codes = [client.post("/api/check", json={"text": "hi there"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_visitors_behind_the_host_are_counted_apart(client, monkeypatch):
    import server.main
    monkeypatch.setattr(server.main, "PER_MINUTE", 1)
    ask = lambda address: client.post("/api/check", json={"text": "hello there"}, headers={"x-forwarded-for": address}).status_code
    assert [ask("1.1.1.1"), ask("2.2.2.2")] == [200, 429]  # not on Vercel: the header could be made up
    server.main.recent.clear()
    monkeypatch.setenv("VERCEL", "1")
    assert [ask("1.1.1.1"), ask("2.2.2.2"), ask("1.1.1.1")] == [200, 200, 429]
