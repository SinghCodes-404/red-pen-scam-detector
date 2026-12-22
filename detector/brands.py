"""Brands that scammers imitate, with the domains they really own.

The Indian domains were checked on 2026-12-22 by opening them and noting where
they redirect. Banks have moved to `.bank.in`, a zone the regulator restricts to
banks, so every name under it is treated as official in `links.py`.

`exact` brands have short or everyday names ("apple", "sbi"). They only count when
the name stands alone between dots or hyphens, never inside a longer word.
"""
from typing import NamedTuple


class Brand(NamedTuple):
    name: str
    tokens: tuple
    domains: frozenset
    exact: bool = False


def _b(name, tokens, domains, exact=False):
    return Brand(name, tuple(tokens.split()), frozenset(domains.split()), exact)


BRANDS = (
    _b("State Bank of India", "onlinesbi sbiyono yonosbi", "sbi.bank.in onlinesbi.sbi onlinesbi.com sbi.co.in"),
    _b("State Bank of India", "sbi yono", "sbi.bank.in onlinesbi.sbi onlinesbi.com sbi.co.in", True),
    _b("HDFC Bank", "hdfcbank hdfc", "hdfc.bank.in hdfcbank.com hdfc.com"),
    _b("ICICI Bank", "icicibank icici", "icici.bank.in icicibank.com"),
    _b("Axis Bank", "axisbank", "axis.bank.in axisbank.com"),
    _b("Kotak Mahindra Bank", "kotakbank kotak", "kotak.bank.in kotak.com", True),
    _b("Punjab National Bank", "pnbindia", "pnb.bank.in pnbindia.in"),
    _b("Bank of Baroda", "bankofbaroda", "bankofbaroda.bank.in bankofbaroda.in"),
    _b("Paytm", "paytm", "paytm.com paytm.in"),
    _b("PhonePe", "phonepe", "phonepe.com"),
    _b("India Post", "indiapost", "indiapost.gov.in"),
    _b("Blue Dart", "bluedart", "bluedart.com"),
    _b("Delhivery", "delhivery", "delhivery.com"),
    _b("IRCTC", "irctc", "irctc.co.in irctc.com"),
    _b("Flipkart", "flipkart", "flipkart.com"),
    _b("Amazon", "amazon", "amazon.com amazon.in amazon.co.uk amazon.de amazon.ca amazon.fr amazon.co.jp amazonaws.com", True),
    _b("PayPal", "paypal", "paypal.com paypal.me"),
    _b("Google", "google gmail", "google.com google.co.in google.co.uk gmail.com goo.gl", True),
    _b("Microsoft", "microsoft", "microsoft.com microsoftonline.com"),
    _b("Apple", "apple icloud", "apple.com apple.com.cn icloud.com", True),
    _b("Facebook", "facebook", "facebook.com fb.com"),
    _b("Instagram", "instagram", "instagram.com"),
    _b("WhatsApp", "whatsapp", "whatsapp.com wa.me whatsapp.net"),
    _b("Netflix", "netflix", "netflix.com"),
)
