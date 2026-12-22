"""Optional online look-ups for a link: when its domain was registered and where it leads.

A server that opens links chosen by strangers can be tricked into calling private
machines (SSRF). So every hop is resolved first, every address must be public, and the
connection goes to that exact checked address. Only headers are read.
"""
import http.client
import ipaddress
import json
import socket
import ssl
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

MAX_HOPS, TIMEOUT = 5, 4


class Blocked(Exception):
    """The address may not be opened."""


def public_address(host: str, port: int) -> str:
    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        raise Blocked("The website name does not exist or did not answer.") from None
    for address in found:
        ip = ipaddress.ip_address(address.split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise Blocked("The link points to a private address.")
    return sorted(found, key=lambda a: ":" in a)[0]


def _head(url: str):
    """One request to a checked address. Returns (status, location)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Blocked("Only web links are opened.")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    if port not in (80, 443):
        raise Blocked("The link uses an unusual port.")
    sock = socket.create_connection((public_address(parts.hostname, port), port), timeout=TIMEOUT)
    try:
        if parts.scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=parts.hostname)
        connection = http.client.HTTPConnection(parts.hostname, port, timeout=TIMEOUT)
        connection.sock = sock
        target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        connection.request("HEAD", target, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
        response = connection.getresponse()
        return response.status, response.getheader("Location")
    finally:
        sock.close()


def follow(url: str) -> dict:
    hops = [url if "://" in url else "http://" + url]
    try:
        while len(hops) <= MAX_HOPS:
            status, location = _head(hops[-1])
            if status not in (301, 302, 303, 307, 308) or not location:
                return dict(status="ok", hops=hops, final=hops[-1])
            hops.append(urljoin(hops[-1], location))
        return dict(status="unknown", hops=hops, final=None, detail="It keeps redirecting.")
    except Blocked as reason:
        return dict(status="unknown", hops=hops, final=None, detail=str(reason))
    except (OSError, http.client.HTTPException, ValueError):
        return dict(status="unknown", hops=hops, final=None, detail="The website did not answer properly.")


def domain_age(domain: str) -> dict:
    """Days since registration, from the registry's public RDAP record."""
    try:
        request = urllib.request.Request(f"https://rdap.org/domain/{domain.encode('idna').decode()}",
                                         headers={"Accept": "application/rdap+json", "User-Agent": "scam-detector"})
        with urllib.request.urlopen(request, timeout=TIMEOUT + 2) as response:
            events = json.loads(response.read(500_000)).get("events", [])
        date = next(e["eventDate"] for e in events if e.get("eventAction") == "registration")
        born = datetime.fromisoformat(date.replace("Z", "+00:00"))
        born = born if born.tzinfo else born.replace(tzinfo=timezone.utc)
        return dict(status="ok", days=(datetime.now(timezone.utc) - born).days, registered=born.date().isoformat())
    except (OSError, ValueError, StopIteration, KeyError, UnicodeError):
        return dict(status="unknown", days=None, registered=None)
