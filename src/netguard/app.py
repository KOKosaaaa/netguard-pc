"""NetGuard Desktop - main entry point."""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

import qasync
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication

from .ui.app_controller import AppController
from .ui.main_window import MainWindow
from .ui.theme import STYLESHEET
from .ui.tray import Tray

def _assets_dir() -> Path:
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "assets" / "icons"
        return Path(sys.executable).parent / "assets" / "icons"
    return Path(__file__).resolve().parent.parent.parent / "assets" / "icons"


ASSETS_DIR = _assets_dir()


def _setup_logging() -> Path:
    """Log to %LOCALAPPDATA%\\NetGuardDesktop\\logs\\netguard.log so we can
    see post-crash diagnostics even when the GUI window is gone."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    log_dir = base / "NetGuardDesktop" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "netguard.log"

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(fmt)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    logging.basicConfig(level=logging.INFO, handlers=[file_handler, stream_handler])
    logging.info("NetGuard Desktop starting; log: %s", log_path)
    return log_path


def _install_excepthooks() -> None:
    """Make sure both sync and async uncaught exceptions land in the log."""

    def hook(exc_type, exc, tb):
        logging.error("Uncaught exception", exc_info=(exc_type, exc, tb))

    sys.excepthook = hook

    def async_hook(loop, context):
        msg = context.get("exception") or context.get("message")
        logging.error("Uncaught async exception: %s", msg, exc_info=context.get("exception"))

    try:
        asyncio.get_event_loop().set_exception_handler(async_hook)
    except Exception:
        pass


def main() -> int:
    _setup_logging()
    _install_excepthooks()

    app = QApplication(sys.argv)
    app.setApplicationName("NetGuard Desktop")
    app.setOrganizationName("KOKOS")

    # Force the iOS-y system font app-wide.  QSS font-family inheritance
    # is unreliable across child widgets, so we set the application default
    # font directly.  Segoe UI Variable ships with Windows 11 22000+ and is
    # the closest analogue to SF Pro.  Falls back gracefully on Win10.
    # Bundle Inter (SF Pro analogue, OFL-licensed) so the look is identical
    # across Windows versions.  Falls back to Segoe UI Variable / Segoe UI if
    # the bundled file is missing for some reason.
    inter_path = ASSETS_DIR.parent / "fonts" / "Inter-Variable.ttf"
    inter_loaded = False
    if inter_path.exists():
        font_id = QFontDatabase.addApplicationFont(str(inter_path))
        inter_loaded = font_id >= 0
    families = QFontDatabase.families()
    if inter_loaded and "Inter" in families:
        chosen = "Inter"
    elif "Segoe UI Variable" in families:
        chosen = "Segoe UI Variable"
    else:
        chosen = "Segoe UI"
    base_font = QFont(chosen, 10)
    base_font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    base_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(base_font)
    logging.info(
        "UI font: %s (inter_loaded=%s, file exists=%s)",
        chosen, inter_loaded, inter_path.exists(),
    )

    app.setStyleSheet(STYLESHEET)
    icon_path = ASSETS_DIR / "icon.png"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    # Tray-only mode: closing the window does not quit the app.
    app.setQuitOnLastWindowClosed(False)

    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    controller = AppController()

    # Apply persisted language preference before any window/tray is built.
    from .ui import i18n
    saved_lang = controller.storage.get_setting("ui.lang")
    if saved_lang:
        i18n.set_lang(saved_lang)

    window = MainWindow(controller)
    tray = Tray(controller, window)  # noqa: F841 - keeps tray alive

    if "--minimized" not in sys.argv:
        window.show()

    app_close_event = asyncio.Event()
    app.aboutToQuit.connect(app_close_event.set)

    with loop:
        loop.run_until_complete(app_close_event.wait())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
