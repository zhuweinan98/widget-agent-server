from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class WidgetListItem(BaseModel):
    title: str = ""
    value: str = ""
    icon: str = ""


class WidgetResult(BaseModel):
    title: str = ""
    content: str = ""
    template: str = ""
    items: list[WidgetListItem] = Field(default_factory=list)
    headline: str = ""
    subtitle: str = ""
    image_url: str = ""
    status: str = "ok"
    error_msg: str = ""
    can_follow_up: bool = True
    updated_at: str = ""
    debug_trace: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    """Widget 单次任务（无 session，每次新 thread）。"""

    user_id: str
    message: str

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, v: str) -> str:
        if not (v or "").strip():
            raise ValueError("message 不能为空")
        return v.strip()


class ChatTurnRequest(BaseModel):
    """多轮聊天（Checkpointer thread_id = session_id）。"""

    user_id: str
    message: str
    session_id: str | None = None

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, v: str) -> str:
        if not (v or "").strip():
            raise ValueError("message 不能为空")
        return v.strip()

    @field_validator("session_id")
    @classmethod
    def session_id_strip(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        return s or None


class ChatResponse(BaseModel):
    session_id: str
    title: str
    content: str
    status: str = "ok"
    error_msg: str = ""
    can_follow_up: bool = True
    updated_at: str
    debug_trace: list[str] = Field(default_factory=list)


class ChatSessionSummary(BaseModel):
    session_id: str
    title: str
    created_at: str
    updated_at: str


class ChatMessageItem(BaseModel):
    id: int
    role: str
    content: str
    created_at: str


class SkillMetadata(BaseModel):
    name: str
    description: str
