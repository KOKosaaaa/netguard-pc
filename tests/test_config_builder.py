"""Tests for sing-box config generation."""
from __future__ import annotations

import json

from netguard.core.config_builder import (
    ALWAYS_PROXY_DOMAINS,
    DEFAULT_MTU,
    DEFAULT_STACK,
    DEFAULT_STRICT_ROUTE,
    build_config,
)
from netguard.core.parser import parse_single_uri


def _build(uri: str):
    p = parse_single_uri(uri)
    assert p is not None
    return p, build_config(p)


def test_anti_happ_defaults():
    """Critical: the whole point of NetGuard Desktop is to avoid Happ's mistakes."""
    _, cfg = _build("vless://u@host.example.com:443?security=reality&pbk=PK&sid=01&sni=vk.com#x")
    tun = cfg["inbounds"][0]
    assert tun["type"] == "tun"
    assert tun["mtu"] == DEFAULT_MTU == 1380
    assert tun["stack"] == DEFAULT_STACK == "system"
    assert tun["strict_route"] is DEFAULT_STRICT_ROUTE is False


def test_dns_through_proxy():
    """DNS for general traffic must go through the proxy, not direct - no ISP leak."""
    _, cfg = _build("vless://u@host.example.com:443#x")
    proxy_dns = next(s for s in cfg["dns"]["servers"] if s["tag"] == "proxy-dns")
    assert proxy_dns["detour"] == "proxy"
    assert proxy_dns["server"] == "1.1.1.1"
    assert proxy_dns["type"] == "https"
    assert cfg["dns"]["final"] == "proxy-dns"


def test_bootstrap_dns_direct():
    """Bootstrap DNS for the proxy server's hostname must be DIRECT (no detour)."""
    _, cfg = _build("vless://u@host.example.com:443#x")
    boot = next(s for s in cfg["dns"]["servers"] if s["tag"] == "bootstrap-dns")
    assert "detour" not in boot, "bootstrap DNS must NOT detour (chicken-and-egg)"
    assert boot["server"] == "1.1.1.1"
    assert cfg["route"]["default_domain_resolver"] == "bootstrap-dns"


def test_anthropic_domain_routed_via_proxy():
    _, cfg = _build("vless://u@host.example.com:443#x")
    rules = cfg["route"]["rules"]
    domain_rule = next(
        r for r in rules if "domain_suffix" in r and "anthropic.com" in r["domain_suffix"]
    )
    assert domain_rule["outbound"] == "proxy"
    for d in ("anthropic.com", "claude.ai", "openai.com", "github.com"):
        assert d in ALWAYS_PROXY_DOMAINS


def test_vless_reality_outbound():
    _, cfg = _build(
        "vless://uuid-1234@example.com:443"
        "?type=tcp&security=reality&fp=chrome&pbk=PKEY&sid=01"
        "&sni=vk.com&flow=xtls-rprx-vision#node"
    )
    out = cfg["outbounds"][0]
    assert out["type"] == "vless"
    assert out["tag"] == "proxy"
    assert out["server"] == "example.com"
    assert out["server_port"] == 443
    assert out["uuid"] == "uuid-1234"
    assert out["flow"] == "xtls-rprx-vision"
    assert out["tls"]["server_name"] == "vk.com"
    assert out["tls"]["reality"]["enabled"] is True
    assert out["tls"]["reality"]["public_key"] == "PKEY"
    assert out["tls"]["reality"]["short_id"] == "01"
    assert out["tls"]["utls"]["fingerprint"] == "chrome"
    # Reality with type=tcp -> no transport block
    assert "transport" not in out


def test_vless_ws_transport():
    _, cfg = _build(
        "vless://u@cdn.example.com:443?type=ws&path=%2Fws&host=front.example.com&security=tls&sni=front.example.com#wsnode"
    )
    out = cfg["outbounds"][0]
    assert out["transport"]["type"] == "ws"
    assert out["transport"]["path"] == "/ws"
    assert out["transport"]["headers"]["Host"] == "front.example.com"
    assert out["tls"]["enabled"] is True


def test_trojan_has_tls_by_default():
    _, cfg = _build("trojan://pwd@example.com:443?sni=example.com#trojan")
    out = cfg["outbounds"][0]
    assert out["type"] == "trojan"
    assert out["password"] == "pwd"
    assert out["tls"]["enabled"] is True
    assert out["tls"]["server_name"] == "example.com"


def test_shadowsocks_simple():
    import base64
    ui = base64.urlsafe_b64encode(b"aes-256-gcm:secret").decode().rstrip("=")
    _, cfg = _build(f"ss://{ui}@example.com:8388#ss")
    out = cfg["outbounds"][0]
    assert out["type"] == "shadowsocks"
    assert out["method"] == "aes-256-gcm"
    assert out["password"] == "secret"
    assert out["server_port"] == 8388
    # Shadowsocks has no TLS
    assert "tls" not in out


def test_hysteria2_obfs():
    _, cfg = _build("hy2://auth@hy.example.com:443?obfs=salamander&obfs-password=pp&sni=hy.example.com#hy")
    out = cfg["outbounds"][0]
    assert out["type"] == "hysteria2"
    assert out["password"] == "auth"
    assert out["obfs"]["type"] == "salamander"
    assert out["obfs"]["password"] == "pp"
    assert out["tls"]["alpn"] == ["h3"]


def test_config_serializes_to_json():
    """Sing-box only accepts JSON input, so the config must be JSON-serializable."""
    _, cfg = _build("vless://u@example.com:443?security=reality&pbk=PK&sid=01&sni=x.com#x")
    s = json.dumps(cfg, ensure_ascii=False, indent=2)
    assert len(s) > 100
    # Round-trip
    assert json.loads(s) == cfg


def test_clash_api_present_for_supervisor():
    """Supervisor reads stats from Clash API - must always be enabled."""
    _, cfg = _build("vless://u@example.com:443#x")
    assert cfg["experimental"]["clash_api"]["external_controller"].startswith("127.0.0.1:")


def test_private_ip_direct():
    _, cfg = _build("vless://u@example.com:443#x")
    rule = next(r for r in cfg["route"]["rules"] if r.get("ip_is_private"))
    assert rule["outbound"] == "direct"


def test_custom_mtu_override():
    p = parse_single_uri("vless://u@example.com:443#x")
    cfg = build_config(p, mtu=1420, stack="system", strict_route=False)
    assert cfg["inbounds"][0]["mtu"] == 1420
