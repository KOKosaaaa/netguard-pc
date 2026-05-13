"""Data models for NetGuard Desktop, ported from Android com.smarttools.netguard.model."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Protocol(str, Enum):
    VLESS = "vless"
    VMESS = "vmess"
    TROJAN = "trojan"
    SHADOWSOCKS = "shadowsocks"
    HYSTERIA2 = "hysteria2"

    @classmethod
    def from_str(cls, s: str) -> Protocol:
        s = (s or "").lower()
        for p in cls:
            if p.value == s:
                return p
        return cls.VLESS


class TransportType(str, Enum):
    TCP = "tcp"
    WS = "ws"
    GRPC = "grpc"
    HTTP_UPGRADE = "httpupgrade"
    SPLIT_HTTP = "splithttp"
    KCP = "kcp"
    QUIC = "quic"
    H2 = "h2"

    @classmethod
    def from_str(cls, s: str) -> TransportType:
        s = (s or "").lower()
        for t in cls:
            if t.value == s:
                return t
        return cls.TCP


class SecurityType(str, Enum):
    NONE = "none"
    TLS = "tls"
    REALITY = "reality"

    @classmethod
    def from_str(cls, s: str) -> SecurityType:
        s = (s or "").lower()
        for sec in cls:
            if sec.value == s:
                return sec
        return cls.NONE


class ServerProfile(BaseModel):
    """Mirrors Android ServerProfile entity."""

    id: int = 0
    name: str = ""
    protocol: Protocol = Protocol.VLESS
    address: str = ""
    port: int = 443

    uuid: str = ""
    alter_id: int = 0
    encryption: str = "none"
    flow: str = ""

    password: str = ""
    method: str = "aes-256-gcm"

    hysteria_auth: str = ""
    hysteria_obfs: str = ""
    hysteria_obfs_password: str = ""

    network: TransportType = TransportType.TCP
    header_type: str = ""
    host: str = ""
    path: str = ""
    service_name: str = ""
    authority: str = ""
    mode: str = ""
    seed: str = ""

    security: SecurityType = SecurityType.NONE
    sni: str = ""
    fingerprint: str = ""
    alpn: str = ""
    allow_insecure: bool = False

    public_key: str = ""
    short_id: str = ""
    spider_x: str = ""

    dns: str = ""

    subscription_id: int = 0
    sort_order: int = 0
    last_ping_ms: int = -1
    is_selected: bool = False
    is_favorite: bool = False

    model_config = {"use_enum_values": False}


class ParseResult(BaseModel):
    profiles: list[ServerProfile] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
