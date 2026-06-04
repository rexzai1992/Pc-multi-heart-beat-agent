from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo

from shared.config import NodeConfig, SafetyConfig
from shared.constants import NodeState
from shared.schemas import Metrics


def is_off_hours(node: NodeConfig, now: datetime) -> bool:
    if not node.off_hours:
        return False
    start, end = node.off_hours.parsed()
    current = now.time().replace(second=0, microsecond=0)
    return _time_in_window(current, start, end)


def local_now(timezone_name: str) -> datetime:
    return datetime.now(ZoneInfo(timezone_name)).replace(tzinfo=None)


def _time_in_window(current: time, start: time, end: time) -> bool:
    if start < end:
        return start <= current < end
    return current >= start or current < end


def state_from_metrics(metrics: Metrics, safety: SafetyConfig) -> NodeState:
    if metrics.gpu_percent is not None and metrics.gpu_percent > safety.gpu_route_away_percent:
        return NodeState.DEGRADED
    if metrics.latency_ms is not None and metrics.latency_ms > 2000:
        return NodeState.DEGRADED
    return NodeState.HEALTHY
