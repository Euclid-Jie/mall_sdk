"""Portable local client. Source: fof99-token-hub/fof99_hub.py (stdlib only)."""
from __future__ import annotations

import json
import os
import re
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlencode

DEFAULT_URL = "http://127.0.0.1:18799"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0 Safari/537.36"
)


class HubError(RuntimeError):
    """A local Hub failure, with no response body or credentials in the message."""


def request(repo: str, action: str = "token", *, timeout: float | None = None,
            base_url: str | None = None, reason: str = "", limit: int = 200) -> dict:
    """Talk directly to loopback, without proxies, redirects or login fallbacks."""
    url = (base_url or os.getenv("FOF99_HUB_URL") or DEFAULT_URL).rstrip("/")
    match = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):([0-9]{1,5})", url)
    if not match or not 1 <= int(match[1]) <= 65535:
        raise HubError("FOF99_HUB_URL must be http://127.0.0.1:<port>")
    if not repo or action not in {"token", "refresh", "probe", "status"}:
        raise ValueError("FOF99 Hub requires a repo and a known action")
    post = action in {"refresh", "probe"}
    params = {"repo": repo} if action != "status" else {"limit": limit}
    if action == "refresh" and reason:
        params["reason"] = reason
    path = f"/api/{action}"
    body = json.dumps(params).encode() if post else None
    if not post:
        path += "?" + urlencode(params)
    timeout = timeout or {"refresh": 120, "probe": 30}.get(action, 4)
    conn = HTTPConnection("127.0.0.1", int(match[1]), timeout=timeout)
    try:
        conn.request("POST" if post else "GET", path, body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise HubError(f"FOF99 Hub {action}: HTTP {response.status}，请检查本机面板 {url}")
        data = json.loads(response.read())
    except (OSError, HTTPException, ValueError):
        raise HubError(f"FOF99 Hub {action} 不可用，请检查本机服务 {url}") from None
    finally:
        conn.close()
    if not isinstance(data, dict) or data.get("ok") is not True:
        raise HubError(f"FOF99 Hub {action} 返回异常")
    if action in {"token", "refresh"}:
        token = data.get("token")
        if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
            raise HubError("FOF99 Hub 没有返回有效 token")
    return data
