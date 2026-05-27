from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.agent_trace import RequestTrace, preview_text
from app.agent.answer_parse import answer_from_agent_result
from app.agent.registry import SkillRegistry
from app.agent.trace_callback import TraceCallback
from app.context import current_store, current_trace, current_user_id
from app.db.base_store import BaseStore
from app.models import AgentAnswer, ChatResponse, WidgetResult

if TYPE_CHECKING:
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

_engine_logger = logging.getLogger("app.engine")


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def _session_title_from_message(message: str, *, max_len: int = 40) -> str:
    one_line = " ".join(message.split())
    if len(one_line) <= max_len:
        return one_line or "新对话"
    return one_line[: max_len - 1] + "…"


def _assistant_content(answer: AgentAnswer) -> str:
    if answer.title and answer.content:
        return f"**{answer.title}**\n\n{answer.content}"
    return answer.content or answer.title


class AgentEngine:
    def __init__(
        self,
        store: BaseStore,
        agent_graph: Any,
        checkpointer: AsyncSqliteSaver,
    ) -> None:
        self.store = store
        self._graph = agent_graph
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

        widget = await self._run(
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
        )
        return ChatResponse(
            session_id=session_id,
            title=widget.title,
            content=widget.content,
            status=widget.status,
            error_msg=widget.error_msg,
            can_follow_up=widget.can_follow_up,
            updated_at=widget.updated_at,
            debug_trace=widget.debug_trace,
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
        chat_session_id: str | None = None,
        update_session_title: bool = False,
    ) -> WidgetResult:
        now = _now_iso()

        if not (message or "").strip():
            return WidgetResult(
                title="",
                content="",
                status="error",
                error_msg="message 为必填字段，且不能为空字符串",
                can_follow_up=False,
                updated_at=now,
                debug_trace=[],
            )

        current_user_id.set(user_id)
        current_store.set(self.store)
        current_trace.set(trace)

        phase = "续聊" if not include_system else "新 thread"
        msg_preview = preview_text(message.strip(), max_len=80)
        trace.emit(
            f"阶段 · {phase} | thread_id={thread_id} | "
            f"messages={'System+Human' if include_system else 'Human'} | "
            f"user_message={msg_preview!r}"
        )

        if persist_chat and chat_session_id:
            row = self.store.append_chat_message(
                chat_session_id, "user", message.strip()
            )
            trace.emit(
                f"[chat_messages] 已存 user | session_id={chat_session_id} | id={row.id}"
            )

        try:
            if include_system:
                messages = self._build_initial_messages(message.strip())
            else:
                messages = [HumanMessage(content=message.strip())]

            trace.emit("[agent] ainvoke 开始")
            result = await self._graph.ainvoke(
                {"messages": messages},
                config={
                    "configurable": {"thread_id": thread_id},
                    "recursion_limit": 10,
                    "callbacks": [TraceCallback(trace)],
                },
            )

            answer = answer_from_agent_result(result)
            trace.emit(
                f"阶段 · 终局 | status=ok | title={preview_text(answer.title, max_len=40)!r}"
            )

            if persist_chat and chat_session_id:
                row = self.store.append_chat_message(
                    chat_session_id, "assistant", _assistant_content(answer)
                )
                self.store.touch_chat_session(
                    chat_session_id,
                    title=_session_title_from_message(message)
                    if update_session_title
                    else None,
                )
                trace.emit(
                    f"[chat_messages] 已存 assistant | session_id={chat_session_id} | "
                    f"id={row.id}"
                )

            if cleanup_thread:
                try:
                    await self._checkpointer.adelete_thread(thread_id)
                    trace.emit(
                        f"[checkpoint] 已删除 widget 临时 thread | thread_id={thread_id}"
                    )
                except Exception as e:
                    trace.emit(f"[warn] 清理 widget thread 失败: {e}")

            trace.emit("[agent] ainvoke 完成")

            return WidgetResult(
                title=answer.title,
                content=answer.content,
                status="ok",
                updated_at=now,
                can_follow_up=can_follow_up,
                debug_trace=trace.buffer.copy(),
            )
        except Exception as e:
            trace.emit(f"[error] {type(e).__name__}: {e}")
            if persist_chat and chat_session_id:
                trace.emit(
                    "[chat_messages] 注意：本轮 user 可能已写入，assistant 未写入"
                )
            _engine_logger.exception(
                "agent failed thread_id=%s user_id=%s", thread_id, user_id
            )
            return WidgetResult(
                title="",
                content="处理请求时出错，请稍后重试。",
                status="error",
                error_msg=str(e),
                can_follow_up=can_follow_up,
                updated_at=now,
                debug_trace=trace.buffer.copy(),
            )
        finally:
            current_trace.set(None)

    def _build_initial_messages(self, message: str) -> list:
        system_parts: list[str] = [
            "你是桌面任务助手。通过 Skill 知识库与下列工具完成任务。",
            "",
            "## 可用工具：",
            "- load_skill_context(skill_name)：加载 SKILL.md 操作说明",
            "- http_request(url)：GET 公开 API，替代 Skill 中的 curl（host 白名单，已带 UA）",
            "- run_shell(command)：执行白名单内 curl / python3（见 SKILL，替代 bash 与 scripts 调用）",
            "- get_user_profile(fields)：读取用户配置",
            "",
            "## 可用 Skills：",
        ]
        for s in SkillRegistry.all():
            scripts = "（含脚本）" if SkillRegistry.has_scripts(s.name) else ""
            system_parts.append(f"- {s.name}{scripts}: {s.description}")
        system_parts.extend(
            [
                "",
                "## 约束：",
                "- 凡需要实时数据或用户私有数据的任务，必须先调用工具获取，禁止凭记忆或猜测回答",
                "- 不要编造 Skill、URL 或脚本不存在的内容",
                "- 若 Skill 写明 curl，改用 http_request(完整 URL)；JSON 由你解析（无需 jq 命令）",
                "- Skill 中的 curl 用 http_request 或 run_shell(curl …)；python3 scripts/… 用 run_shell",
                "- 不确定时先 load_skill_context",
                "- 终局有且仅有一行 JSON：{\"title\":\"简短标题\",\"content\":\"Markdown 正文\"}",
                "- title 供 Widget 展示标题；content 直接从要点/列表开始，禁止在 content 里再写与 title 相同或等价的标题行",
                "- 禁止终局前输出任何说明（如「数据拿到了」「我来整理」）；禁止在 JSON 外再写 Markdown",
                "- content 为 Widget 简报：3～8 条要点即可，不要逐条展开几十条",
            ]
        )

        return [
            SystemMessage(content="\n".join(system_parts)),
            HumanMessage(content=message),
        ]
