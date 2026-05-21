from __future__ import annotations

import json
import logging
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from app.agent.agent_trace import RequestTrace

logger = logging.getLogger(__name__)

# aihot 等 Skill 要求浏览器 UA，否则 /api/public/* 返回 403
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

_DEFAULT_ALLOWLIST = "aihot.virxact.com"


def _allowlist_hosts() -> frozenset[str]:
    raw = os.getenv("HTTP_ALLOWLIST_HOSTS", _DEFAULT_ALLOWLIST).strip()
    if not raw:
        return frozenset()
    return frozenset(h.strip().lower() for h in raw.split(",") if h.strip())


class HttpRuntime:
    MAX_BODY_BYTES = 100 * 1024
    TIMEOUT_SEC = 30

    @staticmethod
    def get(url: str, trace: RequestTrace | None = None) -> str:
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("https", "http"):
            return json.dumps(
                {"error": "仅支持 http/https URL"}, ensure_ascii=False
            )

        host = (parsed.hostname or "").lower()
        allowlist = _allowlist_hosts()
        if not host or host not in allowlist:
            return json.dumps(
                {
                    "error": f"主机不在白名单: {host or '(空)'}",
                    "allowlist": sorted(allowlist),
                },
                ensure_ascii=False,
            )

        if trace:
            trace.emit(f"[Tool] http_request | GET | {host}{parsed.path or '/'}")

        req = Request(
            url,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            method="GET",
        )

        try:
            with urlopen(req, timeout=HttpRuntime.TIMEOUT_SEC) as resp:
                body = resp.read(HttpRuntime.MAX_BODY_BYTES + 1)
                truncated = len(body) > HttpRuntime.MAX_BODY_BYTES
                if truncated:
                    body = body[: HttpRuntime.MAX_BODY_BYTES]
                text = body.decode("utf-8", errors="replace")
                if truncated:
                    text += "\n...[响应已截断]"
                if trace:
                    trace.emit(
                        f"[Tool] http_request | 完成 | status={getattr(resp, 'status', '?')} | "
                        f"约 {len(text)} 字符"
                    )
                return text
        except HTTPError as e:
            err_body = ""
            try:
                err_body = e.read(2048).decode("utf-8", errors="replace")
            except OSError:
                pass
            msg = json.dumps(
                {
                    "error": f"HTTP {e.code}",
                    "body": err_body[:500] if err_body else None,
                },
                ensure_ascii=False,
            )
            if trace:
                trace.emit(f"[Tool] http_request | HTTP 错误 | {e.code}")
            return msg
        except URLError as e:
            msg = json.dumps({"error": str(e.reason)}, ensure_ascii=False)
            if trace:
                trace.emit("[Tool] http_request | 网络错误")
            return msg
        except Exception as e:
            msg = json.dumps({"error": str(e)}, ensure_ascii=False)
            if trace:
                trace.emit(f"[Tool] http_request | 异常 | {type(e).__name__}")
            return msg
