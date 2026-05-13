"""Dark theme stylesheet + helpers - iOS / SF Pro inspired.

We follow Apple's iOS 17 dark palette: near-black background, solid card
surface, hairline separators, text in pure white at three opacity tiers,
system colors used sparingly (blue accent, green/yellow/red status only).

No saturated "badge" backgrounds - protocol labels are tinted text only,
which keeps the card surface visually quiet.
"""
from __future__ import annotations

# iOS-style palette (matches Apple's dark mode system colors)
BG_DEEP = "#000000"        # window background (pitch black like iOS dark)
BG_PANEL = "#1c1c1e"       # cards (systemGray6 dark)
BG_PANEL_HOVER = "#2c2c2e" # systemGray5 dark
BG_INPUT = "#1c1c1e"
BORDER = "rgba(255, 255, 255, 0.08)"     # hairline separator
BORDER_FOCUS = "rgba(10, 132, 255, 0.6)" # systemBlue at 60%

TEXT_PRIMARY = "#ffffff"                  # white
TEXT_SECONDARY = "rgba(235, 235, 245, 0.6)"
TEXT_MUTED = "rgba(235, 235, 245, 0.3)"

ACCENT = "#0a84ff"                # systemBlue (dark)
ACCENT_HOVER = "#409cff"
ACCENT_PRESS = "#0860c0"
ACCENT_DIM = "rgba(10, 132, 255, 0.2)"

SUCCESS = "#30d158"               # systemGreen
WARNING = "#ffd60a"               # systemYellow
DANGER = "#ff453a"                # systemRed
NEUTRAL = "rgba(235, 235, 245, 0.3)"


STYLESHEET = f"""
/* ============== Base ============== */
QMainWindow, QDialog, QWidget {{
    background-color: {BG_DEEP};
    color: {TEXT_PRIMARY};
    /* Variable font: pointSize selects optical-size axis automatically.
       app.setFont() in app.py is the authoritative font setter; QSS only
       handles widgets that bypass setFont (rare). */
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 13px;
}}

QLabel {{
    color: {TEXT_PRIMARY};
    background: transparent;
}}

QLabel[role="muted"] {{
    color: {TEXT_MUTED};
}}

QLabel[role="secondary"] {{
    color: {TEXT_SECONDARY};
}}

/* ============== Buttons ============== */
QPushButton {{
    /* Borderless tinted button - iOS style.  Background is the accent color
       at 20 % alpha, text is the full accent.  No outline. */
    background-color: rgba(120, 120, 128, 0.18);
    color: {TEXT_PRIMARY};
    border: none;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: rgba(120, 120, 128, 0.28);
}}

QPushButton:pressed {{
    background-color: rgba(120, 120, 128, 0.35);
}}

QPushButton:disabled {{
    background-color: rgba(120, 120, 128, 0.10);
    color: {TEXT_MUTED};
}}

QPushButton[role="primary"] {{
    background-color: {ACCENT};
    color: white;
    font-weight: 600;
}}
QPushButton[role="primary"]:hover {{
    background-color: {ACCENT_HOVER};
}}
QPushButton[role="primary"]:pressed {{
    background-color: {ACCENT_PRESS};
}}

QPushButton[role="connected"] {{
    background-color: {SUCCESS};
    color: white;
    font-weight: 600;
}}

QPushButton[role="danger"] {{
    /* iOS uses tinted red, not filled red, for destructive secondary actions */
    background-color: rgba(255, 69, 58, 0.18);
    color: {DANGER};
    font-weight: 600;
}}
QPushButton[role="danger"]:hover {{
    background-color: rgba(255, 69, 58, 0.28);
}}

/* ============== Inputs ============== */
QLineEdit, QSpinBox, QComboBox {{
    background-color: rgba(118, 118, 128, 0.24);  /* iOS .systemFill */
    color: {TEXT_PRIMARY};
    border: none;
    border-radius: 10px;
    padding: 7px 12px;
    selection-background-color: {ACCENT};
}}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    background-color: rgba(118, 118, 128, 0.32);
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QComboBox QAbstractItemView {{
    background-color: {BG_PANEL};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER};
    selection-background-color: {ACCENT_DIM};
}}

QCheckBox {{
    color: {TEXT_PRIMARY};
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {BORDER};
    border-radius: 3px;
    background-color: {BG_INPUT};
}}
QCheckBox::indicator:checked {{
    background-color: {ACCENT};
    border-color: {ACCENT};
    image: none;
}}

/* ============== Tabs / Group / Status ============== */
QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    background-color: {BG_PANEL};
    top: -1px;
}}
QTabBar::tab {{
    background-color: {BG_DEEP};
    color: {TEXT_SECONDARY};
    padding: 8px 16px;
    border: 1px solid {BORDER};
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}}
QTabBar::tab:selected {{
    background-color: {BG_PANEL};
    color: {TEXT_PRIMARY};
    border-bottom: 2px solid {ACCENT};
}}
QTabBar::tab:hover:!selected {{
    color: {TEXT_PRIMARY};
}}

QGroupBox {{
    background-color: {BG_PANEL};
    border: 1px solid {BORDER};
    border-radius: 8px;
    margin-top: 12px;
    padding: 14px 12px 12px 12px;
    font-weight: 500;
    color: {TEXT_PRIMARY};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: {TEXT_SECONDARY};
}}

QStatusBar {{
    background-color: {BG_PANEL};
    color: {TEXT_SECONDARY};
    border-top: 1px solid {BORDER};
}}

/* ============== Server list (QListWidget hosting cards) ============== */
QListWidget#serverList {{
    background-color: {BG_DEEP};
    border: none;
    outline: none;
    padding: 8px 12px;
}}
QListWidget#serverList::item {{
    background-color: transparent;
    border: none;
    margin: 0;
    padding: 0;
}}
QListWidget#serverList::item:selected {{
    background-color: transparent;
}}

/* ============== Server card (iOS grouped-list row) ============== */
/* No per-card frame.  Instead a single rounded container hosts all rows
   with hairline dividers - that is the canonical iOS Settings look.
   We mimic it by giving each card the same surface color and rounding
   only the first/last in JS-land via setProperty("position", ...). */
QFrame#serverCard {{
    background-color: {BG_PANEL};
    border: none;
    border-radius: 0;
    border-top: 1px solid rgba(255, 255, 255, 0.06);
}}
QFrame#serverCard[position="first"] {{
    border-top: none;
    border-top-left-radius: 12px;
    border-top-right-radius: 12px;
}}
QFrame#serverCard[position="last"] {{
    border-bottom-left-radius: 12px;
    border-bottom-right-radius: 12px;
}}
QFrame#serverCard[position="only"] {{
    border-top: none;
    border-radius: 12px;
}}
QFrame#serverCard:hover {{
    background-color: {BG_PANEL_HOVER};
}}
QFrame#serverCard[connected="true"] {{
    background-color: rgba(48, 209, 88, 0.10);
}}

QLabel[role="cardTitle"] {{
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 14px;
    font-weight: 600;
    color: {TEXT_PRIMARY};
    letter-spacing: -0.1px;
}}
QLabel[role="cardAddr"] {{
    color: {TEXT_SECONDARY};
    font-size: 12px;
}}

/* Country chip - iOS uses a tiny gray pill with monochrome text.
   No country-specific tinting - keeps the row visually quiet. */
QLabel[role="cardFlag"] {{
    background-color: rgba(255, 255, 255, 0.08);
    color: {TEXT_PRIMARY};
    border-radius: 6px;
    font-weight: 600;
    font-size: 11px;
    letter-spacing: 0.5px;
    min-width: 34px;
    min-height: 22px;
    max-height: 22px;
    qproperty-alignment: AlignCenter;
}}

/* Protocol badge - no background.  Tinted text, slightly bigger weight.
   Matches how iOS Settings shows secondary metadata like "iCloud Drive". */
QLabel[role="badge"] {{
    background: transparent;
    color: {TEXT_SECONDARY};
    border: none;
    padding: 0;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.5px;
}}
QLabel[role="badgeReality"] {{ color: #af52de; }}     /* systemPurple */
QLabel[role="badgeWS"]      {{ color: #0a84ff; }}     /* systemBlue */
QLabel[role="badgeHy2"]     {{ color: #ff9f0a; }}     /* systemOrange */
QLabel[role="badgeTrojan"]  {{ color: #30d158; }}     /* systemGreen */
QLabel[role="badgeSS"]      {{ color: #ff375f; }}     /* systemPink */

/* Section header above each subscription group - iOS GROUPED INSET TABLE
   uses a small caps label sitting above the rounded card group. */
QLabel[role="sectionHeader"] {{
    color: {TEXT_SECONDARY};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.6px;
    padding: 14px 16px 6px 16px;
    background: transparent;
}}
QLabel[role="sectionCount"] {{
    color: {TEXT_MUTED};
    font-size: 11px;
    font-weight: 500;
    padding: 14px 16px 6px 0;
    background: transparent;
}}

QLabel[role="pingGood"] {{ color: {SUCCESS}; font-weight: 600; font-size: 13px; }}
QLabel[role="pingMid"]  {{ color: {WARNING}; font-weight: 600; font-size: 13px; }}
QLabel[role="pingBad"]  {{ color: {DANGER};  font-weight: 600; font-size: 13px; }}
QLabel[role="pingUnknown"] {{ color: {NEUTRAL}; font-size: 13px; }}

/* ============== Scrollbars ============== */
QScrollBar:vertical {{
    background: {BG_DEEP};
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {BORDER};
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: {TEXT_MUTED};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0;
    background: none;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
}}

/* ============== Settings dialog (iOS Preferences look) ============== */
QListWidget#settingsNav {{
    background-color: {BG_DEEP};
    border: none;
    outline: none;
    border-right: 1px solid rgba(255, 255, 255, 0.06);
    padding: 12px 0;
    /* Mixed font: Segoe Fluent Icons for the Private Use codepoints,
       Segoe UI Variable Text for the label.  Qt picks the right font
       per glyph from this list. */
    font-family: "Segoe Fluent Icons", "Segoe MDL2 Assets",
                 "Segoe UI Variable Text", "Segoe UI", sans-serif;
    font-size: 13px;
}}
QListWidget#settingsNav::item {{
    color: {TEXT_PRIMARY};
    padding: 10px 18px;
    margin: 2px 8px;
    border-radius: 8px;
}}
QListWidget#settingsNav::item:selected {{
    background-color: rgba(10, 132, 255, 0.18);
    color: {ACCENT};
}}
QListWidget#settingsNav::item:hover:!selected {{
    background-color: rgba(255, 255, 255, 0.05);
}}

QScrollArea#settingsScroll {{
    background-color: {BG_DEEP};
    border: none;
}}
QFrame#settingsButtons {{
    background-color: {BG_DEEP};
    border-top: 1px solid rgba(255, 255, 255, 0.06);
}}

QLabel[role="pageTitle"] {{
    color: {TEXT_PRIMARY};
    /* SF Pro Display analogue on Win11 - heavier weight at the title size */
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 24px;
    font-weight: 700;
    padding-bottom: 4px;
    letter-spacing: -0.3px;
}}
QLabel[role="sectionHeader"] {{
    color: {TEXT_SECONDARY};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.6px;
    padding: 14px 16px 6px 16px;
}}
QLabel[role="sectionFooter"] {{
    color: {TEXT_MUTED};
    font-size: 11px;
    padding: 6px 16px 0 16px;
}}
QLabel[role="rowLabel"] {{
    color: {TEXT_PRIMARY};
    font-size: 13px;
}}

QFrame#settingsSection {{
    background-color: {BG_PANEL};
    border-radius: 12px;
}}
QFrame#settingsDivider {{
    background-color: rgba(255, 255, 255, 0.06);
}}
QWidget#settingsRow {{
    background-color: transparent;
}}

QListWidget#subList {{
    background-color: transparent;
    border: none;
    outline: none;
    color: {TEXT_PRIMARY};
}}
QListWidget#subList::item {{
    padding: 8px 10px;
    border-radius: 6px;
}}
QListWidget#subList::item:selected {{
    background-color: {ACCENT_DIM};
}}

/* ============== Toolbar / Status banner ============== */
QFrame#topBar {{
    background-color: {BG_DEEP};
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}}

QFrame#statusBanner {{
    background-color: {BG_PANEL};
    border: none;
    border-radius: 12px;
}}
QFrame#statusBanner[connected="true"] {{
    background-color: rgba(48, 209, 88, 0.12);
}}
"""


def ping_role(ms: int) -> str:
    """Return the QSS role used to color a ping label."""
    if ms < 0:
        return "pingUnknown"
    if ms < 100:
        return "pingGood"
    if ms < 300:
        return "pingMid"
    return "pingBad"


def protocol_badge_role(protocol: str, security: str = "", flow: str = "") -> tuple[str, str]:
    """Return (badge_text, badge_role) for a profile.

    Reality is special-cased - it's a security mode on top of vless, but most
    users think of it as the protocol they care about.
    """
    if protocol == "vless" and security == "reality":
        return "REALITY", "badgeReality"
    if protocol == "vless" and flow:
        return "VLESS+XTLS", "badgeReality"
    if protocol == "vless":
        return "VLESS/WS" if "ws" in flow.lower() else "VLESS", "badgeWS"
    if protocol == "vmess":
        return "VMESS", "badgeWS"
    if protocol == "trojan":
        return "TROJAN", "badgeTrojan"
    if protocol == "shadowsocks":
        return "SS", "badgeSS"
    if protocol == "hysteria2":
        return "HY2", "badgeHy2"
    return protocol.upper(), "badge"


# Country detection by name emoji or by address.
# We avoid pinging GeoIP - the names already carry the user's intent.
_FLAG_BY_HINT: dict[str, str] = {
    "🚀": "DE",   # generic fast = mostly DE in our infra
    "🇩🇪": "DE",
    "🇫🇮": "FI",
    "🇷🇺": "RU",
    "🇺🇸": "US",
    "🇳🇱": "NL",
    "☁": "CF",    # Cloudflare worker / CDN
    "🛡": "FI",   # WARP exit
    "⚡": "DE",
    "🔒": "DE",
}


def country_from_name(name: str, address: str = "") -> str:
    """Return ISO-style 2-letter country code or 'XX' if unknown."""
    for hint, code in _FLAG_BY_HINT.items():
        if hint in name:
            return code
    n = name.lower()
    a = address.lower()
    for hint, code in [
        ("de1", "DE"), ("de2", "DE"), ("frankfurt", "DE"), ("germany", "DE"),
        ("fi", "FI"), ("helsinki", "FI"), ("finland", "FI"),
        ("ru1", "RU"), ("ru2", "RU"), ("ru3", "RU"), ("ru-y", "RU"),
        (".ru", "RU"), ("yandex", "RU"), ("russia", "RU"), ("moscow", "RU"),
        ("nl", "NL"), ("us", "US"), ("uk", "GB"),
        ("warp", "FI"),
    ]:
        if hint in n or hint in a:
            return code
    return "XX"


_FLAG_EMOJI: dict[str, str] = {
    "DE": "🇩🇪", "FI": "🇫🇮", "RU": "🇷🇺", "US": "🇺🇸", "NL": "🇳🇱",
    "GB": "🇬🇧", "CF": "☁️", "XX": "🌐",
}


def country_flag(code: str) -> str:
    return _FLAG_EMOJI.get(code, "🌐")
