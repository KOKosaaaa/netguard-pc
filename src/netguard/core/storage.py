"""Local storage: subscriptions, profiles, settings.

Database lives in %LOCALAPPDATA%/NetGuardDesktop/state.sqlite.
Subscription URLs are encrypted with Windows DPAPI (per-user) so a stolen
copy of the file alone cannot be used to enumerate kvpn tokens.
"""
from __future__ import annotations

import base64
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

if sys.platform == "win32":
    try:
        import win32crypt  # type: ignore[import-not-found]
    except ImportError:
        win32crypt = None  # type: ignore[assignment]
else:
    win32crypt = None  # type: ignore[assignment]


def data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / ".local" / "share"
    p = base / "NetGuardDesktop"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ============================== DPAPI ==============================

def _protect(plain: str) -> str:
    """Encrypt with DPAPI; fall back to plain b64 on non-Windows or missing module."""
    raw = plain.encode("utf-8")
    if win32crypt is None:
        return "plain:" + base64.b64encode(raw).decode("ascii")
    blob = win32crypt.CryptProtectData(raw, "NetGuardDesktop", None, None, None, 0)
    return "dpapi:" + base64.b64encode(blob).decode("ascii")


def _unprotect(cipher: str) -> str:
    if cipher.startswith("plain:"):
        return base64.b64decode(cipher[len("plain:") :]).decode("utf-8")
    if cipher.startswith("dpapi:") and win32crypt is not None:
        blob = base64.b64decode(cipher[len("dpapi:") :])
        _, data = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
        return data.decode("utf-8")
    raise ValueError(f"unknown cipher prefix: {cipher[:10]}")


# ============================== Schema ==============================

SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    url_enc TEXT NOT NULL,
    raw_body TEXT,
    user_info TEXT,
    last_fetched_at REAL,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subscription_id INTEGER NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    name TEXT NOT NULL,
    protocol TEXT NOT NULL,
    address TEXT NOT NULL,
    port INTEGER NOT NULL,
    uri TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    last_ping_ms INTEGER NOT NULL DEFAULT -1,
    is_favorite INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (subscription_id) REFERENCES subscriptions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_profiles_sub ON profiles(subscription_id);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Storage:
    def __init__(self, db_path: Path | None = None) -> None:
        self._path = db_path or (data_dir() / "state.sqlite")
        self._conn = sqlite3.connect(self._path, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    @property
    def path(self) -> Path:
        return self._path

    # -------- subscriptions --------

    def add_subscription(self, name: str, url: str) -> int:
        import time

        cur = self._conn.execute(
            "INSERT INTO subscriptions (name, url_enc, created_at) VALUES (?, ?, ?)",
            (name, _protect(url), time.time()),
        )
        return int(cur.lastrowid)  # type: ignore[arg-type]

    def list_subscriptions(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM subscriptions ORDER BY id").fetchall()
        return [self._sub_row_to_dict(r) for r in rows]

    def get_subscription(self, sub_id: int) -> dict[str, Any] | None:
        r = self._conn.execute("SELECT * FROM subscriptions WHERE id=?", (sub_id,)).fetchone()
        return self._sub_row_to_dict(r) if r else None

    def _sub_row_to_dict(self, r: sqlite3.Row) -> dict[str, Any]:
        d = dict(r)
        d["url"] = _unprotect(d.pop("url_enc"))
        return d

    def update_subscription_fetch(
        self,
        sub_id: int,
        raw_body: str,
        user_info: str,
        fetched_at: float,
    ) -> None:
        self._conn.execute(
            "UPDATE subscriptions SET raw_body=?, user_info=?, last_fetched_at=? WHERE id=?",
            (raw_body, user_info, fetched_at, sub_id),
        )

    def delete_subscription(self, sub_id: int) -> None:
        self._conn.execute("DELETE FROM subscriptions WHERE id=?", (sub_id,))

    # -------- profiles --------

    def replace_profiles(self, sub_id: int, profiles: list[dict[str, Any]]) -> None:
        """Atomically replace all profiles belonging to one subscription."""
        with self._conn:
            self._conn.execute("DELETE FROM profiles WHERE subscription_id=?", (sub_id,))
            self._conn.executemany(
                """INSERT INTO profiles
                   (subscription_id, sort_order, name, protocol, address, port, uri, payload_json)
                   VALUES (:sub, :order, :name, :proto, :addr, :port, :uri, :payload)""",
                [
                    {
                        "sub": sub_id,
                        "order": i,
                        "name": p["name"],
                        "proto": p["protocol"],
                        "addr": p["address"],
                        "port": p["port"],
                        "uri": p["uri"],
                        "payload": p["payload_json"],
                    }
                    for i, p in enumerate(profiles)
                ],
            )

    def list_profiles(self, sub_id: int | None = None) -> list[dict[str, Any]]:
        if sub_id is None:
            rows = self._conn.execute(
                "SELECT * FROM profiles ORDER BY subscription_id, sort_order"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM profiles WHERE subscription_id=? ORDER BY sort_order",
                (sub_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_profile(self, profile_id: int) -> dict[str, Any] | None:
        r = self._conn.execute("SELECT * FROM profiles WHERE id=?", (profile_id,)).fetchone()
        return dict(r) if r else None

    def set_ping(self, profile_id: int, ping_ms: int) -> None:
        self._conn.execute("UPDATE profiles SET last_ping_ms=? WHERE id=?", (ping_ms, profile_id))

    # -------- settings --------

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        r = self._conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r else default

    def set_setting(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
