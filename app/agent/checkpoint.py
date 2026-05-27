"""LangGraph AsyncSqliteSaver 生命周期（在 main lifespan 中初始化）。"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

_checkpointer: AsyncSqliteSaver | None = None


def set_checkpointer(cp: AsyncSqliteSaver) -> None:
    global _checkpointer
    _checkpointer = cp


def get_checkpointer() -> AsyncSqliteSaver:
    if _checkpointer is None:
        raise RuntimeError("Checkpointer 未初始化，请确认应用已启动并完成 lifespan setup")
    return _checkpointer
