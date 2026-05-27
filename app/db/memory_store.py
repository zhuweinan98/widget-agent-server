from __future__ import annotations

from datetime import datetime, timezone

from app.db.base_store import BaseStore
from app.db.chat_models import ChatMessageRow, ChatSessionRow


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


class MemoryStore(BaseStore):
    def __init__(self) -> None:
        self._data: dict[str, dict] = {}
        self._sessions: dict[str, ChatSessionRow] = {}
        self._messages: dict[str, list[ChatMessageRow]] = {}
        self._msg_seq = 0

    def get_user_profile(self, user_id: str) -> dict:
        return dict(self._data.get(user_id, {}))

    def save_user_profile(self, user_id: str, profile: dict) -> None:
        self._data[user_id] = dict(profile)

    def update_user_profile(self, user_id: str, patch: dict) -> None:
        current = self.get_user_profile(user_id)
        merged = _deep_merge(current, patch)
        self._data[user_id] = merged

    def create_chat_session(
        self, user_id: str, session_id: str, title: str
    ) -> ChatSessionRow:
        now = _now_iso()
        row = ChatSessionRow(
            session_id=session_id,
            user_id=user_id,
            title=title,
            created_at=now,
            updated_at=now,
        )
        self._sessions[session_id] = row
        self._messages.setdefault(session_id, [])
        return row

    def get_chat_session(self, user_id: str, session_id: str) -> ChatSessionRow | None:
        row = self._sessions.get(session_id)
        if row is None or row.user_id != user_id:
            return None
        return row

    def list_chat_sessions(
        self, user_id: str, *, limit: int = 50
    ) -> list[ChatSessionRow]:
        rows = [r for r in self._sessions.values() if r.user_id == user_id]
        rows.sort(key=lambda r: r.updated_at, reverse=True)
        return rows[:limit]

    def touch_chat_session(self, session_id: str, *, title: str | None = None) -> None:
        row = self._sessions.get(session_id)
        if row is None:
            return
        now = _now_iso()
        self._sessions[session_id] = ChatSessionRow(
            session_id=row.session_id,
            user_id=row.user_id,
            title=title if title is not None else row.title,
            created_at=row.created_at,
            updated_at=now,
        )

    def delete_chat_session(self, user_id: str, session_id: str) -> bool:
        row = self.get_chat_session(user_id, session_id)
        if row is None:
            return False
        del self._sessions[session_id]
        self._messages.pop(session_id, None)
        return True

    def append_chat_message(
        self, session_id: str, role: str, content: str
    ) -> ChatMessageRow:
        self._msg_seq += 1
        now = _now_iso()
        msg = ChatMessageRow(
            id=self._msg_seq,
            session_id=session_id,
            role=role,
            content=content,
            created_at=now,
        )
        self._messages.setdefault(session_id, []).append(msg)
        return msg

    def list_chat_messages(
        self, session_id: str, *, limit: int = 200
    ) -> list[ChatMessageRow]:
        return list(self._messages.get(session_id, [])[-limit:])


def _deep_merge(base: dict, patch: dict) -> dict:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out
