from __future__ import annotations

from abc import ABC, abstractmethod

from app.db.chat_models import ChatMessageRow, ChatSessionRow


class BaseStore(ABC):
    @abstractmethod
    def get_user_profile(self, user_id: str) -> dict:
        pass

    @abstractmethod
    def save_user_profile(self, user_id: str, profile: dict) -> None:
        pass

    @abstractmethod
    def update_user_profile(self, user_id: str, patch: dict) -> None:
        pass

    @abstractmethod
    def create_chat_session(
        self, user_id: str, session_id: str, title: str
    ) -> ChatSessionRow:
        pass

    @abstractmethod
    def get_chat_session(self, user_id: str, session_id: str) -> ChatSessionRow | None:
        pass

    @abstractmethod
    def list_chat_sessions(
        self, user_id: str, *, limit: int = 50
    ) -> list[ChatSessionRow]:
        pass

    @abstractmethod
    def touch_chat_session(self, session_id: str, *, title: str | None = None) -> None:
        pass

    @abstractmethod
    def delete_chat_session(self, user_id: str, session_id: str) -> bool:
        pass

    @abstractmethod
    def append_chat_message(
        self, session_id: str, role: str, content: str
    ) -> ChatMessageRow:
        pass

    @abstractmethod
    def list_chat_messages(
        self, session_id: str, *, limit: int = 200
    ) -> list[ChatMessageRow]:
        pass
