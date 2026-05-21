from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessage

from app.models import AgentAnswer


def answer_from_agent_result(result: dict) -> AgentAnswer:
    """从 LangGraph 结果取终局：优先 structured_response，否则解析最后一条 AI 正文。"""
    structured = result.get("structured_response")
    if structured is not None:
        if isinstance(structured, AgentAnswer):
            return structured
        if isinstance(structured, dict):
            return AgentAnswer(
                title=str(structured.get("title", "回复")),
                content=str(structured.get("content", "")),
            )

    text = _last_ai_text(result.get("messages") or [])
    if not text:
        raise ValueError("模型未返回可用正文（最后一条 assistant 消息为空）")

    parsed = _try_json_answer(text)
    if parsed:
        return parsed

    return _plain_text_answer(text)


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
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    if not raw.startswith("{"):
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if isinstance(data, dict) and "title" in data and "content" in data:
        return AgentAnswer(title=str(data["title"]), content=str(data["content"]))
    return None


def _plain_text_answer(text: str) -> AgentAnswer:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return AgentAnswer(title="回复", content=text)
    title = lines[0][:80]
    content = text if len(lines) > 1 else lines[0]
    return AgentAnswer(title=title, content=content)
