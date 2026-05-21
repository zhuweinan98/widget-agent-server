from __future__ import annotations

from app.db.base_store import BaseStore


class MemoryStore(BaseStore):
    def __init__(self) -> None:
        self._data: dict[str, dict] = {}

    def get_user_profile(self, user_id: str) -> dict:
        return dict(self._data.get(user_id, {}))

    def save_user_profile(self, user_id: str, profile: dict) -> None:
        self._data[user_id] = dict(profile)

    def update_user_profile(self, user_id: str, patch: dict) -> None:
        current = self.get_user_profile(user_id)
        merged = _deep_merge(current, patch)
        self._data[user_id] = merged


def _deep_merge(base: dict, patch: dict) -> dict:
    out = dict(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out
