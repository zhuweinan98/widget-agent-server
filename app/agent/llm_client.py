from __future__ import annotations

import json

from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from app.agent.llm_config import get_chat_model_client_info
from app.agent.registry import SkillRegistry
from app.agent.http_runtime import HttpRuntime
from app.agent.shell_runtime import ShellRuntime
from app.context import current_store, current_trace, current_user_id

_info = get_chat_model_client_info()

llm = ChatOpenAI(
    model=_info["model"],
    api_key=_info["api_key"],
    base_url=_info["base_url"],
    timeout=_info["timeout"],
    temperature=0.3,
)


@tool
def load_skill_context(skill_name: str) -> str:
    """
    加载指定 Skill 的完整 SKILL.md 内容。
    返回内容包含：该 Skill 的操作说明、可用脚本列表、参数说明、输出格式约定。

    Args:
        skill_name: Skill 名称，如 'aihot'、'fund-tracker'
    """
    skill = SkillRegistry.find(skill_name)
    if not skill:
        return f"Skill '{skill_name}' 不存在，请检查名称是否正确"
    return skill.instructions


@tool
def run_shell(command: str) -> str:
    """
    执行一条受白名单约束的 shell 命令，返回 stdout。
    用于替代 Skill 文档中的 curl / python3 scripts/... 示例。

    允许：
    - curl：URL 主机须在 HTTP_ALLOWLIST_HOSTS 内（默认 aihot.virxact.com）
    - python3：仅 skills/*/scripts/*.py，可加安全字符参数

    禁止管道、重定向、分号、后台符等。

    Args:
        command: 完整命令，如
            'curl -sH "User-Agent: Mozilla/5.0 ..." "https://aihot.virxact.com/api/public/daily"'
            'python3 skills/fund-tracker/scripts/fund_report.py 000979 019004'
    """
    trace = current_trace.get()
    return ShellRuntime.run(command, trace=trace)


@tool
def http_request(url: str) -> str:
    """
    对公开 API 发起 GET 请求（用于替代 Skill 文档中的 curl）。
    自动附带浏览器 User-Agent；仅允许访问配置白名单内的主机（默认 aihot.virxact.com）。
    返回响应正文（多为 JSON）；由你解析后再整理成用户可读的 Markdown。

    Args:
        url: 完整 HTTPS URL，须与 SKILL 中 curl 示例的路径与查询参数一致
    """
    trace = current_trace.get()
    return HttpRuntime.get(url, trace=trace)


@tool
def get_user_profile(fields: list[str]) -> str:
    """
    获取当前用户的指定个人信息字段。
    MVP 使用 dot-notation 路径（如 "finance.portfolio"）。

    Args:
        fields: 需要的字段列表，如 ["finance.portfolio", "preferences"]
    """
    uid = current_user_id.get()
    store = current_store.get()
    profile = store.get_user_profile(uid)
    result = {}
    for f in fields:
        keys = f.split(".")
        val: object = profile
        for k in keys:
            val = val.get(k, {}) if isinstance(val, dict) else {}
        result[f] = val
    return json.dumps(result, ensure_ascii=False)


PHASE1_TOOLS = [
    load_skill_context,
    http_request,
    run_shell,
    get_user_profile,
]


def build_phase1_system_prompt() -> str:
    system_parts: list[str] = [
        "你是桌面任务助手（阶段1：调研取数）。通过 Skill 知识库与下列工具收集事实数据。",
        "本阶段只负责调研，终局卡片由后续阶段生成；不要调用 render_card，不要输出 Widget JSON。",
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
            "- 调研结束后用简明文字归纳关键事实（含数字、名称、时间）；资讯/条目类须逐条保留工具返回的 url，供阶段2写入 content；禁止输出终局 JSON 或 Markdown 卡片",
        ]
    )
    return "\n".join(system_parts)


def build_agent_graph(checkpointer) -> object:
    """阶段 1：ReAct 取数，无 render_card。"""
    return create_react_agent(llm, tools=PHASE1_TOOLS, checkpointer=checkpointer)
