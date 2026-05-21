from __future__ import annotations

from abc import ABC, abstractmethod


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
