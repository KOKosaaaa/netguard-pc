"""App-level orchestrator that the UI talks to.

Owns: Storage, SingBoxSupervisor, async fetch tasks.
Emits Qt signals so the UI thread never touches asyncio directly.
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal

from ..core.models import Protocol, SecurityType, ServerProfile, TransportType
from ..core.storage import Storage
from ..core.subs import SubscriptionError, fetch_subscription
from ..core.supervisor import SingBoxSupervisor, SupervisorStatus

log = logging.getLogger(__name__)


class AppController(QObject):
    """Bridges the UI with the core. UI listens to signals; methods are async."""

    subscriptionsChanged = Signal()
    profilesChanged = Signal()
    connectionStateChanged = Signal(object)  # SupervisorStatus
    fetchProgress = Signal(str)              # status message
    fetchError = Signal(str)
    pingUpdated = Signal(int, int)           # profile_id, ms (-1 = fail)

    def __init__(self, storage: Storage | None = None) -> None:
        super().__init__()
        self.storage = storage or Storage()
        self._current_profile_id: int | None = None
        self.supervisor: SingBoxSupervisor = self._make_supervisor()

    def _make_supervisor(self) -> SingBoxSupervisor:
        s = self.storage
        mtu = int(s.get_setting("tunnel.mtu", "1380") or "1380")
        stack = s.get_setting("tunnel.stack", "system") or "system"
        strict = (s.get_setting("tunnel.strict_route", "0") or "0") == "1"
        # Default include_tun=True - without TUN we are merely a SOCKS proxy
        # on 127.0.0.1:12080 that nothing on the system actually uses. Happ-
        # replacement story requires system-wide tunneling. The exe is built
        # with uac_admin so we already have the rights to create WinTun.
        include_tun = (s.get_setting("tunnel.include_tun", "1") or "1") == "1"
        return SingBoxSupervisor(
            mtu=mtu,
            stack=stack,
            strict_route=strict,
            include_tun=include_tun,
            on_state_change=self._on_supervisor_state,
        )

    def reload_settings(self) -> None:
        """Rebuild supervisor with current settings. Caller must ensure no
        tunnel is running (otherwise the running sing-box keeps the old params
        until reconnect)."""
        if self.supervisor.status().running:
            log.info("supervisor still running - new settings will apply on next connect")
            return
        self.supervisor = self._make_supervisor()

    # =================== Subscriptions ===================

    async def add_and_fetch_subscription(self, name: str, url: str) -> int:
        sub_id = self.storage.add_subscription(name, url)
        self.subscriptionsChanged.emit()
        await self.refresh_subscription(sub_id)
        return sub_id

    async def refresh_subscription(self, sub_id: int) -> None:
        sub = self.storage.get_subscription(sub_id)
        if sub is None:
            self.fetchError.emit(f"subscription {sub_id} not found")
            return
        self.fetchProgress.emit(f"fetching {sub['name']}...")
        try:
            fetch = await fetch_subscription(sub["url"])
        except SubscriptionError as e:
            self.fetchError.emit(str(e))
            return
        except Exception as e:
            self.fetchError.emit(f"{type(e).__name__}: {e}")
            return

        self.storage.update_subscription_fetch(
            sub_id, fetch.raw_body, json.dumps(fetch.user_info), fetch.fetched_at
        )
        rows = [
            {
                "name": p.name,
                "protocol": p.protocol.value,
                "address": p.address,
                "port": p.port,
                "uri": "",  # we keep the parsed payload, not the raw URI
                "payload_json": p.model_dump_json(),
            }
            for p in fetch.result.profiles
        ]
        self.storage.replace_profiles(sub_id, rows)
        self.subscriptionsChanged.emit()
        self.profilesChanged.emit()
        self.fetchProgress.emit(
            f"loaded {len(fetch.result.profiles)} profiles ({len(fetch.result.errors)} errors)"
        )

    def list_subscriptions(self) -> list[dict[str, Any]]:
        return self.storage.list_subscriptions()

    def remove_subscription(self, sub_id: int) -> None:
        self.storage.delete_subscription(sub_id)
        self.subscriptionsChanged.emit()
        self.profilesChanged.emit()

    # =================== Profiles ===================

    def list_profiles(self) -> list[dict[str, Any]]:
        return self.storage.list_profiles()

    def load_profile(self, profile_id: int) -> ServerProfile | None:
        row = self.storage.get_profile(profile_id)
        if row is None:
            return None
        return ServerProfile.model_validate_json(row["payload_json"])

    # =================== Connection ===================

    async def start_tunnel(self, profile_id: int) -> None:
        profile = self.load_profile(profile_id)
        if profile is None:
            self.fetchError.emit(f"profile {profile_id} not found")
            return
        if self.supervisor.status().running:
            await self.supervisor.stop()
        try:
            await self.supervisor.start(profile)
            self._current_profile_id = profile_id
        except Exception as e:
            self.fetchError.emit(f"connect failed: {type(e).__name__}: {e}")
            self._current_profile_id = None

    async def stop_tunnel(self) -> None:
        await self.supervisor.stop()
        self._current_profile_id = None

    @property
    def current_profile_id(self) -> int | None:
        return self._current_profile_id

    def supervisor_status(self) -> SupervisorStatus:
        return self.supervisor.status()

    def _on_supervisor_state(self, status: SupervisorStatus) -> None:
        # Called from asyncio task - Signal.emit is thread-safe via queued
        # connections, so this is fine even though we cross threads in tests.
        self.connectionStateChanged.emit(status)

    # =================== Pings ===================

    async def ping_all(self) -> None:
        rows = self.list_profiles()
        sem = asyncio.Semaphore(8)

        async def one(row: dict[str, Any]) -> None:
            async with sem:
                ms = await self._tcp_ping(row["address"], row["port"], 3.0)
                self.storage.set_ping(row["id"], ms)
                self.pingUpdated.emit(row["id"], ms)

        await asyncio.gather(*(one(r) for r in rows))

    async def _tcp_ping(self, host: str, port: int, timeout: float) -> int:
        import time

        try:
            t0 = time.monotonic()
            r, w = await asyncio.wait_for(
                asyncio.open_connection(host, port), timeout=timeout
            )
            dt = int((time.monotonic() - t0) * 1000)
            w.close()
            try:
                await w.wait_closed()
            except Exception:
                pass
            return dt
        except Exception:
            return -1

    # =================== Lifecycle ===================

    async def shutdown(self) -> None:
        try:
            await self.supervisor.stop()
        except Exception:
            log.exception("supervisor stop failed")
        self.storage.close()
