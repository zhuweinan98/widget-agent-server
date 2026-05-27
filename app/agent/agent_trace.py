from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field

_trace_logger = logging.getLogger("agent.trace")


def preview_text(text: str, *, max_len: int = 80) -> str:
    one = " ".join((text or "").split())
    if len(one) <= max_len:
        return one
    return one[: max_len - 1] + "…"


@dataclass
class RequestTrace:
    request_id: str
    buffer: list[str] = field(default_factory=list)
    _stream_queue: asyncio.Queue[str] | None = None

    @classmethod
    def mvp(cls, stream_queue: asyncio.Queue[str] | None = None) -> RequestTrace:
        short_id = uuid.uuid4().hex[:6]
        return cls(request_id=f"req_{short_id}", _stream_queue=stream_queue)

    @property
    def streaming(self) -> bool:
        return self._stream_queue is not None

    def log_request_start(
        self,
        route: str,
        *,
        user_id: str = "",
        session_id: str | None = None,
        message: str = "",
    ) -> None:
        sess = session_id if session_id else "(新会话/无)"
        msg = preview_text(message, max_len=60) if message else ""
        self.emit(
            f"[api] 请求开始 | route={route} | stream={self.streaming} | "
            f"user_id={user_id} | session_id={sess} | message={msg!r}"
        )

    def emit(self, *lines: str) -> None:
        for line in lines:
            prefixed = f"[Agent][{self.request_id}] {line}"
            self.buffer.append(prefixed)
            _trace_logger.info("%s", prefixed)
            if self._stream_queue is not None:
                self._stream_queue.put_nowait(prefixed)
