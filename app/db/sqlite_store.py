from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from datetime import datetime, timezone

from app.db.base_store import BaseStore
from app.db.chat_models import ChatMessageRow, ChatSessionRow
from app.db.memory_store import _deep_merge


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


class SQLiteStore(BaseStore):
    def __init__(self, db_path: str) -> None:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_profiles (
                    user_id TEXT PRIMARY KEY,
                    profile_json TEXT NOT NULL,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_chat_sessions_user
                ON chat_sessions (user_id, updated_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES chat_sessions(session_id)
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_chat_messages_session
                ON chat_messages (session_id, id ASC)
                """
            )
            conn.commit()

    def get_user_profile(self, user_id: str) -> dict:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT profile_json FROM user_profiles WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        if not row:
            return {}
        try:
            return json.loads(row["profile_json"])
        except json.JSONDecodeError:
            return {}

    def save_user_profile(self, user_id: str, profile: dict) -> None:
        payload = json.dumps(profile, ensure_ascii=False)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_profiles (user_id, profile_json)
                VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    profile_json = excluded.profile_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, payload),
            )
            conn.commit()

    def update_user_profile(self, user_id: str, patch: dict) -> None:
        current = self.get_user_profile(user_id)
        merged = _deep_merge(current, patch)
        self.save_user_profile(user_id, merged)

    def create_chat_session(
        self, user_id: str, session_id: str, title: str
    ) -> ChatSessionRow:
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_sessions (session_id, user_id, title, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, user_id, title, now, now),
            )
            conn.commit()
        return ChatSessionRow(
            session_id=session_id,
            user_id=user_id,
            title=title,
            created_at=now,
            updated_at=now,
        )

    def get_chat_session(self, user_id: str, session_id: str) -> ChatSessionRow | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT session_id, user_id, title, created_at, updated_at
                FROM chat_sessions
                WHERE session_id = ? AND user_id = ?
                """,
                (session_id, user_id),
            ).fetchone()
        if not row:
            return None
        return ChatSessionRow(
            session_id=row["session_id"],
            user_id=row["user_id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def list_chat_sessions(
        self, user_id: str, *, limit: int = 50
    ) -> list[ChatSessionRow]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT session_id, user_id, title, created_at, updated_at
                FROM chat_sessions
                WHERE user_id = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        return [
            ChatSessionRow(
                session_id=r["session_id"],
                user_id=r["user_id"],
                title=r["title"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def touch_chat_session(self, session_id: str, *, title: str | None = None) -> None:
        now = _now_iso()
        with self._connect() as conn:
            if title is not None:
                conn.execute(
                    """
                    UPDATE chat_sessions
                    SET updated_at = ?, title = ?
                    WHERE session_id = ?
                    """,
                    (now, title, session_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE chat_sessions SET updated_at = ? WHERE session_id = ?
                    """,
                    (now, session_id),
                )
            conn.commit()

    def delete_chat_session(self, user_id: str, session_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                """
                DELETE FROM chat_sessions
                WHERE session_id = ? AND user_id = ?
                """,
                (session_id, user_id),
            )
            conn.execute(
                "DELETE FROM chat_messages WHERE session_id = ?", (session_id,)
            )
            conn.commit()
            return cur.rowcount > 0

    def append_chat_message(
        self, session_id: str, role: str, content: str
    ) -> ChatMessageRow:
        now = _now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_messages (session_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, role, content, now),
            )
            msg_id = int(cur.lastrowid)
            conn.commit()
        return ChatMessageRow(
            id=msg_id,
            session_id=session_id,
            role=role,
            content=content,
            created_at=now,
        )

    def list_chat_messages(
        self, session_id: str, *, limit: int = 200
    ) -> list[ChatMessageRow]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, session_id, role, content, created_at
                FROM chat_messages
                WHERE session_id = ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
        return [
            ChatMessageRow(
                id=r["id"],
                session_id=r["session_id"],
                role=r["role"],
                content=r["content"],
                created_at=r["created_at"],
            )
            for r in rows
        ]


def get_store() -> BaseStore:
    from app.config import SQLITE_PATH

    return SQLiteStore(SQLITE_PATH)
