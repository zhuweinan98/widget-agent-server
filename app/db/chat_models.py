from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ChatSessionRow:
    session_id: str
    user_id: str
    title: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ChatMessageRow:
    id: int
    session_id: str
    role: str
    content: str
    created_at: str
