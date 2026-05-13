"""Autostart unit tests.

We exercise the real registry under a temporary value name so that we
never collide with the production NetGuard Desktop entry.
"""
from __future__ import annotations

import sys

import pytest

if sys.platform != "win32":
    pytest.skip("autostart is Windows-only", allow_module_level=True)

import winreg

from netguard.ui import autostart


@pytest.fixture
def temp_value():
    """Swap VALUE_NAME for an isolated key used only by this test."""
    original = autostart.VALUE_NAME
    autostart.VALUE_NAME = "NetGuardDesktop__Test"
    yield
    # Clean up in case the test failed mid-way.
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, autostart.RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, autostart.VALUE_NAME)
    except (FileNotFoundError, OSError):
        pass
    autostart.VALUE_NAME = original


def test_initially_disabled(temp_value):
    autostart.disable()
    assert autostart.is_enabled() is False


def test_enable_disable_cycle(temp_value):
    autostart.disable()
    assert not autostart.is_enabled()
    autostart.enable()
    assert autostart.is_enabled()
    cmd = autostart.current_command()
    assert cmd is not None
    assert "netguard" in cmd.lower() or "python" in cmd.lower()
    autostart.disable()
    assert not autostart.is_enabled()


def test_disable_is_idempotent(temp_value):
    autostart.disable()
    autostart.disable()  # second call should not raise
    assert not autostart.is_enabled()
