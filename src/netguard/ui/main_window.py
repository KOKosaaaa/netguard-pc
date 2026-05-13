"""Main UI window for NetGuard Desktop - dark cards layout."""
from __future__ import annotations

import asyncio
from typing import Any

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QSize,
    Qt,
    QTimer,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from . import i18n
from .app_controller import AppController
from .server_card import ServerCard


class MainWindow(QMainWindow):
    def __init__(self, controller: AppController) -> None:
        super().__init__()
        self.controller = controller
        self.setWindowTitle("NetGuard Desktop")
        self.resize(900, 640)
        self.setMinimumSize(640, 480)

        self._cards: dict[int, ServerCard] = {}
        self._filter_text: str = ""
        self._sort_mode: str = "default"  # "default" | "ping" | "name" | "country"
        self._connected_profile_id: int | None = None
        self._connecting_profile_id: int | None = None

        # Debounce filter input - the card list is 50+ items in steady state,
        # rebuilding it for every keystroke is the most visible jank source.
        self._filter_debounce = QTimer(self)
        self._filter_debounce.setSingleShot(True)
        self._filter_debounce.setInterval(180)
        self._filter_debounce.timeout.connect(self._apply_filter_now)

        # Pulsing dot timer for the "connecting" state on the status banner.
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(600)
        self._pulse_timer.timeout.connect(self._tick_pulse)
        self._pulse_phase = False

        self._build_ui()
        self._wire_signals()
        self._retranslate()
        i18n.on_change(self._retranslate)
        self._reload_list()

    # ---------- UI construction ----------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_top_bar())
        outer.addWidget(self._build_status_banner())

        # Server list
        self.list_widget = QListWidget()
        self.list_widget.setObjectName("serverList")
        self.list_widget.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list_widget.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.list_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        outer.addWidget(self.list_widget, 1)

        # Status bar
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready.")

    def _build_top_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("topBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)

        # Search
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search servers (DE, RU, Reality, ...)")
        self.search_input.setClearButtonEnabled(True)
        layout.addWidget(self.search_input, 1)

        # Sort dropdown - text retranslated in _retranslate()
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("", "default")
        self.sort_combo.addItem("", "ping")
        self.sort_combo.addItem("", "country")
        self.sort_combo.addItem("", "name")
        self.sort_combo.setMinimumWidth(160)
        layout.addWidget(self.sort_combo)

        # Action buttons (text set by _retranslate)
        self.btn_add = QPushButton("")
        self.btn_add.setProperty("role", "primary")
        self.btn_refresh = QPushButton("")
        self.btn_ping = QPushButton("")
        self.btn_settings = QPushButton("")

        for b in (self.btn_add, self.btn_refresh, self.btn_ping, self.btn_settings):
            layout.addWidget(b)

        return bar

    def _build_status_banner(self) -> QWidget:
        wrap = QWidget()
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(14, 10, 14, 10)
        wl.setSpacing(0)

        self.status_banner = QFrame()
        self.status_banner.setObjectName("statusBanner")
        bl = QHBoxLayout(self.status_banner)
        bl.setContentsMargins(14, 10, 14, 10)
        bl.setSpacing(8)

        self.lbl_status_dot = QLabel("●")
        self.lbl_status_dot.setStyleSheet("color: #6e7681; font-size: 18px;")
        bl.addWidget(self.lbl_status_dot)

        self.lbl_status_text = QLabel("Disconnected")
        self.lbl_status_text.setProperty("role", "secondary")
        bl.addWidget(self.lbl_status_text)

        bl.addStretch(1)

        self.btn_disconnect_main = QPushButton("")
        self.btn_disconnect_main.setProperty("role", "danger")
        self.btn_disconnect_main.setVisible(False)
        bl.addWidget(self.btn_disconnect_main)

        wl.addWidget(self.status_banner)
        return wrap

    def _wire_signals(self) -> None:
        self.btn_add.clicked.connect(self._on_add_subscription)
        self.btn_refresh.clicked.connect(self._on_refresh)
        self.btn_ping.clicked.connect(self._on_ping_all)
        self.btn_settings.clicked.connect(self._on_settings)
        self.btn_disconnect_main.clicked.connect(self._on_disconnect)
        self.search_input.textChanged.connect(self._on_filter_changed)
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)

        c = self.controller
        c.subscriptionsChanged.connect(self._reload_list)
        c.profilesChanged.connect(self._reload_list)
        c.connectionStateChanged.connect(self._on_state_change)
        c.fetchProgress.connect(self._on_progress)
        c.fetchError.connect(self._on_error)
        c.pingUpdated.connect(self._on_ping_updated)

    # ---------- i18n ----------

    def _retranslate(self) -> None:
        from . import i18n as _i

        self.search_input.setPlaceholderText(_i.t("search.placeholder"))
        self.btn_add.setText(_i.t("btn.add_subscription"))
        self.btn_refresh.setText(_i.t("btn.refresh"))
        self.btn_ping.setText(_i.t("btn.ping_all"))
        self.btn_settings.setText(_i.t("btn.settings"))
        self.btn_disconnect_main.setText(_i.t("btn.disconnect"))

        # Sort combo: keep current data, refresh display.
        labels = [
            ("default", _i.t("sort.default")),
            ("ping", _i.t("sort.ping")),
            ("country", _i.t("sort.country")),
            ("name", _i.t("sort.name")),
        ]
        for i, (_k, label) in enumerate(labels):
            self.sort_combo.setItemText(i, label)

        # If list is empty (placeholder shown) update its text too.
        if self.list_widget.count() == 1:
            w = self.list_widget.itemWidget(self.list_widget.item(0))
            if isinstance(w, QLabel):
                w.setText(_i.t("placeholder.no_subs"))

        # Reload list so section headers + status banner pick up translations.
        if not self.controller.supervisor_status().running:
            self.lbl_status_text.setText(_i.t("status.disconnected"))
        self._reload_list()

    # ---------- list maintenance ----------

    def _reload_list(self) -> None:
        self.list_widget.clear()
        self._cards.clear()

        rows = self.controller.list_profiles()
        if not rows:
            placeholder = QLabel(
                "No subscriptions yet.\n\nClick '+ Subscription' to start."
            )
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            placeholder.setProperty("role", "muted")
            placeholder.setStyleSheet("padding: 80px;")
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 200))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, placeholder)
            return

        # Apply filter
        ft = self._filter_text.lower().strip()
        filtered = [r for r in rows if self._row_matches(r, ft)] if ft else list(rows)

        # Apply sort
        from .theme import country_from_name as _cn

        if self._sort_mode == "ping":
            filtered.sort(key=lambda r: (r["last_ping_ms"] < 0, r["last_ping_ms"] if r["last_ping_ms"] >= 0 else 99999))
        elif self._sort_mode == "country":
            filtered.sort(key=lambda r: (_cn(r["name"], r["address"]), r["sort_order"]))
        elif self._sort_mode == "name":
            filtered.sort(key=lambda r: r["name"].lower())

        # Group by subscription so each block gets its own iOS section header.
        # When the user is sorting (not "default"), we still group but the
        # within-group order respects the chosen sort.
        subs = {s["id"]: s for s in self.controller.list_subscriptions()}
        groups: dict[int, list[dict[str, Any]]] = {}
        order: list[int] = []
        for r in filtered:
            sid = r["subscription_id"]
            if sid not in groups:
                groups[sid] = []
                order.append(sid)
            groups[sid].append(r)

        for sid in order:
            sub = subs.get(sid)
            sub_name = (sub or {}).get("name") or "Unknown subscription"
            group_rows = groups[sid]
            self._append_section_header(sub_name, len(group_rows))

            n = len(group_rows)
            for i, row in enumerate(group_rows):
                card = ServerCard(row)
                if n == 1:
                    card.set_position("only")
                elif i == 0:
                    card.set_position("first")
                elif i == n - 1:
                    card.set_position("last")
                else:
                    card.set_position("middle")
                card.connectClicked.connect(self._on_card_connect)
                card.disconnectClicked.connect(self._on_card_disconnect)
                if self._connected_profile_id == row["id"]:
                    card.set_connected(True)
                item = QListWidgetItem()
                item.setSizeHint(QSize(0, 66))
                item.setFlags(Qt.ItemFlag.NoItemFlags)
                self.list_widget.addItem(item)
                self.list_widget.setItemWidget(item, card)
                self._cards[row["id"]] = card

    def _append_section_header(self, name: str, count: int) -> None:
        from . import i18n as _i

        wrap = QWidget()
        h = QHBoxLayout(wrap)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        title = QLabel(name.upper())
        title.setProperty("role", "sectionHeader")
        h.addWidget(title)
        h.addStretch(1)
        unit = _i.t("list.server" if count == 1 else "list.servers")
        cnt = QLabel(f"{count} {unit}")
        cnt.setProperty("role", "sectionCount")
        h.addWidget(cnt)

        item = QListWidgetItem()
        item.setSizeHint(QSize(0, 36))
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        self.list_widget.addItem(item)
        self.list_widget.setItemWidget(item, wrap)

    @staticmethod
    def _row_matches(row: dict[str, Any], ft: str) -> bool:
        hay = (
            f"{row.get('name','')} {row.get('protocol','')} "
            f"{row.get('address','')} {row.get('port','')}"
        ).lower()
        return all(part in hay for part in ft.split())

    def _on_filter_changed(self, text: str) -> None:
        # Debounce: only rebuild the list after the user stops typing.
        self._filter_text = text
        self._filter_debounce.start()

    def _apply_filter_now(self) -> None:
        # Fast path: if the filter is short enough and we only need to hide
        # rows (no sort change), just toggle visibility on existing items
        # instead of recreating all 24+ widgets.
        if self._sort_mode == "default":
            self._toggle_visibility_only()
            return
        self._reload_list()

    def _toggle_visibility_only(self) -> None:
        ft = self._filter_text.lower().strip()
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            widget = self.list_widget.itemWidget(item)
            if isinstance(widget, ServerCard):
                visible = not ft or self._row_matches(widget.row, ft)
                item.setHidden(not visible)
            # Section headers: if all children of this group end up hidden we
            # could hide the header too. Cheap heuristic: keep them visible.

    def _on_sort_changed(self) -> None:
        self._sort_mode = self.sort_combo.currentData()
        self._reload_list()

    def _on_ping_updated(self, profile_id: int, ms: int) -> None:
        card = self._cards.get(profile_id)
        if card is None:
            return
        # Patch the in-memory row and re-render that card only.
        card.row["last_ping_ms"] = ms
        card.update_from_row(card.row)

    # ---------- connection state ----------

    def _on_state_change(self, status) -> None:
        # Any state transition leaves the "connecting" pulse state.
        self._connecting_profile_id = None
        self._pulse_timer.stop()

        if status.running:
            from . import i18n as _i

            name = status.profile_name or "?"
            live = "OK" if status.last_liveness_ok else "..."
            self.lbl_status_dot.setStyleSheet("color: #30d158; font-size: 18px;")
            self.lbl_status_text.setText(f"<b>{_i.t('status.connected')}</b>  ·  {name}  ·  clash-api: {live}")
            self.btn_disconnect_main.setVisible(True)
            self.btn_disconnect_main.setEnabled(True)
            self.status_banner.setProperty("connected", "true")
            self.status_banner.style().unpolish(self.status_banner)
            self.status_banner.style().polish(self.status_banner)
            cur = self.controller.current_profile_id
            self._connected_profile_id = cur
            for pid, card in self._cards.items():
                card.set_connected(pid == cur)
                # Re-enable the per-card button (cleared whatever
                # "Connecting..." text we set on click)
                card._btn.setEnabled(True)
        else:
            from . import i18n as _i

            self.lbl_status_dot.setStyleSheet("color: rgba(235, 235, 245, 0.3); font-size: 18px;")
            self.lbl_status_text.setText(
                _i.t("status.disconnected")
                + (f"  ·  exit code {status.exit_code}" if status.exit_code is not None and status.exit_code != 0 else "")
            )
            self.btn_disconnect_main.setVisible(False)
            self.status_banner.setProperty("connected", "false")
            self.status_banner.style().unpolish(self.status_banner)
            self.status_banner.style().polish(self.status_banner)
            self._connected_profile_id = None
            for card in self._cards.values():
                card.set_connected(False)
                card._btn.setEnabled(True)

    # ---------- handlers ----------

    def _on_progress(self, msg: str) -> None:
        self.statusBar().showMessage(msg, 4000)

    def _on_error(self, msg: str) -> None:
        QMessageBox.warning(self, "NetGuard Desktop", msg)
        self.statusBar().showMessage(f"error: {msg}", 6000)

    def _on_add_subscription(self) -> None:
        url, ok = QInputDialog.getText(
            self,
            "Add subscription",
            "Subscription URL:",
        )
        if not ok or not url.strip():
            return
        # Name is derived from the URL host/path automatically - the user
        # asked us to stop pestering them with a second prompt
        # (kokos: 2026-05-14).
        from ..core.subs import derive_subscription_name

        name = derive_subscription_name(url)
        self._launch(self.controller.add_and_fetch_subscription(name, url.strip()))

    def _on_refresh(self) -> None:
        subs = self.controller.list_subscriptions()
        if not subs:
            self.statusBar().showMessage("No subscriptions to refresh.", 3000)
            return
        for s in subs:
            self._launch(self.controller.refresh_subscription(s["id"]))

    def _on_ping_all(self) -> None:
        self.statusBar().showMessage("pinging...", 3000)
        self._launch(self._run_ping())

    async def _run_ping(self) -> None:
        await self.controller.ping_all()
        self.statusBar().showMessage("ping complete", 3000)

    def _on_disconnect(self) -> None:
        self._launch(self.controller.stop_tunnel())

    def _on_card_connect(self, profile_id: int) -> None:
        # Visible feedback BEFORE the async task starts - otherwise the user
        # clicks Connect and nothing happens for ~1 second until sing-box
        # boots and emits the first state change.
        self._enter_connecting_state(profile_id)
        self._launch(self.controller.start_tunnel(profile_id))

    def _on_card_disconnect(self, profile_id: int) -> None:
        # Optimistic UI: dim the card immediately, supervisor stop is fast
        # but spawning a process kill still has ~50-200ms latency.
        card = self._cards.get(profile_id)
        if card is not None:
            card._btn.setEnabled(False)
            card._btn.setText("...")
        self._launch(self.controller.stop_tunnel())

    def _enter_connecting_state(self, profile_id: int) -> None:
        from . import i18n as _i

        self._connecting_profile_id = profile_id
        # Banner
        self.lbl_status_dot.setStyleSheet("color: #ffd60a; font-size: 18px;")
        prof = self.controller.storage.get_profile(profile_id)
        name = (prof or {}).get("name", "...")
        self.lbl_status_text.setText(f"{_i.t('status.connecting')} · {name}")
        self.btn_disconnect_main.setVisible(False)
        self._pulse_timer.start()
        # Card
        card = self._cards.get(profile_id)
        if card is not None:
            card._btn.setEnabled(False)
            card._btn.setText(_i.t("btn.connecting"))

    def _tick_pulse(self) -> None:
        if self._connecting_profile_id is None:
            self._pulse_timer.stop()
            return
        self._pulse_phase = not self._pulse_phase
        color = "#ffd60a" if self._pulse_phase else "rgba(255, 214, 10, 0.35)"
        self.lbl_status_dot.setStyleSheet(f"color: {color}; font-size: 18px;")

    def _on_settings(self) -> None:
        from .settings_dialog import SettingsDialog

        dlg = SettingsDialog(self.controller, self)
        if dlg.exec():
            self.controller.reload_settings()
            self.statusBar().showMessage("settings saved", 3000)

    # ---------- async helper ----------

    def _launch(self, coro) -> None:
        loop = asyncio.get_event_loop()
        loop.create_task(coro)

    # ---------- closing ----------

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        # Hide to tray instead of quit (parent app set quitOnLastWindowClosed=False)
        event.ignore()
        self.hide()
