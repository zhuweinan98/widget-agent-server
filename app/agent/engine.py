from __future__ import annotations

from datetime import datetime, timezone

from langchain_core.messages import HumanMessage, SystemMessage

from app.agent.agent_trace import RequestTrace
from app.agent.answer_parse import answer_from_agent_result
from app.agent.llm_client import agent_graph
from app.agent.registry import SkillRegistry
from app.agent.trace_callback import TraceCallback
from app.context import current_store, current_trace, current_user_id
from app.db.base_store import BaseStore
from app.models import AgentAnswer, WidgetResult


class AgentEngine:
    def __init__(self, store: BaseStore) -> None:
        self.store = store

    async def chat(
        self, user_id: str, message: str, trace: RequestTrace
    ) -> WidgetResult:
        now = datetime.now(timezone.utc).astimezone().isoformat()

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

        trace.emit("阶段 · 首轮对话 | prompt 已构建 | 即将 agent.ainvoke")

        try:
            messages = self._build_initial_messages(message.strip())
            result = await agent_graph.ainvoke(
                {"messages": messages},
                config={
                    "recursion_limit": 10,
                    "callbacks": [TraceCallback(trace)],
                },
            )

            answer = answer_from_agent_result(result)
            trace.emit("阶段 · 终局 | WidgetResult 已组装 | status=ok")

            return WidgetResult(
                title=answer.title,
                content=answer.content,
                status="ok",
                updated_at=now,
                debug_trace=trace.buffer.copy(),
            )
        except Exception as e:
            trace.emit(f"[error] {type(e).__name__}: {e}")
            return WidgetResult(
                title="",
                content="处理请求时出错，请稍后重试。",
                status="error",
                error_msg=str(e),
                can_follow_up=True,
                updated_at=now,
                debug_trace=trace.buffer.copy(),
            )
        finally:
            current_trace.set(None)

    def _build_initial_messages(self, message: str) -> list:
        system_parts: list[str] = [
            "你是桌面任务助手。你可以通过读取 Skill 知识库和执行脚本来完成任务。",
            "",
            "## 可用 Skills：",
        ]
        for s in SkillRegistry.all():
            system_parts.append(f"- {s.name}: {s.description}")
        system_parts.extend(
            [
                "",
                "## 约束：",
                "- 凡需要实时数据或用户私有数据的任务，必须先调用工具获取，禁止凭记忆或猜测回答",
                "- 不要编造 Skill 或脚本不存在的内容",
                "- 如果用户请求需要某个 Skill 但你不确定，先 load_skill_context 确认",
                "- 终局请只输出一行 JSON：{\"title\":\"标题\",\"content\":\"Markdown 正文\"}，不要其它说明",
            ]
        )

        return [
            SystemMessage(content="\n".join(system_parts)),
            HumanMessage(content=message),
        ]
