# NetGuard Desktop

Windows VPN client built around `sing-box`. A drop-in replacement for clients
like Happ that randomly drop long-lived HTTP streams during normal use
(Claude Code, ChatGPT, SSE in general).

iOS-styled dark UI, system-tray operation, multi-language, persistent
encrypted storage for subscription URLs, no telemetry.

![preview](docs/preview.png)

## Why

The Happ daemon kills `sing-box-tun` and `xray.exe` whenever its Qt GUI
misses a 10-second heartbeat. The GUI freezes on regex work in the UI
thread; the daemon gives up and kills the tunnel. The user sees "VPN dropped"
even though the underlying connection was fine.

NetGuard Desktop avoids this in three concrete ways:

1. **Liberal supervisor**: the heartbeat / liveness probe is informational
   only. We never kill `sing-box.exe` because of a missed Clash API ping.
   We restart only if the OS reports the process actually exited.
2. **All heavy work on background tasks**: subscription parsing, regex,
   pings - each runs on `asyncio` tasks. The Qt UI thread never touches
   a regex.
3. **Defaults that survive long streams**: MTU 1380 (no Reality
   fragmentation), TCP stack `system` (gvisor's keepalive rips long SSE
   streams apart), `strict_route` off (Wi-Fi <-> Ethernet handover used
   to drop), DNS via DoH through the tunnel (no ISP leak), explicit
   proxy routes for `anthropic.com`, `claude.ai`, `openai.com`,
   `chatgpt.com`, `github.com`.

## Features

- VLESS (incl. Reality + xtls-rprx-vision), VMess, Trojan, Shadowsocks, Hysteria2
- Subscription URL fetcher with automatic name derivation from URL
- `happ://` and `v2rayng://` deeplink unwrapping
- TUN inbound (system-wide tunneling, requires Administrator) + SOCKS / HTTP
  mixed inbound on `127.0.0.1:12080` for app-level proxy
- iOS Settings.app inspired UI with custom toggle widgets
- 16 language slots (English + Russian fully translated, others currently
  fall back to English - PRs welcome)
- DPAPI-encrypted subscription URLs
- HKCU autostart toggle
- Persistent logs at `%LOCALAPPDATA%\NetGuardDesktop\logs\`

## Stack

- Python 3.11+
- PySide6 (Qt 6) + qasync
- sing-box (Windows release, bundled in `bin/`)
- WinTun (loaded by sing-box, ships with it)
- DPAPI for storing subscription URLs
- Inter font, bundled

## Layout

```
NetGuardPC/
  src/netguard/
    app.py               entry point
    cli.py               CLI demo (list / connect / probe a subscription)
    core/
      models.py          pydantic models for ServerProfile
      parser.py          vless / vmess / trojan / ss / hy2 URI parser
      validators.py      SSRF guard
      config_builder.py  sing-box JSON generator (anti-Happ defaults)
      subs.py            subscription HTTP fetcher + happ:// unwrap
      storage.py         SQLite + DPAPI
      supervisor.py      sing-box subprocess lifecycle (liberal heartbeat)
    ui/
      app.py             entry point
      app_controller.py  glue between UI and core
      main_window.py     server list with grouping by subscription
      server_card.py     iOS-style row widget
      settings_dialog.py iOS Preferences sidebar layout
      tray.py            QSystemTrayIcon
      widgets.py         IOSToggle (custom switch)
      i18n.py            string table + live language switching
      theme.py           QSS dark stylesheet + helpers
      autostart.py       HKCU\...\Run management
  bin/
    sing-box.exe         downloaded from github.com/SagerNet/sing-box/releases
                         (gitignored - see "Run from source")
  assets/
    icons/               app icon (forked from Android NetGuard)
    fonts/Inter-Variable.ttf
  tests/                 55 unit tests (parser, config, storage, autostart, subs, ui)
  packaging/
    netguard.spec        PyInstaller spec
    launcher.py          PyInstaller entry (relative-import shim)
```

## Run from source

```cmd
python -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]

REM Download sing-box.exe into bin/ from
REM https://github.com/SagerNet/sing-box/releases (Windows amd64 zip,
REM extract sing-box.exe only).

set PYTHONPATH=src
.venv\Scripts\python -m netguard.app
```

## CLI demo

```cmd
set PYTHONPATH=src
.venv\Scripts\python -X utf8 -m netguard.cli list "https://your-subscription-url"
.venv\Scripts\python -X utf8 -m netguard.cli connect "..." --index 1 --seconds 30
.venv\Scripts\python -X utf8 -m netguard.cli probe "..." --index 1
```

## Build a release .exe

```cmd
.venv\Scripts\pyinstaller packaging\netguard.spec --clean --noconfirm
```

Output: `dist\NetGuardDesktop\NetGuardDesktop.exe`. Distribute the whole
`NetGuardDesktop` folder. The .exe alone will not run - it depends on
`bin\sing-box.exe`, Qt DLLs and the Python runtime alongside.

The exe is built with `uac_admin=True` so launching it triggers a UAC
prompt. This is required for sing-box to create the WinTun adapter.

## Tests

```cmd
set PYTHONPATH=src
.venv\Scripts\python -m pytest tests/
```

55 tests pass: parser (19), config builder (13), storage (5), subs (11),
autostart (3), ui smoke (4).

## Translating to your language

Translations live in [`src/netguard/ui/i18n.py`](src/netguard/ui/i18n.py).
Each language is a flat `{key: string}` dict. To add or finish a locale,
copy the `EN` dict, fill in the strings, and put the result under the
matching ISO code in `TRANSLATIONS`. Reload the app - new strings appear
immediately, no compilation step.

## License

MIT (see LICENSE).

## Acknowledgements

- [sing-box](https://github.com/SagerNet/sing-box) - the proxy core
- [Inter](https://github.com/rsms/inter) - the bundled UI font
- [WinTun](https://www.wintun.net/) - the TUN driver
