"""Lightweight i18n for NetGuard Desktop.

We avoid Qt's tr()/lupdate machinery on purpose - we are a small app with a
fixed set of strings and no need for translator workflow tooling. Instead
each UI string is a key into a flat dict per language. Switching language
just changes the lookup table and asks the active windows to re-translate.

Add a new language by appending to LANGS and providing a dict in
TRANSLATIONS. Missing keys fall back to English.
"""
from __future__ import annotations

from typing import Callable

LANGS: list[tuple[str, str]] = [
    ("en", "English"),
    ("ru", "Русский"),
    ("de", "Deutsch"),
    ("es", "Español"),
    ("fr", "Français"),
    ("it", "Italiano"),
    ("pt", "Português"),
    ("tr", "Türkçe"),
    ("ja", "日本語"),
    ("ko", "한국어"),
    ("zh", "中文"),
    ("ar", "العربية"),
    ("hi", "हिन्दी"),
    ("vi", "Tiếng Việt"),
    ("th", "ไทย"),
    ("id", "Bahasa Indonesia"),
]

EN: dict[str, str] = {
    # main window
    "search.placeholder": "Search servers (DE, RU, Reality, ...)",
    "btn.add_subscription": "+ Subscription",
    "btn.refresh": "Refresh",
    "btn.ping_all": "Ping all",
    "btn.settings": "Settings",
    "btn.disconnect": "Disconnect",
    "btn.connect": "Connect",
    "btn.connecting": "Connecting...",
    "status.disconnected": "Disconnected",
    "status.connected": "Connected",
    "status.connecting": "Connecting",
    "placeholder.no_subs": "No subscriptions yet.\n\nClick '+ Subscription' to start.",
    "list.servers": "servers",
    "list.server": "server",
    # sort
    "sort.default": "Original order",
    "sort.ping": "Ping (low → high)",
    "sort.country": "Country",
    "sort.name": "Name (A→Z)",
    # add subscription
    "dlg.add_sub.title": "Add subscription",
    "dlg.add_sub.url": "Subscription URL:",
    # settings
    "settings.title": "Settings",
    "settings.tab.tunnel": "Tunnel",
    "settings.section.vpn": "VPN",
    "settings.section.routing": "Routing",
    "settings.tab.subs": "Subscriptions",
    "settings.tab.system": "System",
    "settings.tab.about": "About",
    "settings.tab.language": "Language",
    "settings.mtu": "MTU",
    "settings.mtu.help": "1380 recommended for Reality. Higher MTU fragments long-lived streams.",
    "settings.stack": "TCP stack",
    "settings.stack.help": "system avoids gvisor's aggressive keepalive that breaks SSE streams.",
    "settings.strict_route": "Strict route",
    "settings.strict_route.help": "Off by default. When on, NetGuard rebinds the default route on Wi-Fi <-> Ethernet switches and may drop the connection.",
    "settings.tun": "Use TUN inbound",
    "settings.tun.help": "TUN tunnels system-wide traffic through the proxy. Requires Administrator. Off = SOCKS-only on 127.0.0.1:12080.",
    "settings.startup": "Startup",
    "settings.autostart": "Launch at Windows sign-in",
    "settings.autostart.help": "Adds NetGuard to HKCU Run. No UAC prompt.",
    "settings.diagnostics": "Diagnostics",
    "settings.open_logs": "Open log directory",
    "settings.subs.add": "Add...",
    "settings.subs.remove": "Remove",
    "settings.subs.confirm_remove": "Delete this subscription and all its profiles?",
    "settings.lang": "Language",
    "settings.lang.help": "Restart not required. The UI updates after closing this dialog.",
    "settings.save": "Save",
    "settings.cancel": "Cancel",
    # tray
    "tray.show": "Show window",
    "tray.disconnect": "Disconnect",
    "tray.quit": "Quit NetGuard",
    "tray.tooltip_disconnected": "NetGuard Desktop - Disconnected",
    "tray.tooltip_connected": "NetGuard Desktop - Connected: {name}",
    # progress
    "progress.fetching": "fetching {name}...",
    "progress.loaded": "loaded {n} profiles ({errors} errors)",
    "progress.pinging": "pinging...",
    "progress.ping_done": "ping complete",
    "progress.connecting": "connecting...",
    "progress.settings_saved": "settings saved",
}

RU: dict[str, str] = {
    "search.placeholder": "Поиск серверов (DE, RU, Reality, ...)",
    "btn.add_subscription": "+ Подписка",
    "btn.refresh": "Обновить",
    "btn.ping_all": "Пинг всех",
    "btn.settings": "Настройки",
    "btn.disconnect": "Отключить",
    "btn.connect": "Подключить",
    "btn.connecting": "Подключение...",
    "status.disconnected": "Не подключено",
    "status.connected": "Подключено",
    "status.connecting": "Подключение",
    "placeholder.no_subs": "Подписок пока нет.\n\nНажмите «+ Подписка» чтобы начать.",
    "list.servers": "серверов",
    "list.server": "сервер",
    "sort.default": "Исходный порядок",
    "sort.ping": "Пинг (мин → макс)",
    "sort.country": "Страна",
    "sort.name": "Имя (А→Я)",
    "dlg.add_sub.title": "Добавить подписку",
    "dlg.add_sub.url": "URL подписки:",
    "settings.title": "Настройки",
    "settings.tab.tunnel": "Туннель",
    "settings.section.vpn": "VPN",
    "settings.section.routing": "Маршрутизация",
    "settings.tab.subs": "Подписки",
    "settings.tab.system": "Система",
    "settings.tab.about": "О программе",
    "settings.tab.language": "Язык",
    "settings.mtu": "MTU",
    "settings.mtu.help": "1380 рекомендуется для Reality. Более высокий MTU фрагментирует длинные потоки.",
    "settings.stack": "TCP стек",
    "settings.stack.help": "system избегает агрессивного keepalive gvisor, рвущего SSE-потоки.",
    "settings.strict_route": "Строгий маршрут",
    "settings.strict_route.help": "Выключено по умолчанию. Если включить, NetGuard переустанавливает маршрут при смене Wi-Fi/Ethernet — соединение может рваться.",
    "settings.tun": "Использовать TUN",
    "settings.tun.help": "TUN направляет весь системный трафик через прокси. Требует Администратора. Без TUN — только SOCKS на 127.0.0.1:12080.",
    "settings.startup": "Автозапуск",
    "settings.autostart": "Запускать при входе в Windows",
    "settings.autostart.help": "Добавляет NetGuard в HKCU Run. UAC не требуется.",
    "settings.diagnostics": "Диагностика",
    "settings.open_logs": "Открыть папку логов",
    "settings.subs.add": "Добавить...",
    "settings.subs.remove": "Удалить",
    "settings.subs.confirm_remove": "Удалить подписку и все её серверы?",
    "settings.lang": "Язык",
    "settings.lang.help": "Перезапуск не нужен. Интерфейс обновится после закрытия этого окна.",
    "settings.save": "Сохранить",
    "settings.cancel": "Отмена",
    "tray.show": "Показать окно",
    "tray.disconnect": "Отключить",
    "tray.quit": "Выход",
    "tray.tooltip_disconnected": "NetGuard Desktop — Не подключено",
    "tray.tooltip_connected": "NetGuard Desktop — Подключено: {name}",
    "progress.fetching": "загружаем {name}...",
    "progress.loaded": "загружено {n} профилей ({errors} ошибок)",
    "progress.pinging": "пингуем...",
    "progress.ping_done": "пинг завершён",
    "progress.connecting": "подключение...",
    "progress.settings_saved": "настройки сохранены",
}

# Other locales - currently fall back to English. Each entry below can be
# filled in by porting the matching values-XX/strings.xml from Android
# NetGuard. Keeping the empty stubs lets the language selector still list
# them so we can ship one locale at a time.
TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": EN,
    "ru": RU,
    "de": {},
    "es": {},
    "fr": {},
    "it": {},
    "pt": {},
    "tr": {},
    "ja": {},
    "ko": {},
    "zh": {},
    "ar": {},
    "hi": {},
    "vi": {},
    "th": {},
    "id": {},
}


_current_lang: str = "en"
_listeners: list[Callable[[], None]] = []


def set_lang(lang: str) -> None:
    """Change the active language. Listeners are notified."""
    global _current_lang
    if lang not in TRANSLATIONS:
        return
    if lang == _current_lang:
        return
    _current_lang = lang
    for cb in list(_listeners):
        try:
            cb()
        except Exception:
            pass


def current_lang() -> str:
    return _current_lang


def on_change(cb: Callable[[], None]) -> None:
    """Register a callback fired when the language changes."""
    _listeners.append(cb)


def t(key: str, **fmt: str | int) -> str:
    """Translate `key` for the current language with optional .format kwargs.

    Falls back to English, then to the literal key when missing.
    """
    table = TRANSLATIONS.get(_current_lang) or {}
    s = table.get(key) or EN.get(key) or key
    if fmt:
        try:
            return s.format(**fmt)
        except (KeyError, IndexError, ValueError):
            return s
    return s
