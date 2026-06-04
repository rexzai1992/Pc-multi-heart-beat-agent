from __future__ import annotations

from pathlib import Path

from shared.config import AppConfig, ClusterConfig, NodeConfig, OffHours, SafetyConfig, TelegramConfig


def make_config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        cluster=ClusterConfig(database_path=str(tmp_path / "state.sqlite3")),
        safety=SafetyConfig(
            heartbeat_unstable_after_seconds=30,
            restart_after_continuous_failure_seconds=60,
            restart_window_seconds=600,
            max_restarts_per_window=1,
            max_failed_restarts_before_cooldown=3,
            failure_window_seconds=600,
            max_failures_before_cooldown=5,
            cooldown_seconds=1800,
            command_rate_limit_seconds=5,
        ),
        telegram=TelegramConfig(),
        nodes={
            "pc1": NodeConfig(role="control_plane", display_name="PC1", address="127.0.0.1", allow_jobs=False),
            "pc2": NodeConfig(
                role="ai_worker",
                display_name="PC2",
                address="127.0.0.1",
                allow_jobs=True,
                off_hours=OffHours(start="22:00", end="08:00"),
            ),
            "pc3": NodeConfig(
                role="web_worker",
                display_name="PC3",
                address="127.0.0.1",
                allow_jobs=True,
                off_hours=OffHours(start="22:00", end="08:00"),
            ),
        },
    )
