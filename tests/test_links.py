import pytest

from detector.links import find_links, inspect, inspect_text


def codes(url):
    return {r.code for r in inspect(url).reasons}


@pytest.mark.parametrize("url", [
    "https://sbi.bank.in/", "https://www.onlinesbi.sbi", "https://netbanking.hdfcbank.com/login",
    "https://www.indiapost.gov.in/", "https://amazon.in/dp/B08", "https://github.com/login",
    "https://pineapple-recipes.com", "https://purchase.example.org", "https://sbinfotech.example.com",
    "https://en.wikipedia.org/wiki/PayPal", "https://www.google.co.id/patents", "https://www.onlinesbi.com/",
])
def test_genuine_sites_raise_nothing(url):
    assert codes(url) == set()


@pytest.mark.parametrize("url, code", [
    ("https://paypa1.com", "brand_lookalike"),
    ("http://sbi-kyc-update.xyz/verify", "brand_name"),
    ("https://indiapostyt.vip/x", "brand_name"),
    ("https://hdfcbank.com.secure-login.top", "brand_name"),
    ("https://sbi.bank.in.kyc-help.com", "brand_name"),
    ("https://patym.com", "brand_misspelling"),
    ("https://paytm-kyc.vercel.app", "brand_name"),
    ("https://раураl.com", "brand_lookalike"),
    ("https://xn--l-7sba6dbr.com", "brand_lookalike"),
    ("http://185.220.101.4/login", "ip_address"),
    ("https://www.google.com@evil.example/", "hidden_destination"),
    ("https://bit.ly/3xYz", "shortener"),
    ("https://google.tk/", "brand_name"),
])
def test_tricks_are_named(url, code):
    assert code in codes(url)


def test_owner_domain_is_the_part_somebody_registered():
    assert inspect("https://hdfcbank.com.secure-login.top/a").owner_domain == "secure-login.top"
    assert inspect("https://paytm-kyc.vercel.app").owner_domain == "paytm-kyc.vercel.app"
    assert inspect("https://sbi.bank.in/x").owner_domain == "sbi.bank.in"


def test_links_are_found_where_they_stand():
    text = "Pay at sbi-kyc.xyz/a, or see https://www.sbi.bank.in. Mail me@site.com, costs Rs.500, e.g. now"
    found = list(find_links(text))
    assert [f[0] for f in found] == ["sbi-kyc.xyz/a", "https://www.sbi.bank.in"]
    assert all(text[s:e] == url for url, s, e in found)


def test_bad_input_never_raises():
    for text in ["", "http://", "http://[::1", "https://a:99999/", "http://..", "xn--.com", "@@@"]:
        inspect_text(text)
        inspect(text)
