"""Bounded fetcher for official public sources (disabled by default).

Allowlisted HTTPS hosts only, no redirects off the allowlist, no private/loopback addresses, timeouts, size cap,
identifies as a generic client. Content is treated as untrusted data and always validated before use.
"""
import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings

ALLOWED_HOSTS = {"travel.state.gov", "www.uscis.gov", "uscis.gov"}
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT = httpx.Timeout(15.0, connect=5.0)


class FetchBlocked(Exception):
    pass


def _check_url(url: str, resolve: bool = True) -> None:
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname or u.hostname.lower() not in ALLOWED_HOSTS or u.port not in (None, 443):
        raise FetchBlocked(f"host not allowed: {u.hostname}")
    if u.username or u.password:
        raise FetchBlocked("credentials in URL are not allowed")
    if not resolve:
        return
    for info in socket.getaddrinfo(u.hostname, 443, proto=socket.IPPROTO_TCP):
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise FetchBlocked("resolved to a non-public address")


def fetch(url: str, *, transport: httpx.BaseTransport | None = None, resolve: bool = True) -> bytes:
    if not get_settings().source_fetch_enabled and transport is None:
        raise FetchBlocked("automatic source fetching is disabled; use the administrator import")
    _check_url(url, resolve)
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False, transport=transport,
                      headers={"user-agent": "VisaBridge-source-monitor/1.0"}) as c:
        r = c.get(url)
        if r.is_redirect:
            raise FetchBlocked("redirects are not followed")
        r.raise_for_status()
        if len(r.content) > MAX_BYTES:
            raise FetchBlocked("response too large")
        return r.content
