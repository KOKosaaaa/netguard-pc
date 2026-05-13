"""URI parser for VPN profiles, ported from Android ProfileParser.kt.

Behaviour MUST stay byte-compatible with the Android NetGuard parser
so existing kvpn / voice subscriptions on api.kvpn.online keep working
with NetGuard Desktop without server-side changes.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
from urllib.parse import unquote

from .models import (
    ParseResult,
    Protocol,
    SecurityType,
    ServerProfile,
    TransportType,
)
from .validators import AddressRejected, require_public_address

log = logging.getLogger(__name__)

MAX_INPUT_BYTES = 512 * 1024
MAX_URI_LENGTH = 8192
MAX_NAME_LENGTH = 256


def parse_multiline(text: str) -> ParseResult:
    if len(text) > MAX_INPUT_BYTES:
        return ParseResult(
            profiles=[], errors=[f"Input too large (max {MAX_INPUT_BYTES // 1024}KB)"]
        )

    profiles: list[ServerProfile] = []
    errors: list[str] = []

    lines = [ln.strip() for ln in text.replace("\r\n", "\n").strip().split("\n")]
    lines = [ln for ln in lines if ln]

    for line in lines:
        try:
            p = parse_single_uri(line)
            if p is not None:
                profiles.append(p)
            else:
                errors.append(f"Unsupported URI: {line[:50]}...")
        except Exception as e:
            errors.append(f"Error parsing: {line[:50]}... - {e}")
            log.warning("Failed to parse URI: %s", line, exc_info=True)

    return ParseResult(profiles=profiles, errors=errors)


def parse_subscription(raw: str) -> ParseResult:
    """Decode base64 subscription body and parse contained URIs."""
    try:
        decoded = _b64_decode(raw.strip()).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        decoded = raw
    return parse_multiline(decoded)


def parse_single_uri(uri: str) -> ServerProfile | None:
    trimmed = uri.strip()
    if len(trimmed) > MAX_URI_LENGTH:
        raise ValueError(f"URI too long (max {MAX_URI_LENGTH} chars)")

    if trimmed.startswith("vless://"):
        return _parse_vless(trimmed)
    if trimmed.startswith("vmess://"):
        return _parse_vmess(trimmed)
    if trimmed.startswith("trojan://"):
        return _parse_trojan(trimmed)
    if trimmed.startswith("ss://"):
        return _parse_shadowsocks(trimmed)
    if trimmed.startswith("hysteria2://") or trimmed.startswith("hy2://"):
        return _parse_hysteria2(trimmed)
    return None


# ============================== VLESS ==============================

def _parse_vless(uri: str) -> ServerProfile:
    body = uri.removeprefix("vless://")
    main, frag = _split_fragment(body)
    name = _url_decode(frag)

    at = main.find("@")
    if at < 0:
        raise ValueError("Invalid VLESS URI: missing '@'")
    uuid = main[:at]
    rest = main[at + 1 :]

    host_port, query = _split_query(rest)
    host, port = _parse_host_port(host_port, 443)
    params = _parse_query(query)

    return ServerProfile(
        name=_safe_name(name, f"{host}:{port}"),
        protocol=Protocol.VLESS,
        address=host,
        port=port,
        uuid=uuid,
        encryption=params.get("encryption", "none"),
        flow=params.get("flow", ""),
        network=TransportType.from_str(params.get("type", "tcp")),
        security=SecurityType.from_str(params.get("security", "none")),
        sni=params.get("sni") or params.get("peer", ""),
        fingerprint=params.get("fp", "chrome"),
        alpn=params.get("alpn", ""),
        allow_insecure=params.get("allowInsecure") == "1",
        public_key=params.get("pbk", ""),
        short_id=params.get("sid", ""),
        spider_x=_url_decode(params.get("spx", "")),
        host=params.get("host", ""),
        path=_url_decode(params.get("path", "")),
        service_name=params.get("serviceName", ""),
        authority=params.get("authority", ""),
        header_type=params.get("headerType", ""),
        mode=params.get("mode", ""),
        seed=params.get("seed", ""),
    )


# ============================== VMess ==============================

def _parse_vmess(uri: str) -> ServerProfile:
    encoded = uri.removeprefix("vmess://").strip()
    raw = _b64_decode(encoded)
    obj = json.loads(raw.decode("utf-8"))

    host = obj.get("add") or ""
    port_raw = obj.get("port", 443)
    try:
        port = int(port_raw)
    except (TypeError, ValueError):
        port = 443

    if not host:
        raise ValueError("Empty host in VMess URI")
    if not 1 <= port <= 65535:
        raise ValueError(f"Invalid port in VMess URI: {port}")
    if host.lower() == "localhost":
        raise ValueError(f"Private/loopback address not allowed: {host}")
    require_public_address(host)

    raw_name = obj.get("ps") or ""
    name = _safe_name(raw_name, f"{host}:{port}")

    net = obj.get("net") or "tcp"
    tls_val = (obj.get("tls") or "").lower()
    if tls_val == "tls":
        sec = SecurityType.TLS
    elif tls_val == "reality":
        sec = SecurityType.REALITY
    else:
        sec = SecurityType.NONE

    return ServerProfile(
        name=name,
        protocol=Protocol.VMESS,
        address=host,
        port=port,
        uuid=obj.get("id") or "",
        alter_id=int(obj.get("aid") or 0),
        encryption=obj.get("scy") or "auto",
        network=TransportType.from_str(net),
        security=sec,
        sni=obj.get("sni") or "",
        fingerprint=obj.get("fp") or "chrome",
        alpn=obj.get("alpn") or "",
        host=obj.get("host") or "",
        path=obj.get("path") or "",
        header_type=obj.get("type") or "",
    )


# ============================== Trojan ==============================

def _parse_trojan(uri: str) -> ServerProfile:
    body = uri.removeprefix("trojan://")
    main, frag = _split_fragment(body)
    name = _url_decode(frag)

    at = main.find("@")
    if at < 0:
        raise ValueError("Invalid Trojan URI: missing '@'")
    password = _url_decode(main[:at])
    rest = main[at + 1 :]

    host_port, query = _split_query(rest)
    host, port = _parse_host_port(host_port, 443)
    params = _parse_query(query)

    return ServerProfile(
        name=_safe_name(name, f"{host}:{port}"),
        protocol=Protocol.TROJAN,
        address=host,
        port=port,
        password=password,
        network=TransportType.from_str(params.get("type", "tcp")),
        security=SecurityType.from_str(params.get("security", "tls")),
        sni=params.get("sni") or params.get("peer", ""),
        fingerprint=params.get("fp", "chrome"),
        alpn=params.get("alpn", ""),
        allow_insecure=params.get("allowInsecure") == "1",
        host=params.get("host", ""),
        path=_url_decode(params.get("path", "")),
        service_name=params.get("serviceName", ""),
        header_type=params.get("headerType", ""),
    )


# ============================== Shadowsocks ==============================

def _parse_shadowsocks(uri: str) -> ServerProfile:
    body = uri.removeprefix("ss://")
    main, frag = _split_fragment(body)
    name = _url_decode(frag)

    if "@" in main:
        return _parse_ss_sip002(main, name)
    return _parse_ss_legacy(main, name)


def _parse_ss_sip002(main: str, name: str) -> ServerProfile:
    at = main.rfind("@")
    if at < 0:
        raise ValueError("Invalid SS SIP002 URI: missing '@'")
    user_info_enc = main[:at]
    host_part = main[at + 1 :]

    try:
        user_info = _b64_decode(user_info_enc).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        user_info = _url_decode(user_info_enc)

    colon = user_info.find(":")
    method = user_info[:colon] if colon >= 0 else "aes-256-gcm"
    password = user_info[colon + 1 :] if colon >= 0 else user_info

    host_port, _ = _split_query(host_part)
    host, port = _parse_host_port(host_port, 8388)

    return ServerProfile(
        name=_safe_name(name, f"{host}:{port}"),
        protocol=Protocol.SHADOWSOCKS,
        address=host,
        port=port,
        method=method,
        password=password,
    )


def _parse_ss_legacy(encoded: str, name: str) -> ServerProfile:
    decoded = _b64_decode(encoded).decode("utf-8")
    at = decoded.rfind("@")
    if at < 0:
        raise ValueError("Invalid SS legacy format: missing @")
    user_info = decoded[:at]
    host_port = decoded[at + 1 :]

    colon = user_info.find(":")
    if colon < 0:
        raise ValueError("Invalid SS legacy format: missing method:password separator")
    method = user_info[:colon]
    password = user_info[colon + 1 :]

    host, port = _parse_host_port(host_port, 8388)
    return ServerProfile(
        name=_safe_name(name, f"{host}:{port}"),
        protocol=Protocol.SHADOWSOCKS,
        address=host,
        port=port,
        method=method,
        password=password,
    )


# ============================== Hysteria2 ==============================

def _parse_hysteria2(uri: str) -> ServerProfile:
    body = uri.removeprefix("hysteria2://").removeprefix("hy2://")
    main, frag = _split_fragment(body)
    name = _url_decode(frag)

    at = main.find("@")
    if at >= 0:
        auth = _url_decode(main[:at])
        rest = main[at + 1 :]
    else:
        auth = ""
        rest = main

    host_port, query = _split_query(rest)
    host, port = _parse_host_port(host_port, 443)
    params = _parse_query(query)

    return ServerProfile(
        name=_safe_name(name, f"{host}:{port}"),
        protocol=Protocol.HYSTERIA2,
        address=host,
        port=port,
        hysteria_auth=auth,
        hysteria_obfs=params.get("obfs", ""),
        hysteria_obfs_password=params.get("obfs-password", ""),
        sni=params.get("sni", ""),
        allow_insecure=params.get("insecure") == "1",
        security=SecurityType.TLS,
    )


# ============================== Helpers ==============================

def _split_fragment(s: str) -> tuple[str, str]:
    i = s.find("#")
    if i < 0:
        return s, ""
    return s[:i], s[i + 1 :]


def _split_query(s: str) -> tuple[str, str]:
    i = s.find("?")
    if i < 0:
        return s, ""
    return s[:i], s[i + 1 :]


def _parse_host_port(s: str, default_port: int) -> tuple[str, int]:
    if s.startswith("["):
        end = s.find("]")
        if end < 0:
            host = s[1:]
            port = default_port
        else:
            host = s[1:end]
            if end + 1 < len(s) and s[end + 1] == ":":
                port_str = s[end + 2 :]
                try:
                    port = int(port_str)
                except ValueError:
                    port = default_port
            else:
                port = default_port
    else:
        last = s.rfind(":")
        if last >= 0:
            host = s[:last]
            try:
                port = int(s[last + 1 :])
            except ValueError:
                port = default_port
        else:
            host = s
            port = default_port

    if not host:
        raise ValueError("Empty host in URI")
    if not 1 <= port <= 65535:
        raise ValueError(f"Invalid port: {port}")
    if host.lower() == "localhost":
        raise ValueError(f"Private/loopback address not allowed: {host}")
    try:
        require_public_address(host)
    except AddressRejected as e:
        raise ValueError(str(e)) from None
    return host, port


def _parse_query(query: str) -> dict[str, str]:
    if not query:
        return {}
    out: dict[str, str] = {}
    for part in query.split("&"):
        eq = part.find("=")
        if eq >= 0:
            out[part[:eq]] = _url_decode(part[eq + 1 :])
    return out


def _url_decode(s: str) -> str:
    try:
        return unquote(s, encoding="utf-8")
    except Exception:
        return s


def _safe_name(name: str, fallback: str) -> str:
    n = name if name else fallback
    return n[:MAX_NAME_LENGTH]


def _b64_decode(data: str) -> bytes:
    """Match Android Base64.decode(DEFAULT | URL_SAFE | NO_WRAP)."""
    s = data.replace("\n", "").replace("\r", "").replace(" ", "")
    s = s.replace("-", "+").replace("_", "/")
    pad = (-len(s)) % 4
    s += "=" * pad
    return base64.b64decode(s, validate=False)
