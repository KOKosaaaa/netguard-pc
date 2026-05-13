"""SSRF guard ported from Android AddressValidator.

Rejects loopback, link-local, private, CGNAT, multicast, broadcast and
IPv4-mapped IPv6. Resolves numeric forms so 0x7f000001, 2130706433 etc.
cannot bypass the filter by alternate spelling.
"""
from __future__ import annotations

import ipaddress
import re


_HEX_IPV4 = re.compile(r"^0x[0-9a-fA-F]{1,8}$")
_DEC_IPV4 = re.compile(r"^\d{1,10}$")


class AddressRejected(ValueError):
    pass


def _try_numeric_ipv4(host: str) -> ipaddress.IPv4Address | None:
    if _HEX_IPV4.match(host):
        try:
            return ipaddress.IPv4Address(int(host, 16))
        except ValueError:
            return None
    if _DEC_IPV4.match(host):
        try:
            n = int(host)
            if 0 <= n <= 0xFFFFFFFF:
                return ipaddress.IPv4Address(n)
        except ValueError:
            return None
    return None


def _classify(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> str | None:
    if ip.is_loopback:
        return "loopback"
    if ip.is_link_local:
        return "link-local"
    if ip.is_private:
        return "private"
    if ip.is_multicast:
        return "multicast"
    if ip.is_unspecified:
        return "unspecified"
    if ip.is_reserved:
        return "reserved"
    if isinstance(ip, ipaddress.IPv4Address):
        # CGNAT 100.64.0.0/10
        if ipaddress.IPv4Address("100.64.0.0") <= ip <= ipaddress.IPv4Address("100.127.255.255"):
            return "CGNAT"
        # broadcast
        if int(ip) == 0xFFFFFFFF:
            return "broadcast"
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        # disallow ::ffff:X.X.X.X masquerading a private IPv4
        kind = _classify(ip.ipv4_mapped)
        if kind:
            return f"ipv4-mapped/{kind}"
    return None


def require_public_address(host: str) -> None:
    """Raise AddressRejected if `host` resolves (numerically) to a non-public address.

    Note: DNS resolution is intentionally NOT performed here - sing-box does that
    later inside the tunnel. We only catch the obvious local/private literal forms.
    """
    if not host:
        raise AddressRejected("empty host")
    h = host.strip()
    if h.lower() == "localhost":
        raise AddressRejected("loopback")

    # Strip brackets for IPv6
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]

    numeric_v4 = _try_numeric_ipv4(h)
    if numeric_v4 is not None:
        kind = _classify(numeric_v4)
        if kind:
            raise AddressRejected(f"{kind}: {host}")
        return

    # Try as IPv4/IPv6 literal
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        # Likely a domain - skip numeric checks
        return

    kind = _classify(ip)
    if kind:
        raise AddressRejected(f"{kind}: {host}")
