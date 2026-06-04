from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from shared.constants import CommandStatus, JobStatus, JobType, NodeState


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Metrics(BaseModel):
    cpu_percent: float | None = None
    ram_percent: float | None = None
    gpu_percent: float | None = None
    gpu_memory_percent: float | None = None
    latency_ms: float | None = None


class HeartbeatMessage(BaseModel):
    node_id: str
    state: NodeState = NodeState.HEALTHY
    metrics: Metrics = Field(default_factory=Metrics)
    timestamp: datetime = Field(default_factory=utcnow)


class NodeSnapshot(BaseModel):
    node_id: str
    state: NodeState
    role: str
    display_name: str
    last_heartbeat_at: datetime | None = None
    unstable_since: datetime | None = None
    cooldown_until: datetime | None = None
    failures_in_window: int = 0
    restarts_in_window: int = 0
    metrics: Metrics = Field(default_factory=Metrics)


class JobCreate(BaseModel):
    job_id: UUID = Field(default_factory=uuid4)
    type: JobType
    target_node: str
    payload: dict[str, Any] = Field(default_factory=dict)
    fallback_node: str | None = None


class JobRecord(JobCreate):
    status: JobStatus = JobStatus.PENDING
    attempts: int = 0
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    last_error: str | None = None


class RestartRequest(BaseModel):
    node_id: str
    override: bool = False
    reason: str = "manual"


class Command(BaseModel):
    command_id: UUID = Field(default_factory=uuid4)
    node_id: str
    type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: CommandStatus = CommandStatus.QUEUED
    created_at: datetime = Field(default_factory=utcnow)


class JobResult(BaseModel):
    job_id: UUID
    node_id: str
    status: JobStatus
    error: str | None = None
