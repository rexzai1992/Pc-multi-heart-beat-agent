from __future__ import annotations

import os

from shared.config import AppConfig

from control_plane.security.auth import telegram_user_allowed
from control_plane.state.cluster_state import ClusterState


def telegram_enabled(config: AppConfig) -> bool:
    return config.telegram.enabled and bool(os.getenv(config.telegram.bot_token_env))


def build_command_summary(config: AppConfig, state: ClusterState, user_id: int, command: str) -> str:
    if not telegram_user_allowed(config, user_id):
        return "Unauthorized."
    if command in {"/status", "/nodes"}:
        return "\n".join(f"{node.node_id}: {node.state}" for node in state.list_nodes())
    if command == "/jobs":
        jobs = state.list_jobs()
        return "\n".join(f"{job.job_id}: {job.status} -> {job.target_node}" for job in jobs) or "No jobs."
    return "Command hook exists in MVP; run/restart/override should call REST-equivalent state methods."

