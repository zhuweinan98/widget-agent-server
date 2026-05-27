from __future__ import annotations

from langchain_core.callbacks import BaseCallbackHandler

from app.agent.agent_trace import RequestTrace


class TraceCallback(BaseCallbackHandler):
    def __init__(self, trace: RequestTrace) -> None:
        self.trace = trace

    def on_llm_start(self, serialized, messages, **kwargs) -> None:
        n = len(messages) if messages is not None else 0
        self.trace.emit(f"[llm] 开始推理 | context_messages≈{n}")

    def on_tool_start(self, tool, input_str, **kwargs) -> None:
        name = tool.get("name", "unknown") if isinstance(tool, dict) else str(tool)
        preview = str(input_str)[:120]
        self.trace.emit(f"[tool] {name} | input={preview}")

    def on_tool_end(self, output, **kwargs) -> None:
        preview = str(output)[:200]
        self.trace.emit(f"[tool] 结束 | output={preview}")

    def on_llm_end(self, response, **kwargs) -> None:
        self.trace.emit("[llm] 推理结束")
