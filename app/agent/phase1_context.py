from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.agent.agent_trace import preview_text

DEFAULT_MAX_CHARS = 12_000


def build_phase1_context(
    user_message: str,
    messages: list,
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """阶段 1 结束后自动拼 transcript，供阶段 2 使用。"""
    parts: list[str] = [
        "## 用户任务",
        user_message.strip(),
        "",
        "## 阶段1调研记录",
        "",
    ]

    for msg in messages:
        if isinstance(msg, SystemMessage):
            continue
        if isinstance(msg, HumanMessage):
            text = _msg_text(msg)
            if text.strip() == user_message.strip():
                continue
            parts.append("### 用户补充")
            parts.append(preview_text(text, max_len=2000))
            parts.append("")
        elif isinstance(msg, AIMessage):
            text = _msg_text(msg)
            if text:
                parts.append("### 助手")
                parts.append(preview_text(text, max_len=3000))
                parts.append("")
            for tc in getattr(msg, "tool_calls", None) or []:
                name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", "")
                args = tc.get("args") if isinstance(tc, dict) else getattr(tc, "args", {})
                parts.append(f"### 工具调用 {name}")
                parts.append(preview_text(str(args), max_len=500))
                parts.append("")
        elif isinstance(msg, ToolMessage):
            name = getattr(msg, "name", "tool")
            parts.append(f"### 工具结果 {name}")
            parts.append(preview_text(_msg_text(msg), max_len=4000))
            parts.append("")

    body = "\n".join(parts).strip()
    if len(body) <= max_chars:
        return body
    head = body[: max_chars // 2]
    tail = body[-(max_chars - len(head) - 40) :]
    return head + "\n\n…[中间内容已截断]…\n\n" + tail


def _msg_text(msg) -> str:
    content = msg.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            p.get("text", "")
            for p in content
            if isinstance(p, dict) and p.get("type") == "text"
        ]
        return "\n".join(x for x in parts if x)
    return str(content or "")
