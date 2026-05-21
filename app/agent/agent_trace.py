from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field

_trace_logger = logging.getLogger("agent.trace")


@dataclass
class RequestTrace:
    request_id: str
    buffer: list[str] = field(default_factory=list)
    _stream_queue: asyncio.Queue[str] | None = None

    @classmethod
    def mvp(cls, stream_queue: asyncio.Queue[str] | None = None) -> RequestTrace:
        short_id = uuid.uuid4().hex[:6]
        return cls(request_id=f"req_{short_id}", _stream_queue=stream_queue)

    def emit(self, *lines: str) -> None:
        for line in lines:
            prefixed = f"[Agent][{self.request_id}] {line}"
            self.buffer.append(prefixed)
            _trace_logger.info("%s", prefixed)
            if self._stream_queue is not None:
                self._stream_queue.put_nowait(prefixed)
