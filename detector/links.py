"""Find links in a message and explain what is wrong with them. No network access."""
import ipaddress
import re
from dataclasses import asdict, dataclass, field
from typing import List, Optional
from urllib.parse import urlsplit

import tldextract

from .brands import BRANDS

_extract = tldextract.TLDExtract(
    suffix_list_urls=(),  # use the bundled list: no download at run time
    include_psl_private_domains=True,  # each vercel.app or web.app site has its own owner
    extra_suffixes=("bank.in", "fin.in"),  # regulated zones: the owner is one level below
)
_URL = re.compile(
    r"(?:https?://|www\.)[^\s<>\"']+"
    r"|(?<![\w@.-])(?:[a-z0-9-]+\.)+[a-z]{2,24}(?:/[^\s<>\"']*)?(?![\w@])", re.I)
SHORTENERS = frozenset("bit.ly tinyurl.com t.co cutt.ly is.gd rb.gy ow.ly shorturl.at tiny.cc rebrand.ly".split())
# Cyrillic and Greek letters that look like Latin ones, and digits used as letters.
_LOOKALIKE = str.maketrans("аеорсухіјѕԁһӏοαν01358", "aeopcyxijsdhloavolesb")


@dataclass
class Reason:
    code: str
    part: str  # the exact text in the link that caused this reason
    detail: str
    strength: int  # 1 weak, 2 clear, 3 strong


@dataclass
class LinkReport:
    url: str
    start: int
    end: int
    host: str = ""
    owner_domain: str = ""  # the domain somebody registered, i.e. who really runs the site
    official_brand: Optional[str] = None
    reasons: List[Reason] = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def find_links(text: str):
    """Yield (url, start, end). Bare names count only when they end in a real suffix."""
    for match in _URL.finditer(text):
        url = match[0].rstrip(".,;:!?)]}'\"…।")
        if not re.match(r"https?://|www\.", url, re.I) and not _extract(url).suffix:
            continue
        yield url, match.start(), match.start() + len(url)


def _skeleton(label: str) -> str:
    label = label.lower().translate(_LOOKALIKE).replace("rn", "m").replace("vv", "w")
    return label.replace("i", "l")


def _one_edit_apart(a: str, b: str) -> bool:
    """True for one insertion, deletion, substitution or swap of neighbours."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                  and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    if len(a) > len(b):
        a, b = b, a
    i = next((i for i in range(len(a)) if a[i] != b[i]), len(a))
    return a[i:] == b[i + 1:]


def _decode(host: str) -> str:
    labels = []
    for label in host.split("."):
        if label.startswith("xn--"):
            try:
                label = label[4:].encode("ascii").decode("punycode")
            except UnicodeError:
                pass
        labels.append(label)
    return ".".join(labels)


def _official(owner: str) -> Optional[str]:
    for brand in BRANDS:
        if owner in brand.domains:
            return brand.name
    if re.fullmatch(r"google\.(?:com?\.)?[a-z]{2}", owner) and not owner.endswith((".tk", ".ml", ".ga", ".cf", ".gq")):
        return "Google"  # Google runs a site for almost every country
    return "a registered Indian bank" if owner.endswith(".bank.in") else None


def _imitates(name: str, owner_label: str):
    """Return (brand, matched text, how) for the part of a host before its public suffix."""
    pieces = [p for p in re.split(r"[.-]", name) if p]
    for brand in BRANDS:
        for token in brand.tokens:
            for piece in pieces:
                if piece == token or (not brand.exact and token in piece):
                    return brand, piece, "name"
                if len(token) >= 5 and piece != token and _skeleton(piece) == _skeleton(token):
                    return brand, piece, "lookalike"
            if not brand.exact and len(token) >= 5 and _one_edit_apart(owner_label, token):
                return brand, owner_label, "misspelling"
    return None


def inspect(url: str, start: int = 0, end: int = 0) -> LinkReport:
    report = LinkReport(url, start, end or start + len(url))
    try:
        parts = urlsplit(url if re.match(r"[a-z][a-z0-9+.-]*://", url, re.I) else "http://" + url)
        raw_host, port = (parts.hostname or "").rstrip("."), parts.port
    except ValueError:
        report.reasons.append(Reason("malformed", url, "This link is not written correctly.", 2))
        return report
    host = report.host = _decode(raw_host)
    add = lambda *args: report.reasons.append(Reason(*args))

    if "@" in parts.netloc:
        add("hidden_destination", parts.netloc,
            f"Everything before the @ is ignored. This link really opens {host}.", 3)
    try:
        ipaddress.ip_address(raw_host)
        report.owner_domain = host
        add("ip_address", host, "It opens a bare number address instead of a named website.", 3)
        return report
    except ValueError:
        pass

    found = _extract(host)
    owner = report.owner_domain = ".".join(p for p in (found.domain, found.suffix) if p)
    report.official_brand = _official(owner)
    if report.official_brand:
        return report

    match = _imitates(".".join(p for p in (found.subdomain, found.domain) if p), found.domain)
    if match:
        brand, piece, how = match
        real = sorted(d for d in brand.domains if d.endswith("in")) or sorted(brand.domains)
        what = {"name": f"It uses the name of {brand.name}",
                "lookalike": f"It swaps letters to look like {brand.name}",
                "misspelling": f"It is one letter away from {brand.name}"}[how]
        add("brand_" + how, piece,
            f"{what}, but the site belongs to {owner}. The real one is {real[0]}.", 3)
    if not host.isascii() and not (match and match[2] == "lookalike"):
        add("unusual_letters", host, "The address uses letters from another alphabet.", 1)
    if owner in SHORTENERS:
        add("shortener", owner, "A short link hides where it really goes.", 1)
    if found.is_private and not match:
        add("free_hosting", owner, "Anyone can put a page on this free hosting service.", 1)
    if port not in (None, 80, 443):
        add("odd_port", f":{port}", "Normal websites do not need a port number in the link.", 1)
    if host.count("-") >= 3:
        add("many_hyphens", host, "Long names joined with hyphens are common in throwaway sites.", 1)
    return report


def inspect_text(text: str) -> List[LinkReport]:
    return [inspect(*found) for found in find_links(text)]
