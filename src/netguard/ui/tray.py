"""System tray icon for NetGuard Desktop.

- Left-click: show/hide main window
- Right-click menu: Connect last used / Disconnect / Settings / Quit
- Tooltip reflects connection state
- Toast (balloon) on connect / disconnect transitions
"""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import i18n
from .app_controller import AppController

log = logging.getLogger(__name__)

def _assets_dir() -> Path:
    import sys as _sys
    if getattr(_sys, "frozen", False):
        meipass = getattr(_sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "assets" / "icons"
        return Path(_sys.executable).parent / "assets" / "icons"
    return Path(__file__).resolve().parents[3] / "assets" / "icons"


ASSETS_DIR = _assets_dir()


class Tray(QObject):
    def __init__(self, controller: AppController, window) -> None:
        super().__init__()
        self.controller = controller
        self.window = window

        icon = QIcon(str(ASSETS_DIR / "icon.png"))
        if icon.isNull():
            icon = QApplication.style().standardIcon(  # type: ignore[attr-defined]
                QApplication.style().StandardPixmap.SP_ComputerIcon
            )
        self._icon = icon

        self.tray = QSystemTrayIcon(icon, self)

        menu = QMenu()
        self._a_show = QAction("", self)
        self._a_show.triggered.connect(self._toggle_window)
        menu.addAction(self._a_show)
        menu.addSeparator()
        self._a_disc = QAction("", self)
        self._a_disc.triggered.connect(self._on_disconnect)
        self._a_disc.setEnabled(False)
        menu.addAction(self._a_disc)
        menu.addSeparator()
        self._a_quit = QAction("", self)
        self._a_quit.triggered.connect(self._on_quit)
        menu.addAction(self._a_quit)
        self.tray.setContextMenu(menu)

        self.tray.activated.connect(self._on_activated)
        self.controller.connectionStateChanged.connect(self._on_state)

        self._retranslate()
        i18n.on_change(self._retranslate)
        self.tray.show()

    def _retranslate(self) -> None:
        self._a_show.setText(i18n.t("tray.show"))
        self._a_disc.setText(i18n.t("tray.disconnect"))
        self._a_quit.setText(i18n.t("tray.quit"))
        # Refresh tooltip with current state
        st = self.controller.supervisor_status()
        if st.running:
            self.tray.setToolTip(i18n.t("tray.tooltip_connected", name=st.profile_name or "?"))
        else:
            self.tray.setToolTip(i18n.t("tray.tooltip_disconnected"))

    # -------------- handlers --------------

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._toggle_window()

    def _toggle_window(self) -> None:
        if self.window.isVisible() and self.window.windowState() & Qt.WindowState.WindowMinimized == Qt.WindowState.WindowNoState:
            # If visible and not minimized, hide
            if self.window.isActiveWindow():
                self.window.hide()
                return
        # Otherwise show and raise
        self.window.setWindowState(
            (self.window.windowState() & ~Qt.WindowState.WindowMinimized) | Qt.WindowState.WindowActive
        )
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _on_disconnect(self) -> None:
        loop = asyncio.get_event_loop()
        loop.create_task(self.controller.stop_tunnel())

    def _on_quit(self) -> None:
        loop = asyncio.get_event_loop()

        async def shutdown() -> None:
            await self.controller.shutdown()
            QApplication.instance().quit()  # type: ignore[union-attr]

        loop.create_task(shutdown())

    def _on_state(self, status) -> None:
        # Tooltip-only.  Toast notifications were removed because they pile up
        # on every reconnect and become noise when a subscription is being
        # tested (kokos: 2026-05-14 "убери эти уведомления").
        if status.running:
            name = status.profile_name or "?"
            self.tray.setToolTip(i18n.t("tray.tooltip_connected", name=name))
            self._a_disc.setEnabled(True)
        else:
            self.tray.setToolTip(i18n.t("tray.tooltip_disconnected"))
            self._a_disc.setEnabled(False)
