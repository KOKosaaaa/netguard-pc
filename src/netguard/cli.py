"""End-to-end CLI demo: subscription -> profile -> live tunnel.

Usage:
    python -m netguard.cli list <url>
        Fetch subscription, print profiles.

    python -m netguard.cli connect <url> --index N [--seconds 30]
        Fetch, start sing-box with profile #N, hold for N seconds.
        Without TUN (smoke mode) the proxy is on 127.0.0.1:12080.

    python -m netguard.cli probe <url> --index N
        Fetch, start sing-box, curl example.com through the proxy, stop.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time

import httpx

from .core.subs import fetch_subscription
from .core.supervisor import SingBoxSupervisor


def _print_profiles(profiles) -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"=== {len(profiles)} profile(s) ===")
    for i, p in enumerate(profiles, 1):
        sec = p.security.value
        print(
            f"  #{i:2}  {p.protocol.value:11}  "
            f"{p.address:30}  :{p.port:<5}  sec={sec:<7}  {p.name}"
        )


async def cmd_list(url: str) -> int:
    fetch = await fetch_subscription(url)
    _print_profiles(fetch.result.profiles)
    if fetch.user_info:
        print("subscription-userinfo:", fetch.user_info)
    return 0


async def cmd_connect(url: str, index: int, seconds: int) -> int:
    fetch = await fetch_subscription(url)
    profiles = fetch.result.profiles
    if not 1 <= index <= len(profiles):
        print(f"index {index} out of range (1..{len(profiles)})", file=sys.stderr)
        return 2
    profile = profiles[index - 1]
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"connecting to: #{index} {profile.protocol.value} {profile.address}:{profile.port} {profile.name}")

    sup = SingBoxSupervisor(include_tun=False)
    await sup.start(profile)
    print("connected. holding for", seconds, "seconds. Mixed proxy on 127.0.0.1:12080.")
    try:
        await asyncio.sleep(seconds)
    finally:
        code = await sup.stop()
        print("stopped, exit code:", code)
    return 0


async def cmd_probe(url: str, index: int) -> int:
    fetch = await fetch_subscription(url)
    profiles = fetch.result.profiles
    if not 1 <= index <= len(profiles):
        print(f"index {index} out of range (1..{len(profiles)})", file=sys.stderr)
        return 2
    profile = profiles[index - 1]
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(f"probe: #{index} {profile.protocol.value} {profile.address}:{profile.port} {profile.name}")

    sup = SingBoxSupervisor(include_tun=False)
    await sup.start(profile)
    try:
        await asyncio.sleep(1.0)
        proxy = "http://127.0.0.1:12080"
        async with httpx.AsyncClient(proxy=proxy, timeout=15.0, trust_env=False) as c:
            t0 = time.monotonic()
            r = await c.get("https://api.ipify.org?format=json")
            dt = (time.monotonic() - t0) * 1000
            print(f"  ipify  -> {r.status_code} {r.text.strip()}  {dt:.0f}ms")
            t0 = time.monotonic()
            r = await c.get("https://api.anthropic.com/v1/")
            dt = (time.monotonic() - t0) * 1000
            print(f"  anthropic root -> {r.status_code} {len(r.content)}B {dt:.0f}ms")
    except Exception as e:
        print(f"  probe FAILED: {type(e).__name__}: {e!r}")
        return 1
    finally:
        await sup.stop()
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(prog="netguard.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="fetch and print subscription")
    p_list.add_argument("url")

    p_conn = sub.add_parser("connect", help="connect to one profile and hold")
    p_conn.add_argument("url")
    p_conn.add_argument("--index", type=int, required=True)
    p_conn.add_argument("--seconds", type=int, default=30)

    p_probe = sub.add_parser("probe", help="connect briefly and curl through proxy")
    p_probe.add_argument("url")
    p_probe.add_argument("--index", type=int, required=True)

    args = ap.parse_args(argv)
    if args.cmd == "list":
        return asyncio.run(cmd_list(args.url))
    if args.cmd == "connect":
        return asyncio.run(cmd_connect(args.url, args.index, args.seconds))
    if args.cmd == "probe":
        return asyncio.run(cmd_probe(args.url, args.index))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
