"""Storage tests - DPAPI on Windows, plain-b64 fallback on CI."""
from __future__ import annotations

import sys

import pytest

from netguard.core.storage import Storage, _protect, _unprotect


def test_protect_roundtrip():
    plain = "https://voice.example.com/vpn/sub?token=secret"
    cipher = _protect(plain)
    assert cipher != plain
    assert cipher.startswith(("dpapi:", "plain:"))
    assert _unprotect(cipher) == plain


def test_subscription_crud(tmp_path):
    s = Storage(tmp_path / "test.sqlite")
    sub_id = s.add_subscription("kvpn-voice", "https://voice.example.com/vpn/sub")
    assert sub_id > 0

    rows = s.list_subscriptions()
    assert len(rows) == 1
    assert rows[0]["name"] == "kvpn-voice"
    # URL must be decrypted on read
    assert rows[0]["url"] == "https://voice.example.com/vpn/sub"
    # And the stored column must be encrypted (not the plain URL)
    raw = s._conn.execute("SELECT url_enc FROM subscriptions").fetchone()["url_enc"]
    assert "voice.example.com" not in raw

    s.delete_subscription(sub_id)
    assert s.list_subscriptions() == []
    s.close()


def test_replace_profiles_atomic(tmp_path):
    s = Storage(tmp_path / "p.sqlite")
    sub_id = s.add_subscription("x", "https://a.example.com/sub")

    batch1 = [
        {
            "name": f"node-{i}",
            "protocol": "vless",
            "address": "host.example.com",
            "port": 443,
            "uri": f"vless://u{i}@host.example.com:443#node-{i}",
            "payload_json": "{}",
        }
        for i in range(3)
    ]
    s.replace_profiles(sub_id, batch1)
    assert len(s.list_profiles(sub_id)) == 3

    batch2 = batch1[:1]
    s.replace_profiles(sub_id, batch2)
    rows = s.list_profiles(sub_id)
    assert len(rows) == 1
    assert rows[0]["name"] == "node-0"
    s.close()


def test_settings_kv(tmp_path):
    s = Storage(tmp_path / "s.sqlite")
    assert s.get_setting("mtu") is None
    s.set_setting("mtu", "1380")
    assert s.get_setting("mtu") == "1380"
    s.set_setting("mtu", "1420")
    assert s.get_setting("mtu") == "1420"
    s.close()


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_dpapi_used_on_windows():
    cipher = _protect("verysecret")
    assert cipher.startswith("dpapi:")
