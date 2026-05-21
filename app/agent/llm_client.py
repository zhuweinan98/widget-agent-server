from __future__ import annotations

import json

from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from app.agent.llm_config import get_chat_model_client_info
from app.agent.registry import SkillRegistry
from app.agent.http_runtime import HttpRuntime
from app.agent.tool_runtime import ToolRuntime
from app.context import current_store, current_trace, current_user_id
from app.models import AgentAnswer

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
def run_skill_script(skill_name: str, script: str) -> str:
    """
    执行指定 Skill 下 scripts/ 目录中的某个 Python 脚本，返回 stdout。
    LLM 通过 load_skill_context 读取 SKILL.md 后，得知有哪些脚本可以调，再调用此工具执行。

    Args:
        skill_name: Skill 名称，如 'aihot'
        script: 脚本文件名，如 'ai_hot_daily.py'（只传文件名，不含路径分隔符）
    """
    trace = current_trace.get()
    return ToolRuntime.execute(skill_name, script, trace=trace)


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


TOOLS = [load_skill_context, http_request, run_skill_script, get_user_profile]

# Ollama 小模型往往不支持 structured output；openai/DeepSeek 用 AgentAnswer 约束终局
if _info.get("mode") == "openai":
    agent_graph = create_react_agent(llm, tools=TOOLS, response_format=AgentAnswer)
else:
    agent_graph = create_react_agent(llm, tools=TOOLS)
