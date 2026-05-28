from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool

from app.models import WidgetListItem, WidgetResult

CHAT_TEMPLATE = "chat_text"
TEMPLATE_ENUM = frozenset({"list_card", "icon_title", "image_card", CHAT_TEMPLATE})

NEED_MORE_STEPS_RE = re.compile(r"need\s+more\s+steps", re.IGNORECASE)
MAX_LIST_ITEMS = 5

ICON_EMPTY = ""
ICON_HOLDINGS = frozenset({"up", "down", ICON_EMPTY})
ICON_NEWS = frozenset({"high", "medium", "low", ICON_EMPTY})
ICON_ALL = ICON_HOLDINGS | ICON_NEWS


def _has_need_more_steps(title: str, content: str, headline: str = "") -> bool:
    for s in (title, content, headline):
        if s and NEED_MORE_STEPS_RE.search(s):
            return True
    return False


def _coerce_json_list(raw: Any) -> list | None:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, list) else None
    return None


def _norm_icon(raw: Any) -> str:
    icon = str(raw or "").strip().lower()
    return icon if icon in ICON_ALL else ICON_EMPTY


def _norm_items(raw: Any, *, with_value: bool) -> list[dict[str, str]]:
    raw = _coerce_json_list(raw)
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for it in raw:
        if not isinstance(it, dict):
            continue
        row: dict[str, str] = {
            "title": str(it.get("title", "") or "").strip(),
            "icon": _norm_icon(it.get("icon")),
        }
        if with_value:
            row["value"] = str(it.get("value", "") or "").strip()
        out.append(row)
    return out[:MAX_LIST_ITEMS]


def _check_extra_fields(raw: dict[str, Any]) -> tuple[bool, str]:
    if raw.get("stats") or raw.get("data_points"):
        return False, "不允许字段 stats 或 data_points"
    items = raw.get("items")
    if isinstance(items, list):
        for i, it in enumerate(items):
            if isinstance(it, dict) and str(it.get("subtitle", "") or "").strip():
                return False, f"items[{i}] 不允许 subtitle"
    return True, ""


def normalize_card_payload(raw: dict[str, Any]) -> dict[str, Any]:
    template = str(raw.get("template", "") or "").strip()
    with_value = template == "list_card"
    return {
        "template": template,
        "title": str(raw.get("title", "") or "").strip(),
        "content": str(raw.get("content", "") or ""),
        "items": _norm_items(raw.get("items"), with_value=with_value),
        "headline": str(raw.get("headline", "") or "").strip(),
        "subtitle": str(raw.get("subtitle", "") or "").strip(),
        "image_url": str(raw.get("image_url", "") or "").strip(),
    }


def validate_card_payload(
    card: dict[str, Any],
    *,
    chat_mode: bool = False,
) -> tuple[bool, str]:
    ok, err = _check_extra_fields(card)
    if not ok:
        return False, err

    c = normalize_card_payload(card)
    template = c["template"]
    title = c["title"]
    content = c["content"]
    headline = c["headline"]

    if not title:
        return False, "title 为空"
    if not template or template not in TEMPLATE_ENUM:
        return False, "template 为空或不在枚举内"
    if chat_mode:
        if template != CHAT_TEMPLATE:
            return False, f"对话终局 template 必须为 {CHAT_TEMPLATE}"
    elif template == CHAT_TEMPLATE:
        return False, f"{CHAT_TEMPLATE} 仅用于 /chat"
    if _has_need_more_steps(title, content, headline):
        return False, "title、content 或 headline 含 need more steps"
    if not (content or "").strip():
        return False, "content 为空（须为完整 Markdown 原文）"

    items = c["items"]

    if template == "list_card":
        if not items:
            return False, "list_card 需要 items 非空"
        for i, it in enumerate(items):
            if not it["title"]:
                return False, f"list_card items[{i}] 缺少 title"
            if it["icon"] not in ICON_HOLDINGS:
                return False, (
                    f"list_card items[{i}] icon 须为 up、down 或空"
                )
        return True, ""

    if template == "icon_title":
        if not items:
            return False, "icon_title 需要 items 非空"
        raw_items = card.get("items")
        if not isinstance(raw_items, list):
            raw_items = []
        for i, it in enumerate(items):
            if not it["title"]:
                return False, f"icon_title items[{i}] 缺少 title"
            raw_it = raw_items[i] if i < len(raw_items) else {}
            if isinstance(raw_it, dict) and str(raw_it.get("value", "") or "").strip():
                return False, f"icon_title items[{i}] 不得包含 value"
            if it["icon"] in ("up", "down"):
                return False, f"icon_title items[{i}] 不得使用 up/down"
            if it["icon"] not in ICON_NEWS:
                return False, f"icon_title items[{i}] icon 非法"
        return True, ""

    if template == CHAT_TEMPLATE:
        if items:
            return False, "chat_text 不得包含 items"
        if headline or c["subtitle"] or c["image_url"]:
            return False, "chat_text 不得包含 headline/subtitle/image_url"
        return True, ""

    if template == "image_card":
        if not headline:
            return False, "image_card 需要 headline 非空"
        if items:
            return False, "image_card 不得包含 items"
        return True, ""

    raise AssertionError(f"未实现的 template 校验: {template!r}")


def card_to_widget_result(
    card: dict[str, Any],
    *,
    updated_at: str,
    debug_trace: list[str],
    can_follow_up: bool,
) -> WidgetResult:
    c = normalize_card_payload(card)
    return WidgetResult(
        title=c["title"],
        content=c["content"],
        template=c["template"],
        items=[WidgetListItem(**it) for it in c["items"]],
        headline=c["headline"],
        subtitle=c["subtitle"],
        image_url=c["image_url"],
        status="ok",
        error_msg="",
        can_follow_up=can_follow_up,
        updated_at=updated_at,
        debug_trace=debug_trace,
    )


def error_widget_result(
    error_msg: str,
    *,
    updated_at: str,
    debug_trace: list[str],
    can_follow_up: bool,
) -> WidgetResult:
    return WidgetResult(
        title="",
        content="",
        template="",
        status="error",
        error_msg=error_msg,
        can_follow_up=can_follow_up,
        updated_at=updated_at,
        debug_trace=debug_trace,
    )


def extract_render_card_from_messages(messages: list) -> dict[str, Any] | None:
    last: dict[str, Any] | None = None

    for msg in messages:
        if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
            for tc in msg.tool_calls:
                name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", "")
                if name != "render_card":
                    continue
                args = tc.get("args") if isinstance(tc, dict) else getattr(tc, "args", {})
                if isinstance(args, dict) and args:
                    last = args

    if last is not None:
        return last

    for msg in reversed(messages):
        if not isinstance(msg, ToolMessage):
            continue
        if getattr(msg, "name", None) != "render_card":
            continue
        content = msg.content
        if isinstance(content, str) and content.strip().startswith("{"):
            try:
                data = json.loads(content)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and data.get("template"):
                return data
    return None


def phase2_trace_line(card: dict[str, Any]) -> str:
    c = normalize_card_payload(card)
    t = c["template"]
    if t in ("list_card", "icon_title"):
        return f"phase2: render_card template={t} items={len(c['items'])}"
    if t == "image_card":
        return f"phase2: render_card template=image_card headline=yes"
    return f"phase2: render_card template={t}"


@tool
def render_card(
    template: str,
    title: str,
    content: str = "",
    items: list[dict[str, Any]] | None = None,
    headline: str = "",
    subtitle: str = "",
    image_url: str = "",
) -> str:
    """
    输出终局 JSON。Widget：list_card | icon_title | image_card。对话：chat_text。

    list_card：items[] {icon, title, value?}，最多 5 条。
    icon_title：items[] {icon, title}，无 value。
    image_card：headline 必填；不要 items。
    chat_text：仅 title + content（Markdown）；不要 items/headline/subtitle/image_url。

    icon：up/down/high/medium/low/空。
    """
    payload = normalize_card_payload(
        {
            "template": template,
            "title": title,
            "content": content,
            "items": items or [],
            "headline": headline,
            "subtitle": subtitle,
            "image_url": image_url,
        }
    )
    return json.dumps(payload, ensure_ascii=False)


FINAL_TOOLS = [render_card]
