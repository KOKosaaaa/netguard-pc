"""Parser tests - mirrors the Android ProfileParser test suite."""
from __future__ import annotations

import base64

import pytest

from netguard.core.models import Protocol, SecurityType, TransportType
from netguard.core.parser import (
    parse_multiline,
    parse_single_uri,
    parse_subscription,
)


def test_vless_reality_full():
    uri = (
        "vless://7f119f5a-aaaa-bbbb-cccc-ddddeeeeffff@de1.kvpn.online:443"
        "?type=tcp&security=reality&fp=chrome&pbk=PUBKEY123&sid=2b23a3"
        "&sni=vk.com&flow=xtls-rprx-vision"
        "#DE1-Frankfurt"
    )
    p = parse_single_uri(uri)
    assert p is not None
    assert p.protocol == Protocol.VLESS
    assert p.address == "de1.kvpn.online"
    assert p.port == 443
    assert p.uuid == "7f119f5a-aaaa-bbbb-cccc-ddddeeeeffff"
    assert p.security == SecurityType.REALITY
    assert p.sni == "vk.com"
    assert p.public_key == "PUBKEY123"
    assert p.short_id == "2b23a3"
    assert p.flow == "xtls-rprx-vision"
    assert p.network == TransportType.TCP
    assert p.name == "DE1-Frankfurt"


def test_vless_ws_path_decoded():
    uri = (
        "vless://uuid@host.example.com:8443"
        "?type=ws&path=%2Fcustom%2Fws&host=cdn.example.com"
        "#node"
    )
    p = parse_single_uri(uri)
    assert p is not None
    assert p.network == TransportType.WS
    assert p.path == "/custom/ws"
    assert p.host == "cdn.example.com"


def test_trojan_basic():
    uri = "trojan://secretpass@server.example.com:443?sni=example.com#trojan-node"
    p = parse_single_uri(uri)
    assert p is not None
    assert p.protocol == Protocol.TROJAN
    assert p.password == "secretpass"
    assert p.sni == "example.com"
    assert p.security == SecurityType.TLS  # default for trojan


def test_shadowsocks_sip002():
    user_info = base64.urlsafe_b64encode(b"aes-256-gcm:supersecret").decode().rstrip("=")
    uri = f"ss://{user_info}@server.example.com:8388#ss-node"
    p = parse_single_uri(uri)
    assert p is not None
    assert p.protocol == Protocol.SHADOWSOCKS
    assert p.method == "aes-256-gcm"
    assert p.password == "supersecret"
    assert p.port == 8388


def test_hysteria2_with_obfs():
    uri = "hy2://authkey@hy.example.com:443?obfs=salamander&obfs-password=p1#hy2-node"
    p = parse_single_uri(uri)
    assert p is not None
    assert p.protocol == Protocol.HYSTERIA2
    assert p.hysteria_auth == "authkey"
    assert p.hysteria_obfs == "salamander"
    assert p.hysteria_obfs_password == "p1"


def test_reject_loopback():
    with pytest.raises(ValueError):
        parse_single_uri("vless://u@127.0.0.1:443#x")


def test_reject_private():
    with pytest.raises(ValueError):
        parse_single_uri("vless://u@10.0.0.1:443#x")


def test_reject_cgnat():
    with pytest.raises(ValueError):
        parse_single_uri("vless://u@100.64.0.1:443#x")


def test_reject_localhost_keyword():
    with pytest.raises(ValueError):
        parse_single_uri("vless://u@localhost:443#x")


def test_reject_hex_ipv4_localhost():
    with pytest.raises(ValueError):
        parse_single_uri("vless://u@0x7f000001:443#x")


def test_reject_decimal_ipv4_localhost():
    with pytest.raises(ValueError):
        parse_single_uri("vless://u@2130706433:443#x")


def test_unsupported_scheme_returns_none():
    assert parse_single_uri("wireguard://stuff") is None


def test_uri_too_long():
    big = "vless://u@x.com:443?" + ("a=1&" * 5000) + "#name"
    with pytest.raises(ValueError, match="too long"):
        parse_single_uri(big)


def test_parse_multiline_mixed():
    text = (
        "vless://u@a.example.com:443#one\n"
        "garbage\n"
        "trojan://p@b.example.com:443#two\n"
    )
    r = parse_multiline(text)
    assert len(r.profiles) == 2
    assert len(r.errors) == 1
    assert r.profiles[0].protocol == Protocol.VLESS
    assert r.profiles[1].protocol == Protocol.TROJAN


def test_parse_subscription_base64():
    plain = (
        "vless://u1@a.example.com:443#one\n"
        "vless://u2@b.example.com:443#two\n"
    )
    encoded = base64.b64encode(plain.encode()).decode()
    r = parse_subscription(encoded)
    assert len(r.profiles) == 2
    assert r.errors == []


def test_parse_subscription_plain_text_fallback():
    plain = "vless://u@host.example.com:443#node"
    r = parse_subscription(plain)
    assert len(r.profiles) == 1


def test_name_truncation():
    long_name = "A" * 500
    uri = f"vless://u@host.example.com:443#{long_name}"
    p = parse_single_uri(uri)
    assert p is not None
    assert len(p.name) == 256


def test_ipv6_literal_public():
    uri = "vless://u@[2606:4700:4700::1111]:443#ipv6"
    p = parse_single_uri(uri)
    assert p is not None
    assert p.address == "2606:4700:4700::1111"
    assert p.port == 443


def test_ipv6_literal_private_rejected():
    with pytest.raises(ValueError):
        parse_single_uri("vless://u@[::1]:443#x")
