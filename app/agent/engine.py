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
