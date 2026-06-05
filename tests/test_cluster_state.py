from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from conftest import make_config
from control_plane.router.job_router import JobRouter
from control_plane.state.cluster_state import ClusterState
from shared.constants import JobStatus, JobType, NodeState
from shared.schemas import HeartbeatMessage, JobCreate


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def test_heartbeat_timeout_marks_unstable(tmp_path):
    state = ClusterState(make_config(tmp_path))
    old = utcnow() - timedelta(seconds=31)
    state.record_heartbeat(HeartbeatMessage(node_id="pc2", timestamp=old))
    state._conn.execute("UPDATE nodes SET last_heartbeat_at = ? WHERE node_id = ?", (old.isoformat(), "pc2"))

    state.evaluate_timeouts(utcnow())

    assert state.get_node("pc2").state == NodeState.UNSTABLE


def test_workers_start_unknown_until_first_heartbeat(tmp_path):
    state = ClusterState(make_config(tmp_path))

    assert state.get_node("pc1").state == NodeState.HEALTHY
    assert state.get_node("pc2").state == NodeState.UNKNOWN
    assert state.get_node("pc3").state == NodeState.UNKNOWN


def test_restart_rate_limit(tmp_path):
    state = ClusterState(make_config(tmp_path))

    ok, _, _ = state.request_restart("pc2", override=False, reason="manual")
    blocked, message, _ = state.request_restart("pc2", override=False, reason="manual")

    assert ok
    assert not blocked
    assert message == "restart rate limit reached"


def test_circuit_breaker_enters_cooldown(tmp_path):
    state = ClusterState(make_config(tmp_path))

    for index in range(5):
        state.record_failure("pc2", f"failure {index}")

    assert state.get_node("pc2").state == NodeState.COOLDOWN


def test_job_deduplication(tmp_path):
    state = ClusterState(make_config(tmp_path))
    job_id = uuid4()
    job = JobCreate(job_id=job_id, type=JobType.RUN_SCRIPT, target_node="pc2")

    first, created = state.create_job(job)
    second, duplicate_created = state.create_job(job)

    assert created
    assert first.job_id == job_id
    assert not duplicate_created
    assert second.status == JobStatus.DUPLICATE


def test_command_rate_limiting(tmp_path):
    config = make_config(tmp_path)
    state = ClusterState(config)
    router = JobRouter(config, state)
    state.record_heartbeat(HeartbeatMessage(node_id="pc2"))
    router.submit(JobCreate(type=JobType.RUN_SCRIPT, target_node="pc2"))
    router.submit(JobCreate(type=JobType.RUN_SCRIPT, target_node="pc2"))

    first = state.next_command_for_node("pc2")
    second = state.next_command_for_node("pc2")

    assert first is not None
    assert second is None


def test_unknown_node_refuses_job(tmp_path):
    config = make_config(tmp_path)
    state = ClusterState(config)
    router = JobRouter(config, state)

    record = router.submit(JobCreate(type=JobType.RUN_SCRIPT, target_node="pc2"))

    assert record.status == JobStatus.COOLDOWN
    assert "UNKNOWN" in (record.last_error or "")


def test_unstable_node_refuses_job(tmp_path):
    config = make_config(tmp_path)
    state = ClusterState(config)
    router = JobRouter(config, state)
    old = utcnow() - timedelta(seconds=31)
    state.record_heartbeat(HeartbeatMessage(node_id="pc2", timestamp=old))
    state._conn.execute("UPDATE nodes SET last_heartbeat_at = ? WHERE node_id = ?", (old.isoformat(), "pc2"))
    state.evaluate_timeouts(utcnow())

    record = router.submit(JobCreate(type=JobType.RUN_SCRIPT, target_node="pc2"))

    assert record.status == JobStatus.COOLDOWN
    assert "UNSTABLE" in (record.last_error or "")
