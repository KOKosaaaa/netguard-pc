"""Windows autostart via the HKCU Run registry key.

We deliberately use HKCU (per-user) rather than HKLM (per-machine):
    - No UAC prompt required to enable/disable
    - Each user can opt in independently
    - Removing the app cleans up the entry under the user that installed it
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:
    winreg = None  # type: ignore[assignment]

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "NetGuardDesktop"


def _exe_command() -> str:
    """The command line to put in the Run key.

    When frozen by PyInstaller, sys.executable is the .exe itself.
    When running from source, point at `pythonw netguard.app`.
    """
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    # Dev mode: use pythonw to avoid console window.
    py = Path(sys.executable).with_name("pythonw.exe")
    if not py.exists():
        py = Path(sys.executable)
    return f'"{py}" -m netguard.app --minimized'


def is_enabled() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def enable() -> None:
    if winreg is None:
        raise RuntimeError("winreg unavailable - autostart requires Windows")
    cmd = _exe_command()
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, cmd)


def disable() -> None:
    if winreg is None:
        return
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        pass


def current_command() -> str | None:
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            val, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return str(val)
    except (FileNotFoundError, OSError):
        return None
