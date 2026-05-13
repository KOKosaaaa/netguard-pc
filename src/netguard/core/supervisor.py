"""sing-box subprocess supervisor.

Anti-Happ behaviour (see PREP.md section 1):
    Happ kills sing-box-tun + xray.exe whenever its Qt GUI misses a heartbeat
    for 10 seconds. The GUI freezes on regex work in the UI thread, the kill
    fires, and the user sees "VPN dropped" even though the tunnel was fine.

We do the opposite:
    - No GUI heartbeat watchdog at all. The supervisor only restarts sing-box
      if the process *itself* has exited (Popen.poll() returns non-None).
    - Clash API ping (HTTP /version) is a soft liveness check used by the UI
      to display green/red. A missed ping NEVER triggers a kill.
    - On stop we send Ctrl-Break / SIGTERM and wait `STOP_TIMEOUT` seconds for
      graceful shutdown before SIGKILL.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config_builder import build_config
from .models import ServerProfile

log = logging.getLogger(__name__)

def _resolve_project_root() -> Path:
    """Return the directory that contains bin/ at runtime.

    Source layout : C:/.../NetGuardPC/src/netguard/core/supervisor.py
                  -> parents[3] = C:/.../NetGuardPC

    PyInstaller   : sys._MEIPASS holds the unpacked data dir; bin/ lives there.
                    sys.executable lives in the dist root, also has bin/.
    """
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and (Path(meipass) / "bin" / "sing-box.exe").exists():
            return Path(meipass)
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / "bin" / "sing-box.exe").exists():
            return exe_dir
        return exe_dir
    return Path(__file__).resolve().parents[3]


def _resolve_log_dir() -> Path:
    """Logs must survive process exit, so they go to %LOCALAPPDATA%, NOT to
    _MEIPASS (which PyInstaller wipes on shutdown).  Critical for diagnosing
    a crash *after* the app dies."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path.home() / ".local" / "share"
    p = base / "NetGuardDesktop" / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _is_admin() -> bool:
    """True if the current process is running with elevated privileges."""
    if sys.platform != "win32":
        try:
            return os.geteuid() == 0  # type: ignore[attr-defined]
        except AttributeError:
            return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:
        return False


PROJECT_ROOT = _resolve_project_root()
BIN_DIR = PROJECT_ROOT / "bin"
SING_BOX_PATH = BIN_DIR / "sing-box.exe"
PERSISTENT_LOG_DIR = _resolve_log_dir()

# Graceful shutdown window before SIGKILL.
STOP_TIMEOUT = 5.0
# How long we wait for sing-box to print "sing-box started" on startup.
START_TIMEOUT = 15.0
# Clash API soft-liveness probe interval (purely informational).
LIVENESS_INTERVAL = 5.0


@dataclass
class SupervisorStatus:
    running: bool
    pid: int | None
    profile_name: str
    started_at: float | None
    last_liveness: float | None
    last_liveness_ok: bool
    exit_code: int | None


class SingBoxSupervisor:
    """Manages a single sing-box.exe subprocess.

    Lifecycle:
        await sup.start(profile)
        ...
        status = sup.status()
        ...
        await sup.stop()

    Thread-safety: not thread-safe. Use from a single asyncio loop.
    """

    def __init__(
        self,
        *,
        bin_path: Path = SING_BOX_PATH,
        work_dir: Path | None = None,
        log_dir: Path | None = None,
        clash_api_port: int = 9090,
        mtu: int = 1380,
        stack: str = "system",
        strict_route: bool = False,
        include_tun: bool = True,
        on_state_change: Callable[[SupervisorStatus], None] | None = None,
    ) -> None:
        if not bin_path.exists():
            raise FileNotFoundError(f"sing-box.exe missing: {bin_path}")
        self._bin = bin_path
        # Working dir holds config.json - can be temp.  Log dir must survive
        # crashes, so we default to %LOCALAPPDATA%/NetGuardDesktop/logs/.
        self._work_dir = work_dir or (PERSISTENT_LOG_DIR.parent / "runtime")
        self._log_dir = log_dir or PERSISTENT_LOG_DIR
        self._work_dir.mkdir(parents=True, exist_ok=True)
        self._log_dir.mkdir(parents=True, exist_ok=True)
        self._port = clash_api_port
        self._mtu = mtu
        self._stack = stack
        self._strict_route = strict_route
        self._include_tun = include_tun
        self._on_state = on_state_change

        self._proc: subprocess.Popen[bytes] | None = None
        self._profile: ServerProfile | None = None
        self._started_at: float | None = None
        self._last_liveness: float | None = None
        self._last_liveness_ok: bool = False
        self._liveness_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None

    # ============================ Public API ============================

    async def start(self, profile: ServerProfile) -> None:
        if self._proc is not None and self._proc.poll() is None:
            raise RuntimeError("sing-box already running; call stop() first")

        # Pre-flight: TUN inbound needs admin on Windows (WinTun adapter
        # creation requires SYSTEM or elevated). Without it sing-box exits
        # immediately and the user sees "all traffic bypasses the app".
        if self._include_tun and sys.platform == "win32" and not _is_admin():
            raise RuntimeError(
                "TUN inbound requires Administrator privileges. "
                "Right-click NetGuardDesktop.exe -> Run as administrator, "
                "or disable 'Use TUN inbound' in Settings (SOCKS-only mode)."
            )

        cfg = build_config(
            profile,
            mtu=self._mtu,
            stack=self._stack,
            strict_route=self._strict_route,
            clash_api_port=self._port,
            log_file=str(self._log_dir / "sing-box.log"),
            include_tun=self._include_tun,
        )
        cfg_path = self._work_dir / "config.json"
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        log.info("config written to %s", cfg_path)

        # Truncate stderr log so each start has a clean slate.
        (self._log_dir / "sing-box.stderr.log").write_bytes(b"")

        cmd = [str(self._bin), "run", "-c", str(cfg_path)]
        # On Windows we need a delicate combination:
        #   CREATE_NEW_PROCESS_GROUP        - so we can send Ctrl-Break for
        #                                     graceful shutdown without it
        #                                     bubbling up to our own process.
        #   STARTUPINFO + SW_HIDE           - hides the cmd console window
        #                                     that sing-box.exe would otherwise
        #                                     pop up. We *cannot* use the
        #                                     simpler CREATE_NO_WINDOW because
        #                                     it detaches the console entirely
        #                                     and Ctrl-Break stops working.
        creationflags = 0
        startupinfo = None
        if sys.platform == "win32":
            creationflags = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
            startupinfo = subprocess.STARTUPINFO()  # type: ignore[attr-defined]
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW  # type: ignore[attr-defined]
            startupinfo.wShowWindow = subprocess.SW_HIDE  # type: ignore[attr-defined]

        log.info("launching sing-box: %s", " ".join(cmd))
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self._work_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags,
            startupinfo=startupinfo,
        )
        self._profile = profile
        self._started_at = time.monotonic()

        self._stderr_task = asyncio.create_task(self._drain_stderr())
        # Wait until clash API responds or timeout
        ready = await self._wait_until_ready()
        if not ready:
            await self.stop()
            raise RuntimeError("sing-box did not become ready within startup window")
        self._liveness_task = asyncio.create_task(self._liveness_loop())
        self._emit_state()

    async def stop(self) -> int | None:
        """Graceful stop. Returns process exit code (or None on detach)."""
        proc = self._proc
        if proc is None:
            return None

        if self._liveness_task is not None:
            self._liveness_task.cancel()
            try:
                await self._liveness_task
            except (asyncio.CancelledError, Exception):
                pass
            self._liveness_task = None

        if proc.poll() is None:
            # IMPORTANT: when PyInstaller is built with --noconsole the parent
            # has no attached console, so GenerateConsoleCtrlEvent (what
            # `proc.send_signal(CTRL_BREAK_EVENT)` calls) fails silently or
            # raises OSError.  We just terminate directly - sing-box on
            # Windows has no other graceful path anyway because it does not
            # install a SIGTERM handler on win32.
            try:
                proc.terminate()
            except (ProcessLookupError, OSError) as e:
                log.warning("terminate() failed: %s", e)

            try:
                await asyncio.get_running_loop().run_in_executor(
                    None, lambda: proc.wait(timeout=STOP_TIMEOUT)
                )
            except subprocess.TimeoutExpired:
                log.warning("sing-box did not exit in %ss, killing", STOP_TIMEOUT)
                try:
                    proc.kill()
                except (ProcessLookupError, OSError):
                    pass
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    pass

        exit_code = proc.returncode

        if self._stderr_task is not None:
            self._stderr_task.cancel()
            try:
                await self._stderr_task
            except (asyncio.CancelledError, Exception):
                pass
            self._stderr_task = None

        self._proc = None
        self._profile = None
        self._started_at = None
        self._last_liveness = None
        self._last_liveness_ok = False
        self._emit_state(exit_code=exit_code)
        return exit_code

    def status(self) -> SupervisorStatus:
        running = self._proc is not None and self._proc.poll() is None
        return SupervisorStatus(
            running=running,
            pid=self._proc.pid if running and self._proc else None,
            profile_name=self._profile.name if self._profile else "",
            started_at=self._started_at,
            last_liveness=self._last_liveness,
            last_liveness_ok=self._last_liveness_ok,
            exit_code=self._proc.returncode if (self._proc and not running) else None,
        )

    # ============================ Internals ============================

    async def _wait_until_ready(self) -> bool:
        deadline = time.monotonic() + START_TIMEOUT
        url = f"http://127.0.0.1:{self._port}/version"
        while time.monotonic() < deadline:
            if self._proc is None or self._proc.poll() is not None:
                log.error("sing-box exited during startup (code=%s)", self._proc.returncode if self._proc else "?")
                return False
            try:
                ok = await self._probe_clash(url, timeout=1.0)
                if ok:
                    return True
            except Exception:
                pass
            await asyncio.sleep(0.3)
        return False

    async def _liveness_loop(self) -> None:
        url = f"http://127.0.0.1:{self._port}/version"
        try:
            while True:
                ok = await self._probe_clash(url, timeout=2.0)
                self._last_liveness = time.monotonic()
                if ok != self._last_liveness_ok:
                    self._last_liveness_ok = ok
                    self._emit_state()
                else:
                    self._last_liveness_ok = ok
                # IMPORTANT: a failed probe does NOT kill the process.
                # That was Happ's bug. We only restart if Popen actually exited.
                if self._proc is None or self._proc.poll() is not None:
                    log.error("sing-box process died (code=%s)", self._proc.returncode if self._proc else "?")
                    self._emit_state(exit_code=self._proc.returncode if self._proc else None)
                    return
                await asyncio.sleep(LIVENESS_INTERVAL)
        except asyncio.CancelledError:
            raise

    async def _probe_clash(self, url: str, timeout: float) -> bool:
        try:
            import httpx
        except ImportError:
            return False
        try:
            async with httpx.AsyncClient(trust_env=False, timeout=timeout) as c:
                r = await c.get(url)
                return r.status_code == 200
        except Exception:
            return False

    async def _drain_stderr(self) -> None:
        proc = self._proc
        if proc is None or proc.stderr is None:
            return
        loop = asyncio.get_running_loop()
        stderr_log = self._log_dir / "sing-box.stderr.log"
        try:
            with stderr_log.open("ab") as out:
                while True:
                    chunk = await loop.run_in_executor(None, proc.stderr.read1, 4096)
                    if not chunk:
                        return
                    out.write(chunk)
                    out.flush()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("stderr drain failed: %s", e)

    def _emit_state(self, exit_code: int | None = None) -> None:
        if self._on_state is None:
            return
        st = self.status()
        if exit_code is not None and not st.running:
            st = SupervisorStatus(
                running=False,
                pid=None,
                profile_name=st.profile_name,
                started_at=None,
                last_liveness=None,
                last_liveness_ok=False,
                exit_code=exit_code,
            )
        try:
            self._on_state(st)
        except Exception:
            log.exception("on_state callback raised")


# ============================ CLI smoke test ============================

async def _smoke() -> None:
    """Probe-only mode: validate that we can spawn sing-box and reach clash API."""
    from .models import Protocol, SecurityType, ServerProfile

    # Pseudo-profile - we won't actually connect anywhere, just check spawn.
    # Use direct outbound override by building a custom config.
    print("Checking sing-box.exe:", SING_BOX_PATH, "exists:", SING_BOX_PATH.exists())
    if not SING_BOX_PATH.exists():
        print("ERROR: sing-box.exe is missing")
        return

    fake_profile = ServerProfile(
        name="smoke",
        protocol=Protocol.VLESS,
        address="example.com",
        port=443,
        uuid="00000000-0000-0000-0000-000000000000",
        security=SecurityType.NONE,
    )

    sup = SingBoxSupervisor(
        include_tun=False,  # smoke test: no admin needed
        on_state_change=lambda s: print(
            f"[state] running={s.running} pid={s.pid} liveness_ok={s.last_liveness_ok} exit={s.exit_code}"
        ),
    )
    print("Starting (no admin -> TUN may fail, but clash API + outbounds will load)...")
    try:
        await sup.start(fake_profile)
        print("STARTED. Status:", sup.status())
        await asyncio.sleep(2.0)
        print("Status after 2s:", sup.status())
    except Exception as e:
        print("start() failed:", e)
    finally:
        code = await sup.stop()
        print("stopped, exit code:", code)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if "--probe" in sys.argv:
        asyncio.run(_smoke())
        return 0
    print("Usage: python -m netguard.core.supervisor --probe")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
