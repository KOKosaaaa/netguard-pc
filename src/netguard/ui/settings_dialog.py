"""Settings dialog - iOS Settings.app inspired.

We keep a single column of grouped iOS-style rows: each section starts with
an uppercase muted header, then a rounded surface holds the rows. Each row
is a horizontal layout: label on the left, control on the right, optional
help text below as a footer label.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import autostart, i18n
from .app_controller import AppController
from .widgets import IOSToggle


# ============================================================
# Reusable iOS-style building blocks
# ============================================================

class GroupedSection(QFrame):
    """A rounded surface that hosts a vertical list of rows separated by
    hairline dividers. iOS Settings.app uses one of these per logical
    group (Tunnel / System / Diagnostics / ...).
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("settingsSection")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    def add_row(self, row: QWidget) -> None:
        # Row count BEFORE we add; first row should have no divider.
        idx = self._layout.count()
        if idx > 0:
            divider = QFrame()
            divider.setObjectName("settingsDivider")
            divider.setFixedHeight(1)
            self._layout.addWidget(divider)
        self._layout.addWidget(row)


def _section_header(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setProperty("role", "sectionHeader")
    return lbl


def _section_footer(text: str) -> QLabel:
    """Muted help text shown beneath a section."""
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setProperty("role", "sectionFooter")
    return lbl


def _row(label_text: str, control: QWidget) -> QWidget:
    """One row inside a GroupedSection: left label, right-aligned control."""
    w = QWidget()
    w.setObjectName("settingsRow")
    h = QHBoxLayout(w)
    h.setContentsMargins(16, 11, 16, 11)
    h.setSpacing(12)
    lbl = QLabel(label_text)
    lbl.setProperty("role", "rowLabel")
    h.addWidget(lbl, 1)
    h.addWidget(control, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return w


# ============================================================
# Sidebar navigation (iOS Preferences sidebar style)
# ============================================================

class _SettingsList(QListWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("settingsNav")
        self.setFixedWidth(180)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)


# ============================================================
# Main dialog
# ============================================================

class SettingsDialog(QDialog):
    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(i18n.t("settings.title"))
        self.resize(780, 540)

        self._build_ui()
        self._retranslate()
        self._load()

    # ---------- building ----------

    def _build_ui(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left sidebar
        self.nav = _SettingsList()
        self.nav.currentRowChanged.connect(self._on_nav)
        outer.addWidget(self.nav)

        # Right page stack inside a scroll area
        self.stack = QStackedWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.stack)
        scroll.setObjectName("settingsScroll")

        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)
        right_col.addWidget(scroll, 1)

        # Save/Cancel buttons docked at the bottom of the right column.
        btn_row = QFrame()
        btn_row.setObjectName("settingsButtons")
        bl = QHBoxLayout(btn_row)
        bl.setContentsMargins(16, 12, 16, 12)
        bl.addStretch(1)
        self.bb = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save
        )
        self.bb.button(QDialogButtonBox.StandardButton.Save).setProperty("role", "primary")
        self.bb.accepted.connect(self._save_and_close)
        self.bb.rejected.connect(self.reject)
        bl.addWidget(self.bb)
        right_col.addWidget(btn_row)

        right_wrap = QWidget()
        right_wrap.setLayout(right_col)
        outer.addWidget(right_wrap, 1)

        # Build pages
        self._page_tunnel = self._build_tunnel_page()
        self._page_subs = self._build_subs_page()
        self._page_system = self._build_system_page()
        self._page_language = self._build_language_page()
        for p in (self._page_tunnel, self._page_subs, self._page_system, self._page_language):
            self.stack.addWidget(p)

        # Sidebar items - Segoe Fluent Icons (Windows 11) / MDL2 fallback give
        # clean monochrome glyphs that scale with text.  Codepoints:
        #   E83E - settings tunnel shield        (alt: E72E network)
        #   E704 - subscription / cloud
        #   E713 - settings cog
        #   F2B7 - globe (language)
        nav_icons = ["\uE83E", "\uE704", "\uE713", "\uF2B7"]
        for icon in nav_icons:
            it = QListWidgetItem("")
            it.setData(Qt.ItemDataRole.UserRole, icon)
            self.nav.addItem(it)
        self.nav.setCurrentRow(0)

    # ---------- pages ----------

    def _page_wrap(self, title_key: str) -> tuple[QWidget, QVBoxLayout]:
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication

        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(28, 24, 28, 24)
        v.setSpacing(8)
        title = QLabel("")
        title.setProperty("role", "pageTitle")
        # Inherit the app-wide chosen family (Inter or Segoe UI Variable)
        # via QApplication.font(); that way the font follows the global
        # choice and we never end up forcing Segoe UI when Inter is loaded.
        f = QFont(QApplication.font().family(), 16)
        f.setWeight(QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -0.4)
        title.setFont(f)
        self._page_titles[title_key] = title
        v.addWidget(title)
        v.addSpacing(8)
        return page, v

    _page_titles: dict[str, QLabel] = {}

    def _build_tunnel_page(self) -> QWidget:
        self._page_titles = {}
        page, v = self._page_wrap("settings.tab.tunnel")

        # VPN section: MTU + stack
        self._vpn_hdr = _section_header("")
        v.addWidget(self._vpn_hdr)
        sec1 = GroupedSection()

        self._spin_mtu = QSpinBox()
        self._spin_mtu.setRange(576, 1500)
        self._spin_mtu.setSingleStep(20)
        self._spin_mtu.setSuffix(" b")
        self._spin_mtu.setFixedWidth(110)
        self._row_mtu_label = QLabel("")
        sec1.add_row(_row_with_ref("settings.mtu", self._spin_mtu, self._row_mtu_label))

        self._combo_stack = QComboBox()
        self._combo_stack.addItems(["system", "gvisor", "mixed"])
        self._combo_stack.setFixedWidth(140)
        self._row_stack_label = QLabel("")
        sec1.add_row(_row_with_ref("settings.stack", self._combo_stack, self._row_stack_label))
        v.addWidget(sec1)
        self._vpn_help = _section_footer("")
        v.addWidget(self._vpn_help)

        v.addSpacing(12)

        # Routing section: TUN + strict route
        self._routing_hdr = _section_header("")
        v.addWidget(self._routing_hdr)
        sec2 = GroupedSection()

        self._chk_tun = IOSToggle()
        self._row_tun_label = QLabel("")
        sec2.add_row(_row_with_ref("settings.tun", self._chk_tun, self._row_tun_label))

        self._chk_strict = IOSToggle()
        self._row_strict_label = QLabel("")
        sec2.add_row(_row_with_ref("settings.strict_route", self._chk_strict, self._row_strict_label))

        v.addWidget(sec2)
        self._routing_help = _section_footer("")
        v.addWidget(self._routing_help)
        v.addStretch(1)
        return page

    def _build_subs_page(self) -> QWidget:
        page, v = self._page_wrap("settings.tab.subs")
        self._subs_hdr = _section_header("")
        v.addWidget(self._subs_hdr)
        sec = GroupedSection()
        self._sub_list = QListWidget()
        self._sub_list.setObjectName("subList")
        self._sub_list.setMinimumHeight(220)
        wrap_sub = QWidget()
        wl = QVBoxLayout(wrap_sub)
        wl.setContentsMargins(8, 8, 8, 8)
        wl.addWidget(self._sub_list)
        sec.add_row(wrap_sub)
        v.addWidget(sec)

        btns = QHBoxLayout()
        btns.setContentsMargins(0, 8, 0, 0)
        self._btn_sub_add = QPushButton("")
        self._btn_sub_add.setProperty("role", "primary")
        self._btn_sub_add.clicked.connect(self._add_sub)
        self._btn_sub_remove = QPushButton("")
        self._btn_sub_remove.setProperty("role", "danger")
        self._btn_sub_remove.clicked.connect(self._remove_sub)
        btns.addWidget(self._btn_sub_add)
        btns.addWidget(self._btn_sub_remove)
        btns.addStretch(1)
        v.addLayout(btns)
        v.addStretch(1)
        return page

    def _build_system_page(self) -> QWidget:
        page, v = self._page_wrap("settings.tab.system")

        # Startup section
        self._startup_hdr = _section_header("")
        v.addWidget(self._startup_hdr)
        sec = GroupedSection()
        self._chk_autostart = IOSToggle()
        self._row_autostart_label = QLabel("")
        sec.add_row(_row_with_ref("settings.autostart", self._chk_autostart, self._row_autostart_label))
        v.addWidget(sec)
        self._autostart_help = _section_footer("")
        v.addWidget(self._autostart_help)

        v.addSpacing(12)

        # Diagnostics section
        self._diag_hdr = _section_header("")
        v.addWidget(self._diag_hdr)
        sec2 = GroupedSection()
        self._row_open_logs_label = QLabel("")
        self._btn_open_logs = QPushButton("")
        self._btn_open_logs.clicked.connect(self._open_logs)
        sec2.add_row(_row_with_ref("settings.open_logs", self._btn_open_logs, self._row_open_logs_label))
        v.addWidget(sec2)
        v.addStretch(1)
        return page

    def _build_language_page(self) -> QWidget:
        page, v = self._page_wrap("settings.tab.language")
        self._lang_hdr = _section_header("")
        v.addWidget(self._lang_hdr)
        sec = GroupedSection()
        self._combo_lang = QComboBox()
        for code, label in i18n.LANGS:
            self._combo_lang.addItem(label, code)
        self._combo_lang.setFixedWidth(220)
        self._combo_lang.currentIndexChanged.connect(self._on_lang_change)
        self._row_lang_label = QLabel("")
        sec.add_row(_row_with_ref("settings.lang", self._combo_lang, self._row_lang_label))
        v.addWidget(sec)
        self._lang_help = _section_footer("")
        v.addWidget(self._lang_help)
        v.addStretch(1)
        return page

    # ---------- i18n ----------

    def _retranslate(self) -> None:
        self.setWindowTitle(i18n.t("settings.title"))
        # Sidebar entries
        nav_keys = [
            "settings.tab.tunnel",
            "settings.tab.subs",
            "settings.tab.system",
            "settings.tab.language",
        ]
        for i, k in enumerate(nav_keys):
            item = self.nav.item(i)
            icon = item.data(Qt.ItemDataRole.UserRole) or ""
            # Two non-breaking spaces between icon and label so the label
            # always lines up regardless of glyph width.
            item.setText(f"{icon}\u2002\u2002{i18n.t(k)}")
        # Page titles
        for k, lbl in self._page_titles.items():
            lbl.setText(i18n.t(k))
        # Section headers
        self._vpn_hdr.setText(i18n.t("settings.section.vpn"))
        self._routing_hdr.setText(i18n.t("settings.section.routing"))
        self._subs_hdr.setText(i18n.t("settings.tab.subs"))
        self._startup_hdr.setText(i18n.t("settings.startup"))
        self._diag_hdr.setText(i18n.t("settings.diagnostics"))
        self._lang_hdr.setText(i18n.t("settings.lang"))
        # Row labels
        self._row_mtu_label.setText(i18n.t("settings.mtu"))
        self._row_stack_label.setText(i18n.t("settings.stack"))
        self._row_strict_label.setText(i18n.t("settings.strict_route"))
        self._row_tun_label.setText(i18n.t("settings.tun"))
        self._row_autostart_label.setText(i18n.t("settings.autostart"))
        self._row_open_logs_label.setText(i18n.t("settings.open_logs"))
        self._row_lang_label.setText(i18n.t("settings.lang"))
        # Footers
        self._vpn_help.setText(
            i18n.t("settings.mtu.help") + "\n" + i18n.t("settings.stack.help")
        )
        self._routing_help.setText(
            i18n.t("settings.tun.help") + "\n" + i18n.t("settings.strict_route.help")
        )
        self._autostart_help.setText(i18n.t("settings.autostart.help"))
        self._lang_help.setText(i18n.t("settings.lang.help"))
        # Buttons
        self._btn_sub_add.setText(i18n.t("settings.subs.add"))
        self._btn_sub_remove.setText(i18n.t("settings.subs.remove"))
        self._btn_open_logs.setText(i18n.t("settings.open_logs"))
        # Save / Cancel
        self.bb.button(QDialogButtonBox.StandardButton.Save).setText(i18n.t("settings.save"))
        self.bb.button(QDialogButtonBox.StandardButton.Cancel).setText(i18n.t("settings.cancel"))

    def _on_lang_change(self) -> None:
        # Live-preview: applying the language updates everything in this
        # dialog (and in MainWindow) without waiting for Save.
        code = self._combo_lang.currentData()
        if code:
            i18n.set_lang(code)
            self._retranslate()

    # ---------- nav ----------

    def _on_nav(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)

    # ---------- load / save ----------

    def _load(self) -> None:
        s = self.controller.storage
        self._spin_mtu.setValue(int(s.get_setting("tunnel.mtu", "1380") or "1380"))
        stack = s.get_setting("tunnel.stack", "system") or "system"
        idx = self._combo_stack.findText(stack)
        if idx >= 0:
            self._combo_stack.setCurrentIndex(idx)
        self._chk_strict.setChecked(s.get_setting("tunnel.strict_route", "0") == "1")
        self._chk_tun.setChecked((s.get_setting("tunnel.include_tun", "1") or "1") == "1")
        self._chk_autostart.setChecked(autostart.is_enabled())

        lang = s.get_setting("ui.lang", i18n.current_lang()) or i18n.current_lang()
        idx = self._combo_lang.findData(lang)
        if idx >= 0:
            self._combo_lang.setCurrentIndex(idx)

        self._refresh_subs()

    def _refresh_subs(self) -> None:
        self._sub_list.clear()
        for sub in self.controller.list_subscriptions():
            item = QListWidgetItem(f"{sub['name']}  ·  {self._redact(sub['url'])}")
            item.setData(Qt.ItemDataRole.UserRole, sub["id"])
            self._sub_list.addItem(item)

    @staticmethod
    def _redact(url: str) -> str:
        if "/" not in url:
            return url
        base, _, tail = url.rpartition("/")
        if len(tail) > 8:
            tail = tail[:4] + "..." + tail[-4:]
        return f"{base}/{tail}"

    def _save_and_close(self) -> None:
        s = self.controller.storage
        s.set_setting("tunnel.mtu", str(self._spin_mtu.value()))
        s.set_setting("tunnel.stack", self._combo_stack.currentText())
        s.set_setting("tunnel.strict_route", "1" if self._chk_strict.isChecked() else "0")
        s.set_setting("tunnel.include_tun", "1" if self._chk_tun.isChecked() else "0")
        s.set_setting("ui.lang", self._combo_lang.currentData() or "en")

        want_autostart = self._chk_autostart.isChecked()
        if want_autostart and not autostart.is_enabled():
            try:
                autostart.enable()
            except Exception as e:
                QMessageBox.warning(self, "Autostart", f"Failed to enable: {e}")
        elif not want_autostart and autostart.is_enabled():
            try:
                autostart.disable()
            except Exception as e:
                QMessageBox.warning(self, "Autostart", f"Failed to disable: {e}")

        self.accept()

    # ---------- subs buttons ----------

    def _add_sub(self) -> None:
        url, ok = QInputDialog.getText(
            self, i18n.t("dlg.add_sub.title"), i18n.t("dlg.add_sub.url")
        )
        if not ok or not url.strip():
            return
        import asyncio

        from ..core.subs import derive_subscription_name

        name = derive_subscription_name(url)
        loop = asyncio.get_event_loop()
        loop.create_task(
            self.controller.add_and_fetch_subscription(name, url.strip())
        )
        from PySide6.QtCore import QTimer

        QTimer.singleShot(1500, self._refresh_subs)

    def _remove_sub(self) -> None:
        item = self._sub_list.currentItem()
        if item is None:
            return
        sub_id = item.data(Qt.ItemDataRole.UserRole)
        confirm = QMessageBox.question(
            self,
            i18n.t("settings.subs.remove"),
            i18n.t("settings.subs.confirm_remove"),
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.controller.remove_subscription(sub_id)
            self._refresh_subs()

    def _open_logs(self) -> None:
        import os
        import subprocess

        from ..core.supervisor import PERSISTENT_LOG_DIR

        PERSISTENT_LOG_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(PERSISTENT_LOG_DIR))  # type: ignore[attr-defined]
        except Exception:
            subprocess.run(["explorer", str(PERSISTENT_LOG_DIR)])


# Helper that wraps _row but lets us retain a reference to the QLabel inside.
def _row_with_ref(label_key: str, control: QWidget, label_ref: QLabel) -> QWidget:
    """Like `_row`, but the caller provided the QLabel so we can re-translate."""
    w = QWidget()
    w.setObjectName("settingsRow")
    h = QHBoxLayout(w)
    h.setContentsMargins(16, 11, 16, 11)
    h.setSpacing(12)
    label_ref.setProperty("role", "rowLabel")
    label_ref.setText(label_key)  # placeholder, replaced by _retranslate
    h.addWidget(label_ref, 1)
    h.addWidget(control, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return w
