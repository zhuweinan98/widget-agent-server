from __future__ import annotations

from contextvars import ContextVar

from app.agent.agent_trace import RequestTrace
from app.db.base_store import BaseStore

current_user_id: ContextVar[str] = ContextVar("current_user_id")
current_store: ContextVar[BaseStore] = ContextVar("current_store")
current_trace: ContextVar[RequestTrace | None] = ContextVar("current_trace", default=None)
