from __future__ import annotations

from shared.config import AppConfig


def telegram_user_allowed(config: AppConfig, user_id: int) -> bool:
    return user_id in set(config.telegram.allowed_user_ids)

