from __future__ import annotations

from enum import StrEnum


class NodeState(StrEnum):
    UNKNOWN = "UNKNOWN"
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    UNSTABLE = "UNSTABLE"
    COOLDOWN = "COOLDOWN"
    DISABLED = "DISABLED"


class JobStatus(StrEnum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    COOLDOWN = "COOLDOWN"
    DUPLICATE = "DUPLICATE"


class CommandStatus(StrEnum):
    QUEUED = "QUEUED"
    SENT = "SENT"
    ACKED = "ACKED"
    FAILED = "FAILED"


class JobType(StrEnum):
    COMFYUI_GENERATE = "comfyui_generate"
    RESTART_SERVICE = "restart_service"
    RUN_SCRIPT = "run_script"
    DEPLOY = "deploy"

