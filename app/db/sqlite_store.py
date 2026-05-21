from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from app.db.base_store import BaseStore
from app.db.memory_store import _deep_merge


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


def get_store() -> BaseStore:
    from app.config import SQLITE_PATH

    return SQLiteStore(SQLITE_PATH)
