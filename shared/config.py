from __future__ import annotations

from datetime import time
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class OffHours(BaseModel):
    start: str
    end: str

    def parsed(self) -> tuple[time, time]:
        return time.fromisoformat(self.start), time.fromisoformat(self.end)


class NodeConfig(BaseModel):
    role: str
    display_name: str
    address: str
    allow_jobs: bool = True
    agent_http_enabled: bool = True
    agent_http_port: int = 8010
    off_hours: OffHours | None = None
    service_commands: dict[str, str] = Field(default_factory=dict)


class ClusterConfig(BaseModel):
    control_plane_host: str = "0.0.0.0"
    control_plane_port: int = 8000
    database_path: str = "cluster_state.sqlite3"
    timezone: str = "Asia/Kuala_Lumpur"


class SafetyConfig(BaseModel):
    heartbeat_interval_seconds: int = 5
    metrics_interval_seconds: int = 10
    heartbeat_unstable_after_seconds: int = 30
    restart_after_continuous_failure_seconds: int = 60
    restart_window_seconds: int = 600
    max_restarts_per_window: int = 1
    max_failed_restarts_before_cooldown: int = 3
    failure_window_seconds: int = 600
    max_failures_before_cooldown: int = 5
    cooldown_seconds: int = 1800
    command_rate_limit_seconds: int = 5
    gpu_route_away_percent: int = 85
    job_retry_limit: int = 1
    reconnect_backoff_seconds: list[int] = Field(default_factory=lambda: [1, 2, 5, 10, 30])


class TelegramConfig(BaseModel):
    enabled: bool = False
    bot_token: str | None = None
    bot_token_env: str = "TELEGRAM_BOT_TOKEN"
    allowed_user_ids: list[int] = Field(default_factory=list)
    delivery_mode: str = "webhook"
    webhook_url: str = "https://teleheartbeat.izzul.xyz/telegram/webhook"
    webhook_secret: str | None = None


class AppConfig(BaseModel):
    cluster: ClusterConfig = Field(default_factory=ClusterConfig)
    safety: SafetyConfig = Field(default_factory=SafetyConfig)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    nodes: dict[str, NodeConfig]


def load_config(path: str | Path = "config.yaml") -> AppConfig:
    config_path = Path(path)
    raw: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    return AppConfig.model_validate(raw)


def write_config(config: AppConfig, path: str | Path = "config.yaml") -> None:
    config_path = Path(path)
    config_path.write_text(
        yaml.safe_dump(config.model_dump(mode="json"), sort_keys=False),
        encoding="utf-8",
    )
