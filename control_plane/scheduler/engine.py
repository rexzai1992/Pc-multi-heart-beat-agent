from __future__ import annotations

from datetime import datetime

from shared.config import AppConfig
from shared.constants import NodeState
from control_plane.state.cluster_state import ClusterState


class SchedulerEngine:
    def __init__(self, config: AppConfig, state: ClusterState):
        self.config = config
        self.state = state
        self.failsafe_mode = False

    def on_heartbeat_event(self, node_id: str, now: datetime | None = None) -> None:
        now = now or datetime.utcnow()
        self.state.evaluate_timeouts(now)
        unstable_count = sum(1 for node in self.state.list_nodes() if node.state == NodeState.UNSTABLE)
        self.failsafe_mode = unstable_count >= 2
        if self.failsafe_mode:
            return
        return
