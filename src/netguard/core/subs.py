"""Subscription fetcher.

Mirrors Android NetGuard's SubscriptionFetcher behaviour:
    - User-Agent: NetGuard-Desktop/x.y (Windows)
      The server side switches subscription content based on UA, so it MUST
      look like one of our own clients. Generic Python User-Agent would land
      us on a "v2rayN" or similar fallback that may not include all 24 profiles.
    - 30s timeout.
    - trust_env=False: never honour HTTP_PROXY/HTTPS_PROXY. We are the VPN, we
      do not want to dial out through some other VPN already on the box (e.g.
      Happ on 127.0.0.1:12334 which is the very thing we are replacing).
    - Stores raw response + parsed profiles. The raw body lets us re-parse
      after parser bug fixes without re-hitting the server.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

from .. import __version__
from .models import ParseResult
from .parser import parse_subscription

log = logging.getLogger(__name__)

USER_AGENT = f"NetGuard-Desktop/{__version__} (Windows)"


def normalize_subscription_url(url: str) -> str:
    """Strip Happ-style scheme wrappers and surface the real subscription URL.

    Happ deep-links look like  happ://add/<base64-or-plain-url>
    Some sources also use      happ://import/<url>
    We also tolerate           v2rayng://install-config?url=<urlencoded>

    Plain http(s):// URLs are returned unchanged.
    """
    import base64
    import binascii
    from urllib.parse import parse_qs, unquote, urlparse

    raw = url.strip()
    low = raw.lower()

    if low.startswith("happ://"):
        body = raw[len("happ://"):].lstrip("/")
        for prefix in ("add/", "import/", "install/"):
            if body.lower().startswith(prefix):
                body = body[len(prefix):]
                break
        body = unquote(body).strip()
        if body.startswith(("http://", "https://")):
            return body
        # Maybe base64 (some Happ exports do this)
        try:
            padding = (-len(body)) % 4
            decoded = base64.urlsafe_b64decode(body + "=" * padding).decode("utf-8")
            if decoded.startswith(("http://", "https://")):
                return decoded
        except (binascii.Error, UnicodeDecodeError, ValueError):
            pass
        return raw  # let the fetch fail with a clear error

    if low.startswith(("v2rayng://", "hiddify://")):
        try:
            u = urlparse(raw)
            qs = parse_qs(u.query)
            for key in ("url", "u", "subscription"):
                if key in qs and qs[key]:
                    candidate = unquote(qs[key][0])
                    if candidate.startswith(("http://", "https://")):
                        return candidate
        except Exception:
            pass

    return raw


def derive_subscription_name(url: str) -> str:
    """Pick a sensible default name from a subscription URL.

    Examples:
        https://voice.kokos3d.ru/vpn/sub        -> "voice"
        https://sub.kvpn.online/sub/abc123      -> "kvpn"
        https://kvpn.online/bypass/abc          -> "kvpn-bypass"
        https://example.com:8443/?token=xyz     -> "example"
    """
    from urllib.parse import urlparse

    try:
        u = urlparse(url.strip())
    except Exception:
        return "subscription"

    host = (u.hostname or "").lower()
    parts = host.split(".") if host else []

    # subdomain.example.com -> use the subdomain unless it's a generic prefix
    label = ""
    if len(parts) >= 3:
        sub = parts[0]
        if sub in ("sub", "www", "api"):
            label = parts[-2]  # the second-level domain
        else:
            label = sub
    elif len(parts) == 2:
        label = parts[0]
    elif parts:
        label = parts[0]

    # Path hint: /bypass, /voice etc.  We append it ONLY if it looks like a
    # human label (short, all letters) - avoids random tokens leaking into the
    # display name like "kvpn-abc123def456".
    path_parts = [p for p in (u.path or "").split("/") if p]
    skip = {"sub", "subscription", "vpn", "v1", "v2", "api"}
    path_label = ""
    for p in path_parts:
        pl = p.lower()
        if pl in skip:
            continue
        if pl.isalpha() and len(pl) <= 12:
            path_label = pl
            break
    if path_label and path_label != label:
        return f"{label}-{path_label}"
    return label or "subscription"
DEFAULT_TIMEOUT = 30.0
MAX_RESPONSE_BYTES = 1 * 1024 * 1024  # 1 MiB - more than any real subscription


@dataclass
class SubscriptionFetch:
    url: str
    raw_body: str
    fetched_at: float
    user_info: dict[str, str]
    result: ParseResult


class SubscriptionError(Exception):
    pass


async def fetch_subscription(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
    user_agent: str = USER_AGENT,
    client: httpx.AsyncClient | None = None,
) -> SubscriptionFetch:
    # Unwrap Happ / v2rayNG deeplinks before we hand the URL to httpx.
    url = normalize_subscription_url(url)

    """Download a subscription URL and parse the body.

    The returned object exposes `raw_body` for storage and `result.profiles`
    for direct UI use. `user_info` contains server-reported quota / expiry
    headers if present (subscription-userinfo header).
    """
    headers = {"User-Agent": user_agent, "Accept": "*/*"}

    own_client = client is None
    if client is None:
        client = httpx.AsyncClient(trust_env=False, timeout=timeout, follow_redirects=True)
    try:
        log.info("fetching subscription %s", _redact_url(url))
        r = await client.get(url, headers=headers)
        r.raise_for_status()

        body_bytes = r.content
        if len(body_bytes) > MAX_RESPONSE_BYTES:
            raise SubscriptionError(
                f"subscription body too large: {len(body_bytes)} > {MAX_RESPONSE_BYTES}"
            )
        body = body_bytes.decode("utf-8", errors="replace")

        user_info = _parse_user_info(r.headers.get("subscription-userinfo", ""))

        result = parse_subscription(body)
        if not result.profiles:
            raise SubscriptionError(
                f"subscription returned 0 profiles ({len(result.errors)} errors)"
            )

        return SubscriptionFetch(
            url=url,
            raw_body=body,
            fetched_at=time.time(),
            user_info=user_info,
            result=result,
        )
    except httpx.HTTPError as e:
        raise SubscriptionError(f"HTTP error: {e}") from e
    finally:
        if own_client:
            await client.aclose()


def _parse_user_info(header: str) -> dict[str, str]:
    """Parse the `subscription-userinfo` response header.

    Format: `upload=0; download=12345; total=999999; expire=1730000000`
    """
    if not header:
        return {}
    out: dict[str, str] = {}
    for part in header.split(";"):
        part = part.strip()
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _redact_url(url: str) -> str:
    """Avoid leaking subscription tokens into logs."""
    if "/" not in url:
        return url
    base, _, tail = url.rpartition("/")
    if len(tail) > 8:
        tail = tail[:4] + "..." + tail[-4:]
    return f"{base}/{tail}"
