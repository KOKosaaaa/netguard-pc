"""ServerCard widget - one row in an iOS-style grouped list.

Cards share a single rounded surface: only the first/last in a group has
top/bottom corners rounded.  Position is set by the parent via
`set_position()` which writes a "position" property the stylesheet reads.
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from . import i18n
from .theme import (
    country_from_name,
    ping_role,
    protocol_badge_role,
)


class ServerCard(QFrame):
    """One row of the grouped server list."""

    connectClicked = Signal(int)
    disconnectClicked = Signal(int)

    def __init__(self, row: dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self.profile_id: int = row["id"]
        self.row = row
        self._connected = False

        self.setObjectName("serverCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(66)
        self.setMaximumHeight(66)

        self._build()
        self.update_from_row(row)

    # ---------- construction ----------

    def _build(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 10, 12, 10)
        outer.setSpacing(12)

        # Title + subtitle column (left, expanding)
        col = QVBoxLayout()
        col.setSpacing(2)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self._title = QLabel("...")
        self._title.setProperty("role", "cardTitle")
        self._title.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        # Inherit app-wide family (Inter or system fallback) and bump weight.
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QApplication

        tf = QFont(QApplication.font().family(), 10)
        tf.setWeight(QFont.Weight.DemiBold)
        self._title.setFont(tf)
        title_row.addWidget(self._title, 1)
        col.addLayout(title_row)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        # Country chip - small monochrome pill.
        self._flag = QLabel("XX")
        self._flag.setProperty("role", "cardFlag")
        self._flag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._flag.setFixedSize(34, 22)
        meta_row.addWidget(self._flag)
        # Protocol badge - just colored text now, no background.
        self._badge = QLabel("")
        self._badge.setProperty("role", "badge")
        self._badge.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        meta_row.addWidget(self._badge)
        # Address (muted) - filler
        self._addr = QLabel("")
        self._addr.setProperty("role", "cardAddr")
        meta_row.addWidget(self._addr)
        meta_row.addStretch(1)
        col.addLayout(meta_row)

        outer.addLayout(col, 1)

        # Right column: ping + button stacked
        self._ping = QLabel("- ms")
        self._ping.setProperty("role", "pingUnknown")
        self._ping.setFixedWidth(54)
        self._ping.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(self._ping)

        self._btn = QPushButton(i18n.t("btn.connect"))
        self._btn.setProperty("role", "primary")
        self._btn.setFixedHeight(30)
        self._btn.setMinimumWidth(96)
        self._btn.clicked.connect(self._on_btn)
        outer.addWidget(self._btn)

    # ---------- update ----------

    def update_from_row(self, row: dict[str, Any]) -> None:
        self.row = row
        proto = str(row.get("protocol", ""))
        name = str(row.get("name", ""))
        addr = str(row.get("address", ""))
        port = int(row.get("port", 0))
        ping = int(row.get("last_ping_ms", -1))

        # Country chip
        country = country_from_name(name, addr)
        self._flag.setText(country if country != "XX" else "??")

        # Title - strip leading emoji marks because the country chip already
        # gives us a glyph and the name is usually like "🚀 1. DE1 Быстрый - Reality"
        clean_name = name
        for hint in ("🚀", "🇩🇪", "🇫🇮", "🇷🇺", "🇺🇸", "🇳🇱", "🛡", "☁", "⚡", "🔒", "🌐"):
            clean_name = clean_name.replace(hint, "")
        clean_name = clean_name.strip(" .-—")
        self._title.setText(clean_name or addr)

        # Badge
        sec = ""
        flow = ""
        payload = row.get("payload_json")
        if payload:
            import json
            try:
                d = json.loads(payload)
                sec = d.get("security", "")
                flow = d.get("flow", "")
            except (json.JSONDecodeError, TypeError):
                pass
        text, role = protocol_badge_role(proto, sec, flow)
        self._badge.setText(text)
        self._badge.setProperty("role", role)
        self._badge.style().unpolish(self._badge)
        self._badge.style().polish(self._badge)

        # Address line - keep it small and unobtrusive
        self._addr.setText(f"·  {addr}:{port}")

        # Ping
        self._ping.setText(f"{ping} ms" if ping >= 0 else "")
        new_role = ping_role(ping)
        self._ping.setProperty("role", new_role)
        self._ping.style().unpolish(self._ping)
        self._ping.style().polish(self._ping)

    def set_position(self, position: str) -> None:
        """`position` is one of: 'first', 'middle', 'last', 'only'.

        Stylesheet rounds the first/last corners; middle rows are flat.
        """
        self.setProperty("position", position)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_connected(self, on: bool) -> None:
        if on == self._connected:
            return
        self._connected = on
        self.setProperty("connected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        if on:
            self._btn.setText(i18n.t("btn.disconnect"))
            self._btn.setProperty("role", "danger")
        else:
            self._btn.setText(i18n.t("btn.connect"))
            self._btn.setProperty("role", "primary")
        self._btn.style().unpolish(self._btn)
        self._btn.style().polish(self._btn)

    # ---------- internal ----------

    def _on_btn(self) -> None:
        if self._connected:
            self.disconnectClicked.emit(self.profile_id)
        else:
            self.connectClicked.emit(self.profile_id)
