"""sing-box config builder. Generates JSON config from a ServerProfile.

Anti-Happ defaults (see PREP.md section 1):
- MTU 1380 (not 1500)        -> no Reality fragmentation
- stack=system (not gvisor)  -> no aggressive keepalive on SSE
- strict_route=false         -> survives Wi-Fi <-> Ethernet handover
- DNS over the proxy         -> no ISP DNS leak
- Explicit domain routes for anthropic/claude/openai/github
"""
from __future__ import annotations

from typing import Any

from .models import Protocol, SecurityType, ServerProfile, TransportType

DEFAULT_MTU = 1380
DEFAULT_STACK = "system"
DEFAULT_STRICT_ROUTE = False
DEFAULT_CLASH_API_PORT = 9090

# Domains we always force through the proxy, regardless of geo rules.
ALWAYS_PROXY_DOMAINS = (
    "anthropic.com",
    "claude.ai",
    "openai.com",
    "chatgpt.com",
    "github.com",
    "githubusercontent.com",
    "githubassets.com",
)


def build_config(
    profile: ServerProfile,
    *,
    mtu: int = DEFAULT_MTU,
    stack: str = DEFAULT_STACK,
    strict_route: bool = DEFAULT_STRICT_ROUTE,
    clash_api_port: int = DEFAULT_CLASH_API_PORT,
    log_level: str = "info",
    log_file: str | None = None,
    include_tun: bool = True,
    mixed_port: int = 12080,
) -> dict[str, Any]:
    outbound = _build_outbound(profile)

    inbounds: list[dict[str, Any]] = []
    if include_tun:
        # sing-box 1.13 removed sniff, sniff_override_destination,
        # domain_strategy from inbound config. They live in route rule
        # actions now (see _build_route below where {"action": "sniff"}
        # is the first rule).
        inbounds.append(
            {
                "type": "tun",
                "tag": "tun-in",
                "interface_name": "NetGuardTun",
                "address": ["172.19.0.1/30", "fdfe:dcba:9876::1/126"],
                "mtu": mtu,
                "auto_route": True,
                "strict_route": strict_route,
                "stack": stack,
            }
        )
    inbounds.append(
        {
            "type": "mixed",
            "tag": "mixed-in",
            "listen": "127.0.0.1",
            "listen_port": mixed_port,
        }
    )

    return {
        "log": {
            "level": log_level,
            "timestamp": True,
            **({"output": log_file} if log_file else {}),
        },
        "dns": _build_dns(),
        "inbounds": inbounds,
        "outbounds": [
            outbound,
            {"type": "direct", "tag": "direct"},
        ],
        "route": _build_route(),
        "experimental": {
            "clash_api": {
                "external_controller": f"127.0.0.1:{clash_api_port}",
                "default_mode": "rule",
            },
            "cache_file": {"enabled": True},
        },
    }


def _build_dns() -> dict[str, Any]:
    # sing-box 1.12+ DNS format. See: https://sing-box.sagernet.org/configuration/dns/server/
    #
    # proxy-dns: DoH via Cloudflare through the tunnel (general traffic, no ISP leak)
    # bootstrap-dns: DoH via Cloudflare DIRECT (no detour).
    #   This is the resolver used for the proxy server's own hostname.
    #   We deliberately do NOT use `type: local` (sing-box internal resolver fails
    #   on some Windows setups - empirically observed timing out on s2.kvpn.online
    #   even though socket.gethostbyname works) and not custom UDP 53 (ISP throttle).
    #   1.1.1.1 is a numeric IP so the DoH connection needs no DNS itself.
    return {
        "servers": [
            {
                "type": "https",
                "tag": "proxy-dns",
                "server": "1.1.1.1",
                "detour": "proxy",
            },
            {
                "type": "udp",
                "tag": "bootstrap-dns",
                "server": "1.1.1.1",
            },
        ],
        "rules": [
            {"clash_mode": "direct", "server": "bootstrap-dns"},
            {"clash_mode": "global", "server": "proxy-dns"},
        ],
        "final": "proxy-dns",
        "strategy": "ipv4_only",
        "disable_cache": False,
        "disable_expire": False,
    }


def _build_route() -> dict[str, Any]:
    # sing-box 1.13 removed the `dns` outbound. DNS is now hijacked via a rule action.
    # default_domain_resolver is required since 1.12 for outbound dial DNS.
    return {
        "auto_detect_interface": True,
        "final": "proxy",
        # Bootstrap resolver = bootstrap-dns (direct DoH 1.1.1.1).
        # proxy-dns is used for general traffic via DNS rules, but routing
        # the proxy server's own hostname through proxy-dns is chicken-and-egg.
        "default_domain_resolver": "bootstrap-dns",
        "rules": [
            {"action": "sniff"},
            {"protocol": "dns", "action": "hijack-dns"},
            {"ip_is_private": True, "outbound": "direct"},
            {"domain_suffix": list(ALWAYS_PROXY_DOMAINS), "outbound": "proxy"},
            {"clash_mode": "direct", "outbound": "direct"},
            {"clash_mode": "global", "outbound": "proxy"},
        ],
    }


def _build_outbound(p: ServerProfile) -> dict[str, Any]:
    if p.protocol == Protocol.VLESS:
        out = _build_vless(p)
    elif p.protocol == Protocol.VMESS:
        out = _build_vmess(p)
    elif p.protocol == Protocol.TROJAN:
        out = _build_trojan(p)
    elif p.protocol == Protocol.SHADOWSOCKS:
        out = _build_shadowsocks(p)
    elif p.protocol == Protocol.HYSTERIA2:
        out = _build_hysteria2(p)
    else:
        raise ValueError(f"Unsupported protocol: {p.protocol}")
    return out


def _tls_block(p: ServerProfile) -> dict[str, Any] | None:
    if p.security == SecurityType.NONE:
        return None

    tls: dict[str, Any] = {
        "enabled": True,
        "server_name": p.sni or p.address,
        "insecure": p.allow_insecure,
    }
    if p.alpn:
        tls["alpn"] = [a.strip() for a in p.alpn.split(",") if a.strip()]
    if p.fingerprint:
        tls["utls"] = {"enabled": True, "fingerprint": p.fingerprint or "chrome"}
    else:
        tls["utls"] = {"enabled": True, "fingerprint": "chrome"}

    if p.security == SecurityType.REALITY:
        tls["reality"] = {
            "enabled": True,
            "public_key": p.public_key,
            "short_id": p.short_id,
        }
    return tls


def _transport_block(p: ServerProfile) -> dict[str, Any] | None:
    n = p.network
    if n == TransportType.TCP:
        return None
    if n == TransportType.WS:
        block: dict[str, Any] = {"type": "ws", "path": p.path or "/"}
        if p.host:
            block["headers"] = {"Host": p.host}
        return block
    if n == TransportType.GRPC:
        return {"type": "grpc", "service_name": p.service_name}
    if n == TransportType.HTTP_UPGRADE:
        block = {"type": "httpupgrade", "path": p.path or "/"}
        if p.host:
            block["host"] = p.host
        return block
    if n == TransportType.H2:
        block = {"type": "http", "path": p.path or "/"}
        if p.host:
            block["host"] = [h.strip() for h in p.host.split(",") if h.strip()]
        return block
    if n == TransportType.QUIC:
        return {"type": "quic"}
    return None


def _build_vless(p: ServerProfile) -> dict[str, Any]:
    out: dict[str, Any] = {
        "type": "vless",
        "tag": "proxy",
        "server": p.address,
        "server_port": p.port,
        "uuid": p.uuid,
    }
    if p.flow:
        out["flow"] = p.flow
    tls = _tls_block(p)
    if tls is not None:
        out["tls"] = tls
    tr = _transport_block(p)
    if tr is not None:
        out["transport"] = tr
    return out


def _build_vmess(p: ServerProfile) -> dict[str, Any]:
    out: dict[str, Any] = {
        "type": "vmess",
        "tag": "proxy",
        "server": p.address,
        "server_port": p.port,
        "uuid": p.uuid,
        "alter_id": p.alter_id,
        "security": p.encryption or "auto",
    }
    tls = _tls_block(p)
    if tls is not None:
        out["tls"] = tls
    tr = _transport_block(p)
    if tr is not None:
        out["transport"] = tr
    return out


def _build_trojan(p: ServerProfile) -> dict[str, Any]:
    out: dict[str, Any] = {
        "type": "trojan",
        "tag": "proxy",
        "server": p.address,
        "server_port": p.port,
        "password": p.password,
    }
    tls = _tls_block(p) or {"enabled": True, "server_name": p.sni or p.address, "insecure": p.allow_insecure}
    out["tls"] = tls
    tr = _transport_block(p)
    if tr is not None:
        out["transport"] = tr
    return out


def _build_shadowsocks(p: ServerProfile) -> dict[str, Any]:
    return {
        "type": "shadowsocks",
        "tag": "proxy",
        "server": p.address,
        "server_port": p.port,
        "method": p.method,
        "password": p.password,
    }


def _build_hysteria2(p: ServerProfile) -> dict[str, Any]:
    out: dict[str, Any] = {
        "type": "hysteria2",
        "tag": "proxy",
        "server": p.address,
        "server_port": p.port,
        "password": p.hysteria_auth,
    }
    if p.hysteria_obfs:
        out["obfs"] = {"type": p.hysteria_obfs, "password": p.hysteria_obfs_password}
    out["tls"] = {
        "enabled": True,
        "server_name": p.sni or p.address,
        "insecure": p.allow_insecure,
        "alpn": ["h3"],
    }
    return out
