"""Tests for subscription URL helpers (no network)."""
from __future__ import annotations

import base64

from netguard.core.subs import derive_subscription_name, normalize_subscription_url


def test_normalize_plain_https_unchanged():
    url = "https://voice.kokos3d.ru/vpn/sub"
    assert normalize_subscription_url(url) == url


def test_normalize_happ_add_plain():
    inner = "https://milas.example.com/K5HX/abcd"
    assert normalize_subscription_url(f"happ://add/{inner}") == inner


def test_normalize_happ_add_base64():
    inner = "https://example.org/key/xyz"
    encoded = base64.urlsafe_b64encode(inner.encode()).decode().rstrip("=")
    assert normalize_subscription_url(f"happ://add/{encoded}") == inner


def test_normalize_happ_import():
    inner = "https://x.example/sub"
    assert normalize_subscription_url(f"happ://import/{inner}") == inner


def test_normalize_v2rayng():
    inner = "https://x.example/sub?token=zzz"
    from urllib.parse import quote

    url = f"v2rayng://install-config?url={quote(inner)}"
    assert normalize_subscription_url(url) == inner


def test_normalize_happ_garbage_passthrough():
    """Unknown happ:// payload is returned as-is so the fetch fails loudly."""
    url = "happ://something/bogus"
    assert normalize_subscription_url(url) == url


def test_derive_name_simple():
    assert derive_subscription_name("https://voice.kokos3d.ru/vpn/sub") == "voice"


def test_derive_name_strips_token():
    assert (
        derive_subscription_name("https://sub.kvpn.online/sub/abc123def456789")
        == "kvpn"
    )


def test_derive_name_with_path_label():
    assert derive_subscription_name("https://kvpn.online/bypass/abc") == "kvpn-bypass"


def test_derive_name_skip_generic_subdomain():
    assert derive_subscription_name("https://api.example.com/sub") == "example"


def test_derive_name_empty_url_safe():
    assert derive_subscription_name("not-a-url") == "subscription"
