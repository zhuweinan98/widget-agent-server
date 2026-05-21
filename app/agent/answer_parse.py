from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessage

from app.models import AgentAnswer

_HEADING_DECOR_RE = re.compile(
    r"^\*\*(?P<core>[^*]+)\*\*(?P<rest>.*)$", re.DOTALL
)


def answer_from_agent_result(result: dict) -> AgentAnswer:
    """从 LangGraph 结果取终局：优先 structured_response，否则解析最后一条 AI 正文。"""
    structured = result.get("structured_response")
    if structured is not None:
        if isinstance(structured, AgentAnswer):
            return finalize_agent_answer(structured)
        if isinstance(structured, dict):
            return finalize_agent_answer(
                AgentAnswer(
                    title=str(structured.get("title", "回复")),
                    content=str(structured.get("content", "")),
                )
            )

    text = _last_ai_text(result.get("messages") or [])
    if not text:
        raise ValueError("模型未返回可用正文（最后一条 assistant 消息为空）")

    parsed = _try_json_answer(text)
    if parsed:
        return finalize_agent_answer(parsed)

    return finalize_agent_answer(_plain_text_answer(text))


def finalize_agent_answer(answer: AgentAnswer) -> AgentAnswer:
    """终局数据：title 单独字段，content 不得再重复标题行。"""
    return AgentAnswer(
        title=answer.title,
        content=strip_title_from_content(answer.title, answer.content),
    )


def _normalize_heading(text: str) -> str:
    s = (text or "").strip()
    m = _HEADING_DECOR_RE.match(s)
    if m:
        s = m.group("core") + m.group("rest")
    s = re.sub(r"^#+\s*", "", s)
    s = re.sub(r"\*+", "", s)
    return s.strip()


def content_starts_with_title(title: str, content: str) -> bool:
    t = _normalize_heading(title)
    if not t or not (content or "").strip():
        return False
    first_line = content.strip().splitlines()[0]
    h = _normalize_heading(first_line)
    return (
        h == t
        or h.startswith(t + "（")
        or h.startswith(t + "(")
        or h.startswith(t + " ")
    )


def strip_title_from_content(title: str, content: str) -> str:
    if not content_starts_with_title(title, content):
        return content
    lines = content.splitlines()
    if len(lines) <= 1:
        return ""
    return "\n".join(lines[1:]).strip()


def _last_ai_text(messages: list) -> str:
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            content = msg.content
            if isinstance(content, str) and content.strip():
                return content.strip()
            if isinstance(content, list):
                parts = [
                    p.get("text", "")
                    for p in content
                    if isinstance(p, dict) and p.get("type") == "text"
                ]
                joined = "\n".join(x for x in parts if x).strip()
                if joined:
                    return joined
    return ""


def _try_json_answer(text: str) -> AgentAnswer | None:
    seen: set[str] = set()
    for candidate in _json_candidates(text):
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "title" in data and "content" in data:
            return finalize_agent_answer(
                AgentAnswer(
                    title=str(data["title"]),
                    content=str(data["content"]),
                )
            )
    return None


def _json_candidates(text: str) -> list[str]:
    raw = text.strip()
    out: list[str] = []

    for m in re.finditer(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw):
        out.append(m.group(1).strip())

    if raw.startswith("{"):
        out.append(raw)

    starts = [i for i, c in enumerate(raw) if c == "{"]
    for start in reversed(starts):
        block = _brace_block(raw, start)
        if block:
            out.append(block)

    return out


def _brace_block(text: str, start: int) -> str | None:
    depth = 0
    for j in range(start, len(text)):
        ch = text[j]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : j + 1]
    return None


def _plain_text_answer(text: str) -> AgentAnswer:
    """兜底：去掉末尾 JSON 块，避免整段当 content。"""
    stripped = text.strip()
    last_json = None
    for candidate in reversed(_json_candidates(stripped)):
        last_json = candidate
        break
    if last_json and stripped.endswith(last_json):
        stripped = stripped[: -len(last_json)].strip()
    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
    if not lines:
        return AgentAnswer(title="回复", content=stripped or text)
    title = lines[0][:80]
    content = stripped if len(lines) > 1 else lines[0]
    return AgentAnswer(title=title, content=content)
