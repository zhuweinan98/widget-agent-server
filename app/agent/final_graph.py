from __future__ import annotations

from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from app.agent.llm_client import llm
from app.agent.render_card import FINAL_TOOLS

_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


def _load_prompt(name: str) -> str:
    return (_PROMPTS_DIR / name).read_text(encoding="utf-8").strip()


def widget_final_system_prompt() -> str:
    return _load_prompt("widget_final.md")


def chat_final_system_prompt() -> str:
    return _load_prompt("chat_final.md")


def build_final_graph() -> object:
    """阶段 2：仅 render_card，无 checkpointer（单次 invoke）。"""
    return create_react_agent(llm, tools=FINAL_TOOLS)


def build_phase2_messages(*, mode: str, phase1_context: str) -> list:
    if mode == "chat":
        system = chat_final_system_prompt()
    else:
        system = widget_final_system_prompt()
    human = (
        "请根据以下阶段1调研记录，调用 render_card 输出终局。\n\n"
        f"{phase1_context}"
    )
    return [
        SystemMessage(content=system),
        HumanMessage(content=human),
    ]
