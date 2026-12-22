import pytest

from detector import live
from detector.tactics import find_tactics


def codes(text):
    return {t.code for t, _, _ in find_tactics(text)}


@pytest.mark.parametrize("text, code", [
    ("Please share the OTP you received to cancel the payment", "asks_secret"),
    ("Aapko jo OTP aaya hai wo bhej dijiye", "asks_secret"),
    ("कृपया ओटीपी बताएं", "asks_secret"),
    ("Install AnyDesk so our engineer can fix it", "remote_access"),
    ("You are under digital arrest. Stay on the call", "digital_arrest"),
    ("Your SBI YONO account will be blocked today", "threat"),
    ("Aapka bijli connection aaj raat kat diya jayega", "threat"),
    ("Update your PAN details here", "asks_details"),
    ("Pay a redelivery fee of Rs 25", "pay_to_receive"),
    ("Congratulations, you have won 25 lakh", "prize"),
    ("Earn Rs 5000 daily from home", "easy_job"),
    ("Hi mum, my phone broke", "new_number"),
])
def test_tricks_are_found(text, code):
    assert code in codes(text)


@pytest.mark.parametrize("text", [
    "123456 is your OTP. Do not share it with anyone.", "Never share your OTP or PIN with anyone, says SBI",
    "OTP kisi ko na batayen", "अपना ओटीपी किसी को न बताएं", "Bank will never ask you to share your OTP",
    "Can you send me the notes from class?", "Lunch tomorrow?",
])
def test_genuine_warnings_are_not_flagged(text):
    assert "asks_secret" not in codes(text) and not any(t.strength == 3 for t, _, _ in find_tactics(text))


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost/", "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://2130706433/", "http://0.0.0.0/", "file:///etc/passwd",
    "http://example.com:22/", "http://192.168.122.1/", "http://100.64.0.1/",
])
def test_private_addresses_are_never_opened(url, monkeypatch):
    def no_connection(*args, **kwargs):
        raise AssertionError("a connection was attempted")
    monkeypatch.setattr(live.socket, "create_connection", no_connection)
    assert live.follow(url)["status"] == "unknown"


def test_every_redirect_hop_is_checked(monkeypatch):
    opened = []

    def head(url):
        opened.append(url)
        if "127.0.0.1" in url:
            live.public_address("127.0.0.1", 80)
        return 302, "http://127.0.0.1/admin"
    monkeypatch.setattr(live, "_head", head)
    result = live.follow("http://short.example/x")
    assert result["status"] == "unknown" and "private" in result["detail"] and len(opened) == 2


def test_redirect_loops_end(monkeypatch):
    monkeypatch.setattr(live, "_head", lambda url: (302, "/again"))
    assert live.follow("http://loop.example/")["status"] == "unknown"
