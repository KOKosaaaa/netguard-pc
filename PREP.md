# NetGuard PC - Prep document

Дата: 2026-05-13
Цель: десктоп-клиент VPN для Windows, который НЕ повторяет ошибки Happ
(SSE-разрывы, фриз GUI на регексах, kill sing-box по heartbeat-таймауту).

---

## 1. Корневая проблема Happ (что НЕ должны повторить)

Из анализа `%APPDATA%\Happ\happd.log` и `dumps\`:

| Симптом                              | Причина                                                         |
|--------------------------------------|-----------------------------------------------------------------|
| "Client timed out (no heartbeat 10s)"| GUI зависает -> demon убивает sing-box-tun + xray.exe           |
| 6 SEH-крашей за полгода              | QRegularExpression::match в UI-потоке (Qt 6.7 баг)              |
| MTU 1500 + stack=mixed (gvisor)      | фрагментация Reality, агрессивный keepalive рвёт долгие SSE     |
| strict_route=true                    | смена Wi-Fi/Ethernet -> разрыв туннеля                          |
| DNS 8.8.8.8 via direct               | DNS-утечка, ISP может подменять                                 |

**Архитектурные выводы для нашего клиента:**
1. Тяжёлая работа (парсинг подписок, регексы, ping серверов) - ТОЛЬКО в QThread/asyncio, не в UI.
2. Watchdog "kill on heartbeat miss" использовать ОЧЕНЬ либерально (60+ сек) или вовсе не убивать sing-box - только перезапускать при подтверждённом краше процесса.
3. Дефолтный профиль: MTU 1380, stack=system, strict_route=false, DNS через прокси.
4. Явные routing-правила для `domain:anthropic.com`, `domain:claude.ai`, `domain:openai.com`, `domain:github.com`.

---

## 2. Окружение (проверено `python --version`)

| Инструмент | Статус        | Что делаем                       |
|------------|---------------|----------------------------------|
| Python 3.13| Установлен    | используем                       |
| Git        | Установлен    | репо локально                    |
| Rust       | НЕТ           | НЕ ставим (зачем 3 ГБ)           |
| Node       | НЕТ           | НЕ ставим                        |
| Flutter    | НЕТ           | НЕ ставим                        |
| Go         | НЕТ           | НЕ ставим (sing-box качаем готовый exe) |

---

## 3. Стек NetGuard PC

```
+----------------------------+
|  PySide6 GUI (главный поток)|
|  - QML карточки серверов    |
|  - Connect/Disconnect       |
|  - Settings                 |
+--------------+--------------+
               | QThread.signals
               v
+----------------------------+
|  Python backend (asyncio)   |
|  - SubscriptionFetcher      |
|  - ProfileParser (URI->dict)|
|  - SingBoxConfigBuilder     |
|  - SingBoxSupervisor        |
|  - PingProbe / Selector     |
|  - HandoverWatcher          |
+--------------+--------------+
               | subprocess + stdin/stdout JSON
               v
+----------------------------+
|  sing-box.exe (готовый бин) |
|  - TUN + WinTun driver      |
|  - Reality/VLESS/Hysteria2  |
|  - Clash API на :9090       |
+----------------------------+
```

**Ключевые библиотеки:**
- `PySide6` (LGPL Qt6) - UI
- `httpx` - подписки + Clash API
- `pydantic` v2 - модели профилей
- `qasync` - мост asyncio <-> Qt event loop
- `pywin32` - tray, autostart, WMI для net handover
- `PyInstaller` - финальная сборка .exe

**Внешние бинари (bundled в %LOCALAPPDATA%\NetGuard\bin\):**
- `sing-box.exe` (Windows amd64 release, GitHub SagerNet/sing-box)
- `wintun.dll` (sing-box подтягивает сам)

---

## 4. Инвентарь фич NetGuard Android -> PC

### Портируется как есть (чистый Python из Kotlin-логики)

| Android модуль                     | PC эквивалент                       |
|------------------------------------|-------------------------------------|
| `ProfileParser` (vless://, ss://)  | `parser.py` - те же regex          |
| `XrayConfigGenerator`              | `config_builder.py` -> sing-box JSON|
| `ServerPreflight` (TCP ping)       | `probe.py` (asyncio.open_connection)|
| `AddressValidator`                 | `validators.py`                     |
| `SubscriptionFetcher`              | `subs.py` (httpx + те же headers)   |
| `HwidGenerator`                    | `hwid.py` (WMI BIOS UUID)           |

### Требует переписать (Android-only API)

| Android                            | Windows стратегия                   |
|------------------------------------|-------------------------------------|
| `TunnelVpnService` (VpnService)    | sing-box.exe + WinTun (driver сам)  |
| `ForegroundAppWatcher`             | НЕТ аналога - убираем per-app или ETW (позже) |
| `VpnTileService` (Quick Settings)  | tray-меню pywin32                   |
| `ConnectivityManager` callbacks    | WMI `Win32_NetworkAdapter` polling  |
| Notification                       | Windows toast (winrt.windows.ui.notifications) |
| Android Keystore                   | DPAPI (`win32crypt.CryptProtectData`) |

### Откладываем на post-MVP

- Per-app routing (на Windows это WFP-фильтры, отдельная тема)
- Trigger mode (можно через ETW process monitor, но муторно)
- 16 языков переводов (MVP - русский + английский)
- HWID identity lock (опционально, делаем но не критично)
- Темы UI (одна тёмная)

---

## 5. Subscription compatibility

Должно "просто работать" с существующими подписками:
- `https://sub.kvpn.online/sub/{token}` (kvpn dynamic, 24 профиля)
- `https://sub.kvpn.online/voice/{token}` (voice static)
- `https://kvpn.online/bypass/{token}` (профиль #24, платный)

Headers и parsing идентичны Android-клиенту - копируем `SubscriptionFetcher.kt` 1-в-1.

---

## 6. Структура репо

```
C:\Users\kokos\NetGuardPC\
├── PREP.md                    (этот файл)
├── pyproject.toml
├── README.md
├── bin\
│   ├── sing-box.exe          (gitignore, скачивается postinstall)
│   └── wintun.dll
├── src\
│   └── netguard\
│       ├── __init__.py
│       ├── __main__.py
│       ├── app.py            (точка входа, QApplication)
│       ├── core\
│       │   ├── parser.py
│       │   ├── config_builder.py
│       │   ├── subs.py
│       │   ├── probe.py
│       │   ├── supervisor.py (sing-box lifecycle)
│       │   ├── hwid.py
│       │   ├── handover.py
│       │   └── storage.py    (DPAPI + SQLite)
│       ├── ui\
│       │   ├── main_window.py
│       │   ├── server_card.py
│       │   ├── settings_dialog.py
│       │   └── tray.py
│       └── qml\
│           └── *.qml
├── assets\
│   ├── icons\
│   └── flags\
├── tests\
│   ├── test_parser.py
│   ├── test_config.py
│   └── fixtures\
│       └── sample_sub.txt
└── packaging\
    ├── netguard.spec         (PyInstaller)
    └── installer.iss         (Inno Setup для NSIS-инсталлера, опц.)
```

---

## 7. MVP scope (то, что должно работать после первой итерации)

1. Запустить .exe -> окно с пустым списком серверов.
2. Settings -> "Add subscription" -> вставить kvpn URL -> Save.
3. Подписка тянется в фоне, появляются 24 карточки серверов.
4. Tap на карточку -> ping в фоне (зелёный/жёлтый/красный индикатор).
5. Кнопка Connect -> backend генерит sing-box config -> запускает sing-box.exe -> ждёт "started" в stdout -> UI показывает "Connected".
6. Иконка в трее с индикатором.
7. Disconnect -> SIGTERM -> sing-box ждёт graceful shutdown (5с) -> kill.
8. Проверочный тест: `curl https://api.anthropic.com/v1/messages` через прокси не рвётся 5+ минут под нагрузкой Claude Code.

**Что НЕ в MVP:**
- Per-app, trigger, auto-handover между серверами, темы, переводы, HWID lock, авто-обновление подписок, Stars, реф-программа.

---

## 8. Milestones (часы работы, не календарные)

| M  | Задача                                                | Часы |
|----|-------------------------------------------------------|------|
| M0 | pyproject.toml + venv + PySide6 hello-world           | 1    |
| M1 | Скачать sing-box.exe в bin/, проверить запуск + Clash API | 1 |
| M2 | parser.py + config_builder.py + unit тесты            | 3    |
| M3 | SubscriptionFetcher + storage (SQLite + DPAPI)        | 2    |
| M4 | supervisor.py (запуск/стоп sing-box + heartbeat liberal) | 3 |
| M5 | Главное окно + список карточек + Connect/Disconnect   | 4    |
| M6 | Tray, autostart, toast уведомления                    | 2    |
| M7 | Settings dialog (подписки, MTU/stack overrides, exceptions) | 2 |
| M8 | PyInstaller сборка + smoke-test на чистой VM          | 2    |

Итого MVP ~20 часов чистого кода.

---

## 9. Риски и митигации

| Риск                                              | Митигация                                          |
|---------------------------------------------------|----------------------------------------------------|
| sing-box обновится -> сломаем config schema       | Pinned version в `bin/.version`, проверка при старте |
| Windows Defender пометит .exe как трояна (Reality+TUN классический ложняк) | Code-sign сертификат (позже) или whitelist инструкция |
| WinTun driver не установлен -> sing-box падает    | Bundle wintun.dll, или sing-box просит admin при первом запуске |
| Admin elevation для TUN                           | UAC manifest в .exe, RUN-AS-ADMIN или auto-elevate |
| PyInstaller .exe детектится антивирусами          | Build с `--noupx`, опц. signing                    |
| asyncio + Qt совместимость                        | `qasync` library, проверено в проектах qBittorrent-style |

---

## 10. Что в первой сессии написания кода

1. Создать `pyproject.toml` (poetry/uv не ставим - стандартный pip + venv).
2. Создать venv `C:\Users\kokos\NetGuardPC\.venv`.
3. `pip install pyside6 httpx pydantic qasync pywin32`.
4. Скачать актуальный `sing-box-windows-amd64.zip` -> распаковать `sing-box.exe` в `bin\`.
5. Скелет `src/netguard/app.py` с пустым окном + tray.
6. `src/netguard/core/parser.py` для vless:// + unit-тест на 3 фикстурных URI.

После M0-M2 показываем рабочий парсер с CLI-демо
(`python -m netguard.core.parser <url>`), чтобы убедиться - подписки kvpn парсятся идентично Android-клиенту.

---

## 11. Решения (подтверждено 2026-05-13)

1. **Имя приложения:** `NetGuard Desktop`
2. **Иконка/логотип:** переиспользуем из Android NetGuard (`StealthVPN/app/src/main/res/`)
3. **Репозиторий:** новый приватный `KOKosaaaa/netguard-pc` (создать когда будет рабочий MVP)
4. **Min Windows:** 10 1809+ (WinTun требование)
5. **Подписка для тестов:** запрошу URL у Кирилла перед M3 (subscription fetcher)
