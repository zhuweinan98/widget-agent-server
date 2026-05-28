from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.agent_trace import RequestTrace, preview_text
from app.agent.final_graph import build_final_graph, build_phase2_messages
from app.agent.llm_client import build_agent_graph, build_phase1_system_prompt
from app.agent.phase1_context import DEFAULT_MAX_CHARS, build_phase1_context
from app.agent.render_card import (
    card_to_widget_result,
    error_widget_result,
    extract_render_card_from_messages,
    normalize_card_payload,
    phase2_trace_line,
    validate_card_payload,
)
from app.agent.trace_callback import TraceCallback
from app.context import current_store, current_trace, current_user_id
from app.db.base_store import BaseStore
from app.models import ChatResponse, WidgetResult

if TYPE_CHECKING:
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

_engine_logger = logging.getLogger("app.engine")
PHASE2_MAX_ATTEMPTS = 2  # 首次 + 重试 1 次
_USER_FACING_ERROR_MSG = "处理请求时出错，请稍后重试。"


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def _session_title_from_message(message: str, *, max_len: int = 40) -> str:
    one_line = " ".join(message.split())
    if len(one_line) <= max_len:
        return one_line or "新对话"
    return one_line[: max_len - 1] + "…"


class AgentEngine:
    def __init__(
        self,
        store: BaseStore,
        phase1_graph: Any,
        final_graph: Any,
        checkpointer: AsyncSqliteSaver,
    ) -> None:
        self.store = store
        self._phase1_graph = phase1_graph
        self._final_graph = final_graph
        self._checkpointer = checkpointer

    async def run_widget(
        self, user_id: str, message: str, trace: RequestTrace
    ) -> WidgetResult:
        thread_id = str(uuid.uuid4())
        trace.emit(
            f"[widget] 单次任务 | user_id={user_id} | thread_id={thread_id} "
            f"| checkpoint=用后删除"
        )
        _engine_logger.info(
            "run_widget user_id=%s thread_id=%s message=%r",
            user_id,
            thread_id,
            preview_text(message, max_len=80),
        )
        return await self._run(
            user_id=user_id,
            message=message,
            trace=trace,
            thread_id=thread_id,
            include_system=True,
            persist_chat=False,
            cleanup_thread=True,
            can_follow_up=False,
            final_mode="widget",
        )

    async def run_chat(
        self,
        user_id: str,
        message: str,
        trace: RequestTrace,
        *,
        session_id: str | None = None,
    ) -> ChatResponse:
        message = message.strip()
        is_new = not session_id
        if is_new:
            session_id = str(uuid.uuid4())
            title = _session_title_from_message(message)
            self.store.create_chat_session(user_id, session_id, title)
            include_system = True
            trace.emit(
                f"[chat] 新会话 | session_id={session_id} | title={title!r} | "
                f"已写入 chat_sessions"
            )
            _engine_logger.info(
                "run_chat new session user_id=%s session_id=%s",
                user_id,
                session_id,
            )
        else:
            assert session_id is not None
            session = self.store.get_chat_session(user_id, session_id)
            if session is None:
                trace.emit(
                    f"[chat] 拒绝 | session_id={session_id} | 原因=不存在或无权"
                )
                _engine_logger.warning(
                    "run_chat session not found user_id=%s session_id=%s",
                    user_id,
                    session_id,
                )
                now = _now_iso()
                return ChatResponse(
                    session_id=session_id,
                    title="",
                    content="",
                    status="error",
                    error_msg="会话不存在或无权访问",
                    can_follow_up=False,
                    updated_at=now,
                    debug_trace=trace.buffer.copy(),
                )
            include_system = False
            trace.emit(
                f"[chat] 续聊 | session_id={session_id} | "
                f"checkpoint thread_id={session_id} | 仅传本轮 HumanMessage"
            )
            _engine_logger.info(
                "run_chat continue user_id=%s session_id=%s",
                user_id,
                session_id,
            )

        result = await self._run(
            user_id=user_id,
            message=message,
            trace=trace,
            thread_id=session_id,
            include_system=include_system,
            persist_chat=True,
            chat_session_id=session_id,
            cleanup_thread=False,
            can_follow_up=True,
            update_session_title=is_new,
            final_mode="chat",
        )
        return ChatResponse(
            session_id=session_id,
            title=result.title,
            content=result.content,
            status=result.status,
            error_msg=result.error_msg,
            can_follow_up=result.can_follow_up,
            updated_at=result.updated_at,
            debug_trace=result.debug_trace,
        )

    async def delete_chat_session(self, user_id: str, session_id: str) -> bool:
        deleted = self.store.delete_chat_session(user_id, session_id)
        if deleted:
            try:
                await self._checkpointer.adelete_thread(session_id)
                _engine_logger.info(
                    "delete_chat_session ok user_id=%s session_id=%s "
                    "(chat_messages + checkpoint thread)",
                    user_id,
                    session_id,
                )
            except Exception as e:
                _engine_logger.warning(
                    "delete_chat_session checkpoint 清理失败 session_id=%s: %s",
                    session_id,
                    e,
                )
        else:
            _engine_logger.warning(
                "delete_chat_session miss user_id=%s session_id=%s",
                user_id,
                session_id,
            )
        return deleted

    async def _run_phase2(
        self,
        *,
        final_mode: Literal["widget", "chat"],
        phase1_context: str,
        trace: RequestTrace,
    ) -> tuple[dict[str, Any] | None, str]:
        chat_mode = final_mode == "chat"
        last_err = "终局未生成"

        for attempt in range(1, PHASE2_MAX_ATTEMPTS + 1):
            trace.emit(
                f"[phase2] render_card 开始 | mode={final_mode} | "
                f"attempt={attempt}/{PHASE2_MAX_ATTEMPTS}"
            )
            messages = build_phase2_messages(
                mode=final_mode, phase1_context=phase1_context
            )
            if attempt > 1:
                messages.append(
                    HumanMessage(
                        content=(
                            f"上次未通过校验：{last_err}。"
                            "请重新调用 render_card，补全必填字段。"
                        )
                    )
                )

            try:
                result = await self._final_graph.ainvoke(
                    {"messages": messages},
                    config={
                        "recursion_limit": 6,
                        "callbacks": [TraceCallback(trace)],
                    },
                )
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
                trace.emit(f"[phase2] 异常 | {last_err}")
                continue

            card = extract_render_card_from_messages(result.get("messages") or [])
            if card is None:
                last_err = "未调用 render_card 或无法解析参数"
                trace.emit(f"[phase2] 失败 | {last_err}")
                continue

            card = normalize_card_payload(card)
            ok, err = validate_card_payload(card, chat_mode=chat_mode)
            if not ok:
                last_err = err
                trace.emit(f"[phase2] 校验失败 | {err}")
                continue

            trace.emit(phase2_trace_line(card))
            return card, ""

        return None, last_err

    async def _run(
        self,
        *,
        user_id: str,
        message: str,
        trace: RequestTrace,
        thread_id: str,
        include_system: bool,
        persist_chat: bool,
        cleanup_thread: bool,
        can_follow_up: bool,
        final_mode: Literal["widget", "chat"],
        chat_session_id: str | None = None,
        update_session_title: bool = False,
    ) -> WidgetResult:
        now = _now_iso()
        user_message = (message or "").strip()

        if not user_message:
            return error_widget_result(
                "message 为必填字段，且不能为空字符串",
                updated_at=now,
                debug_trace=[],
                can_follow_up=False,
            )

        current_user_id.set(user_id)
        current_store.set(self.store)
        current_trace.set(trace)

        phase = "续聊" if not include_system else "新 thread"
        msg_preview = preview_text(user_message, max_len=80)
        trace.emit(
            f"phase1 · {phase} | thread_id={thread_id} | "
            f"messages={'System+Human' if include_system else 'Human'} | "
            f"user_message={msg_preview!r}"
        )

        if persist_chat and chat_session_id:
            row = self.store.append_chat_message(
                chat_session_id, "user", user_message
            )
            trace.emit(
                f"[chat_messages] 已存 user | session_id={chat_session_id} | id={row.id}"
            )

        try:
            if include_system:
                messages = self._build_phase1_messages(user_message)
            else:
                messages = [HumanMessage(content=user_message)]

            trace.emit("[phase1] ainvoke 开始")
            phase1_result = await self._phase1_graph.ainvoke(
                {"messages": messages},
                config={
                    "configurable": {"thread_id": thread_id},
                    "recursion_limit": 12,
                    "callbacks": [TraceCallback(trace)],
                },
            )
            phase1_messages = phase1_result.get("messages") or []
            trace.emit(f"phase1 · 完成 | messages={len(phase1_messages)}")

            phase1_context = build_phase1_context(
                user_message, phase1_messages, max_chars=DEFAULT_MAX_CHARS
            )
            trace.emit(
                f"phase1 · transcript | chars={len(phase1_context)} | "
                f"max={DEFAULT_MAX_CHARS}"
            )

            card, phase2_err = await self._run_phase2(
                final_mode=final_mode,
                phase1_context=phase1_context,
                trace=trace,
            )

            if card is None:
                if cleanup_thread:
                    await self._try_cleanup_thread(thread_id, trace)
                return error_widget_result(
                    phase2_err or "终局未生成",
                    updated_at=now,
                    debug_trace=trace.buffer.copy(),
                    can_follow_up=can_follow_up,
                )

            widget = card_to_widget_result(
                card,
                updated_at=now,
                debug_trace=trace.buffer.copy(),
                can_follow_up=can_follow_up,
            )
            trace.emit(
                f"phase2 · 终局 | status=ok | template={widget.template} | "
                f"title={preview_text(widget.title, max_len=40)!r}"
            )

            if persist_chat and chat_session_id:
                row = self.store.append_chat_message(
                    chat_session_id, "assistant", widget.content
                )
                self.store.touch_chat_session(
                    chat_session_id,
                    title=_session_title_from_message(user_message)
                    if update_session_title
                    else None,
                )
                trace.emit(
                    f"[chat_messages] 已存 assistant | session_id={chat_session_id} | "
                    f"id={row.id}"
                )

            if cleanup_thread:
                await self._try_cleanup_thread(thread_id, trace)

            trace.emit("[agent] 完成")
            return widget

        except Exception as e:
            trace.emit(f"[error] {type(e).__name__}: {e}")
            if persist_chat and chat_session_id:
                trace.emit(
                    "[chat_messages] 注意：本轮 user 可能已写入，assistant 未写入"
                )
            _engine_logger.exception(
                "agent failed thread_id=%s user_id=%s", thread_id, user_id
            )
            return error_widget_result(
                _USER_FACING_ERROR_MSG,
                updated_at=now,
                debug_trace=trace.buffer.copy(),
                can_follow_up=can_follow_up,
            )
        finally:
            current_trace.set(None)

    async def _try_cleanup_thread(self, thread_id: str, trace: RequestTrace) -> None:
        try:
            await self._checkpointer.adelete_thread(thread_id)
            trace.emit(f"[checkpoint] 已删除 widget 临时 thread | thread_id={thread_id}")
        except Exception as e:
            trace.emit(f"[warn] 清理 widget thread 失败: {e}")

    def _build_phase1_messages(self, message: str) -> list:
        return [
            SystemMessage(content=build_phase1_system_prompt()),
            HumanMessage(content=message),
        ]


def create_agent_engine(
    store: BaseStore,
    checkpointer: AsyncSqliteSaver,
) -> AgentEngine:
    return AgentEngine(
        store,
        build_agent_graph(checkpointer),
        build_final_graph(),
        checkpointer,
    )
