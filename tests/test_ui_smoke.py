"""Headless smoke tests for the Qt UI layer.

These do NOT require a tray (CI/headless OK) and do NOT touch the network.
They prove the UI can be constructed and that signal wiring is consistent.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

if sys.platform != "win32":
    pytest.skip("UI tests assume Windows-friendly Qt platform plugin", allow_module_level=True)


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    a = QApplication.instance() or QApplication([])
    yield a


@pytest.fixture
def storage(tmp_path):
    from netguard.core.storage import Storage

    return Storage(tmp_path / "ui.sqlite")


def test_main_window_constructs(qapp, storage):
    from netguard.ui.app_controller import AppController
    from netguard.ui.main_window import MainWindow

    c = AppController(storage=storage)
    w = MainWindow(c)
    assert w.windowTitle() == "NetGuard Desktop"
    assert w.list_widget.count() == 1  # placeholder row
    w.close()


def test_settings_dialog_loads_defaults(qapp, storage):
    from netguard.ui.app_controller import AppController
    from netguard.ui.settings_dialog import SettingsDialog

    c = AppController(storage=storage)
    dlg = SettingsDialog(c)
    assert dlg._spin_mtu.value() == 1380
    assert dlg._combo_stack.currentText() == "system"
    assert dlg._chk_strict.isChecked() is False
    # TUN is on by default - SOCKS-only mode would mean traffic bypasses the app
    assert dlg._chk_tun.isChecked() is True


def test_settings_persist_through_storage(qapp, storage):
    from netguard.ui.app_controller import AppController
    from netguard.ui.settings_dialog import SettingsDialog

    c = AppController(storage=storage)
    dlg = SettingsDialog(c)
    dlg._spin_mtu.setValue(1420)
    dlg._combo_stack.setCurrentText("gvisor")
    dlg._chk_strict.setChecked(True)
    dlg._save_and_close()

    # Re-create controller - settings should survive
    c2 = AppController(storage=storage)
    assert c2.supervisor._mtu == 1420
    assert c2.supervisor._stack == "gvisor"
    assert c2.supervisor._strict_route is True


def test_anti_happ_defaults_when_storage_empty(qapp, storage):
    """If user never opens Settings, supervisor still gets safe defaults."""
    from netguard.ui.app_controller import AppController

    c = AppController(storage=storage)
    assert c.supervisor._mtu == 1380
    assert c.supervisor._stack == "system"
    assert c.supervisor._strict_route is False
