from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class WidgetResult(BaseModel):
    title: str
    content: str
    status: str = "ok"
    error_msg: str = ""
    can_follow_up: bool = True
    updated_at: str
    debug_trace: list[str] = Field(default_factory=list)


class AgentAnswer(BaseModel):
    title: str
    content: str


class ChatRequest(BaseModel):
    user_id: str
    message: str

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, v: str) -> str:
        if not (v or "").strip():
            raise ValueError("message 不能为空")
        return v.strip()


class SkillMetadata(BaseModel):
    name: str
    description: str
