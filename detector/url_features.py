"""Numbers that describe a link, mostly its domain. Used in training and in live checks."""
import math
import re
from collections import Counter, namedtuple
from urllib.parse import urlsplit

from .links import _extract, inspect

Parts = namedtuple("Parts", "host name owner owner_label suffix private path query")
RISKY_ENDINGS = frozenset("xyz top club online site icu gq ml cf tk ga buzz info pw cc vip live shop click cfd sbs "
                          "bond rest lol cyou help support store fun monster quest today life world ink".split())


def split_url(url):
    """Return the parts of a link without scheme and "www.", or None if it is unusable."""
    try:
        parts = urlsplit(url if re.match(r"[a-z][a-z0-9+.-]*://", url, re.I) else "http://" + url)
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return None
    host = re.sub(r"^www\d?\.", "", host)
    if not host:
        return None
    found = _extract(host)
    owner = ".".join(p for p in (found.domain, found.suffix) if p) or host
    name = ".".join(p for p in (found.subdomain, found.domain) if p)
    return Parts(host, name, owner, found.domain, found.suffix, found.is_private, parts.path.rstrip("/"), parts.query)


def host_text(url):
    parts = split_url(url)
    return f"^{parts.host}$" if parts else ""


def _entropy(text):
    return -sum(n / len(text) * math.log2(n / len(text)) for n in Counter(text).values()) if text else 0.0


def _longest(pattern, text):
    return max((len(m) for m in re.findall(pattern, text)), default=0)


def features(url):
    p = split_url(url)
    if p is None:
        p = Parts("", "", "", "", "", False, "", "")
    codes = {r.code for r in inspect(p.host).reasons} if p.host else set()
    label, last = p.owner_label, p.suffix.rsplit(".", 1)[-1]
    size = max(len(label), 1)
    return {
        "host_length": len(p.host), "label_length": len(label),
        "subdomains": p.name.count("."), "hyphens": p.name.count("-"),
        "digit_share": sum(c.isdigit() for c in label) / size,
        "vowel_share": sum(c in "aeiou" for c in label) / size,
        "longest_consonants": _longest(r"[bcdfghjklmnpqrstvwxz]+", label),
        "longest_digits": _longest(r"\d+", p.name),
        "label_entropy": _entropy(label),
        "suffix_length": len(p.suffix), "suffix_parts": p.suffix.count(".") + bool(p.suffix),
        "ending_com": last == "com", "ending_org_edu_gov": last in ("org", "edu", "gov"),
        "ending_country": len(last) == 2, "ending_risky": last in RISKY_ENDINGS,
        "free_hosting": p.private,
        "brand_trick": any(c.startswith("brand_") for c in codes), "shortener": "shortener" in codes,
        "ip_address": "ip_address" in codes, "foreign_letters": not p.host.isascii() or "xn--" in p.host,
        "path_depth": p.path.count("/"), "path_length": min(len(p.path), 200),
        "path_digit_share": sum(c.isdigit() for c in p.path) / max(len(p.path), 1),
        "path_script": bool(re.search(r"\.(?:php|html?|aspx?|cgi)$", p.path, re.I)),
        "path_login_words": bool(re.search(r"login|verify|signin|secure|account|update|confirm|wallet|kyc|webscr", p.path, re.I)),
        "query_values": p.query.count("="),
    }
