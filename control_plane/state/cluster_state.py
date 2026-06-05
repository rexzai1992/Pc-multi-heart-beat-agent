from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from shared.config import AppConfig
from shared.constants import CommandStatus, JobStatus, NodeState
from shared.rules import state_from_metrics
from shared.schemas import Command, HeartbeatMessage, JobCreate, JobRecord, JobResult, Metrics, NodeSnapshot


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


class ClusterState:
    def __init__(self, config: AppConfig):
        self.config = config
        self.db_path = Path(config.cluster.database_path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_db()
        self._seed_nodes()

    def _init_db(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS nodes (
                    node_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    role TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    last_heartbeat_at TEXT,
                    unstable_since TEXT,
                    cooldown_until TEXT,
                    metrics_json TEXT NOT NULL DEFAULT '{}',
                    disabled_reason TEXT
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    target_node TEXT NOT NULL,
                    fallback_node TEXT,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_error TEXT
                );
                CREATE TABLE IF NOT EXISTS commands (
                    command_id TEXT PRIMARY KEY,
                    node_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    sent_at TEXT
                );
                CREATE TABLE IF NOT EXISTS restart_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    node_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    success INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS failure_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    node_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    reason TEXT NOT NULL
                );
                """
            )

    def _seed_nodes(self) -> None:
        now = utcnow().isoformat()
        with self._conn:
            for node_id, node in self.config.nodes.items():
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO nodes
                    (node_id, state, role, display_name, metrics_json)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (node_id, self._initial_state_for_role(node.role).value, node.role, node.display_name, "{}"),
                )
                self._conn.execute(
                    "UPDATE nodes SET role = ?, display_name = ? WHERE node_id = ?",
                    (node.role, node.display_name, node_id),
                )
                if node.role != "control_plane":
                    self._conn.execute(
                        """
                        UPDATE nodes
                        SET state = ?
                        WHERE node_id = ? AND last_heartbeat_at IS NULL AND state = ?
                        """,
                        (NodeState.UNKNOWN.value, node_id, NodeState.HEALTHY.value),
                    )
        self.evaluate_timeouts(now=dt(now) or utcnow())

    def _initial_state_for_role(self, role: str) -> NodeState:
        if role == "control_plane":
            return NodeState.HEALTHY
        return NodeState.UNKNOWN

    def record_heartbeat(self, message: HeartbeatMessage) -> NodeSnapshot:
        node_cfg = self.config.nodes[message.node_id]
        desired = state_from_metrics(message.metrics, self.config.safety)
        now = utcnow()
        with self._lock, self._conn:
            current = self._node_row(message.node_id)
            state = NodeState(current["state"])
            if state not in {NodeState.COOLDOWN, NodeState.DISABLED}:
                state = desired
            self._conn.execute(
                """
                UPDATE nodes
                SET state = ?, role = ?, display_name = ?, last_heartbeat_at = ?,
                    unstable_since = CASE WHEN ? = ? THEN COALESCE(unstable_since, ?) ELSE NULL END,
                    metrics_json = ?
                WHERE node_id = ?
                """,
                (
                    state.value,
                    node_cfg.role,
                    node_cfg.display_name,
                    iso(now),
                    state.value,
                    NodeState.UNSTABLE.value,
                    iso(now),
                    message.metrics.model_dump_json(),
                    message.node_id,
                ),
            )
        return self.get_node(message.node_id)

    def evaluate_timeouts(self, now: datetime | None = None) -> list[NodeSnapshot]:
        now = now or utcnow()
        safety = self.config.safety
        changed: list[NodeSnapshot] = []
        with self._lock, self._conn:
            for row in self._conn.execute("SELECT * FROM nodes").fetchall():
                state = NodeState(row["state"])
                if state in {NodeState.COOLDOWN, NodeState.DISABLED}:
                    cooldown_until = dt(row["cooldown_until"])
                    if state == NodeState.COOLDOWN and cooldown_until and cooldown_until <= now:
                        self._conn.execute(
                            "UPDATE nodes SET state = ?, cooldown_until = NULL, unstable_since = NULL WHERE node_id = ?",
                            (NodeState.UNSTABLE.value, row["node_id"]),
                        )
                        changed.append(self.get_node(row["node_id"]))
                    continue
                last = dt(row["last_heartbeat_at"])
                if not last:
                    if state == NodeState.HEALTHY and row["role"] != "control_plane":
                        self._conn.execute(
                            "UPDATE nodes SET state = ? WHERE node_id = ?",
                            (NodeState.UNKNOWN.value, row["node_id"]),
                        )
                        changed.append(self.get_node(row["node_id"]))
                    continue
                if last and now - last > timedelta(seconds=safety.heartbeat_unstable_after_seconds):
                    unstable_since = dt(row["unstable_since"]) or now
                    self._conn.execute(
                        "UPDATE nodes SET state = ?, unstable_since = ? WHERE node_id = ?",
                        (NodeState.UNSTABLE.value, iso(unstable_since), row["node_id"]),
                    )
                    changed.append(self.get_node(row["node_id"]))
        return changed

    def create_job(self, job: JobCreate) -> tuple[JobRecord, bool]:
        now = utcnow()
        with self._lock, self._conn:
            existing = self._conn.execute("SELECT * FROM jobs WHERE job_id = ?", (str(job.job_id),)).fetchone()
            if existing:
                record = self._job_from_row(existing)
                record.status = JobStatus.DUPLICATE
                return record, False
            record = JobRecord(**job.model_dump(), status=JobStatus.PENDING, created_at=now, updated_at=now)
            self._conn.execute(
                """
                INSERT INTO jobs
                (job_id, type, target_node, fallback_node, payload_json, status, attempts, created_at, updated_at, last_error)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(record.job_id),
                    record.type.value,
                    record.target_node,
                    record.fallback_node,
                    json.dumps(record.payload),
                    record.status.value,
                    record.attempts,
                    iso(record.created_at),
                    iso(record.updated_at),
                    record.last_error,
                ),
            )
            return record, True

    def queue_command(self, command: Command) -> Command:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO commands (command_id, node_id, type, payload_json, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(command.command_id),
                    command.node_id,
                    command.type,
                    json.dumps(command.payload),
                    command.status.value,
                    iso(command.created_at),
                ),
            )
        return command

    def next_command_for_node(self, node_id: str) -> Command | None:
        safety = self.config.safety
        now = utcnow()
        with self._lock, self._conn:
            last_sent = self._conn.execute(
                "SELECT sent_at FROM commands WHERE node_id = ? AND sent_at IS NOT NULL ORDER BY sent_at DESC LIMIT 1",
                (node_id,),
            ).fetchone()
            if last_sent and dt(last_sent["sent_at"]) and now - dt(last_sent["sent_at"]) < timedelta(seconds=safety.command_rate_limit_seconds):
                return None
            row = self._conn.execute(
                """
                SELECT * FROM commands
                WHERE node_id = ? AND status = ?
                ORDER BY created_at ASC LIMIT 1
                """,
                (node_id, CommandStatus.QUEUED.value),
            ).fetchone()
            if not row:
                return None
            self._conn.execute(
                "UPDATE commands SET status = ?, sent_at = ? WHERE command_id = ?",
                (CommandStatus.SENT.value, iso(now), row["command_id"]),
            )
            if row["type"] == "run_job":
                payload = json.loads(row["payload_json"])
                job_id = payload.get("job_id")
                if job_id:
                    self._conn.execute(
                        "UPDATE jobs SET status = ?, attempts = attempts + 1, updated_at = ? WHERE job_id = ?",
                        (JobStatus.RUNNING.value, iso(now), job_id),
                    )
            return self._command_from_row(row, status=CommandStatus.SENT)

    def mark_job_running(self, job_id: UUID) -> JobRecord:
        return self._update_job(job_id, status=JobStatus.RUNNING, attempts_delta=1)

    def complete_job(self, result: JobResult) -> JobRecord:
        return self._update_job(result.job_id, status=result.status, last_error=result.error)

    def set_job_status(self, job_id: UUID, status: JobStatus, error: str | None = None) -> JobRecord:
        return self._update_job(job_id, status=status, last_error=error)

    def fail_job_or_retry(self, job_id: UUID, error: str) -> JobRecord:
        job = self.get_job(job_id)
        if job.attempts <= self.config.safety.job_retry_limit:
            return self._update_job(job_id, status=JobStatus.PENDING, last_error=error)
        if job.fallback_node and job.target_node != job.fallback_node:
            return self._retarget_job(job_id, job.fallback_node, error)
        return self._update_job(job_id, status=JobStatus.FAILED, last_error=error)

    def request_restart(self, node_id: str, override: bool = False, reason: str = "manual") -> tuple[bool, str, Command | None]:
        now = utcnow()
        with self._lock, self._conn:
            node = self.get_node(node_id)
            if node.state == NodeState.DISABLED:
                return False, "node is disabled", None
            if node.state == NodeState.COOLDOWN and not override:
                return False, "node is in cooldown", None
            if not override:
                unstable_since = node.unstable_since
                if reason != "manual" and (not unstable_since or now - unstable_since < timedelta(seconds=self.config.safety.restart_after_continuous_failure_seconds)):
                    return False, "continuous failure duration too short", None
                restarts = self._restart_count(node_id, now)
                if restarts >= self.config.safety.max_restarts_per_window:
                    return False, "restart rate limit reached", None
            command = Command(node_id=node_id, type="restart_service", payload={"reason": reason, "override": override})
            self.queue_command(command)
            self._conn.execute(
                "INSERT INTO restart_events (node_id, created_at, success) VALUES (?, ?, ?)",
                (node_id, iso(now), 1),
            )
            return True, "restart queued", command

    def record_failure(self, node_id: str, reason: str) -> NodeSnapshot:
        now = utcnow()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO failure_events (node_id, created_at, reason) VALUES (?, ?, ?)",
                (node_id, iso(now), reason),
            )
            restart_failures = self._conn.execute(
                """
                SELECT COUNT(*) AS count FROM restart_events
                WHERE node_id = ? AND success = 0
                """,
                (node_id,),
            ).fetchone()["count"]
            failures = self._failure_count(node_id, now)
            if (
                restart_failures >= self.config.safety.max_failed_restarts_before_cooldown
                or failures >= self.config.safety.max_failures_before_cooldown
            ):
                self._enter_cooldown(node_id, now)
        return self.get_node(node_id)

    def override_cooldown(self, node_id: str) -> NodeSnapshot:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE nodes SET state = ?, cooldown_until = NULL, unstable_since = NULL WHERE node_id = ?",
                (NodeState.UNSTABLE.value, node_id),
            )
        return self.get_node(node_id)

    def jobs_for_node(self, node_id: str) -> list[JobRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM jobs WHERE target_node = ? AND status = ? ORDER BY created_at ASC",
                (node_id, JobStatus.PENDING.value),
            ).fetchall()
            return [self._job_from_row(row) for row in rows]

    def list_nodes(self) -> list[NodeSnapshot]:
        self.evaluate_timeouts()
        with self._lock:
            return [self._node_from_row(row) for row in self._conn.execute("SELECT * FROM nodes ORDER BY node_id").fetchall()]

    def list_jobs(self) -> list[JobRecord]:
        with self._lock:
            return [self._job_from_row(row) for row in self._conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()]

    def get_node(self, node_id: str) -> NodeSnapshot:
        return self._node_from_row(self._node_row(node_id))

    def get_job(self, job_id: UUID) -> JobRecord:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE job_id = ?", (str(job_id),)).fetchone()
            if not row:
                raise KeyError(f"unknown job_id {job_id}")
            return self._job_from_row(row)

    def assignable(self, node_id: str) -> tuple[bool, str]:
        self.evaluate_timeouts()
        node = self.get_node(node_id)
        if node.state in {NodeState.UNKNOWN, NodeState.UNSTABLE, NodeState.COOLDOWN, NodeState.DISABLED}:
            return False, f"node state is {node.state}"
        if node.state == NodeState.DEGRADED:
            return False, "node is degraded"
        return True, "ok"

    def _update_job(
        self,
        job_id: UUID,
        status: JobStatus,
        attempts_delta: int = 0,
        last_error: str | None = None,
    ) -> JobRecord:
        now = utcnow()
        with self._lock, self._conn:
            self._conn.execute(
                """
                UPDATE jobs
                SET status = ?, attempts = attempts + ?, updated_at = ?, last_error = COALESCE(?, last_error)
                WHERE job_id = ?
                """,
                (status.value, attempts_delta, iso(now), last_error, str(job_id)),
            )
        return self.get_job(job_id)

    def _retarget_job(self, job_id: UUID, fallback_node: str, error: str) -> JobRecord:
        now = utcnow()
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE jobs SET target_node = ?, status = ?, updated_at = ?, last_error = ? WHERE job_id = ?",
                (fallback_node, JobStatus.PENDING.value, iso(now), error, str(job_id)),
            )
        return self.get_job(job_id)

    def _enter_cooldown(self, node_id: str, now: datetime) -> None:
        cooldown_until = now + timedelta(seconds=self.config.safety.cooldown_seconds)
        self._conn.execute(
            "UPDATE nodes SET state = ?, cooldown_until = ? WHERE node_id = ?",
            (NodeState.COOLDOWN.value, iso(cooldown_until), node_id),
        )

    def _restart_count(self, node_id: str, now: datetime) -> int:
        since = now - timedelta(seconds=self.config.safety.restart_window_seconds)
        return self._conn.execute(
            "SELECT COUNT(*) AS count FROM restart_events WHERE node_id = ? AND created_at >= ?",
            (node_id, iso(since)),
        ).fetchone()["count"]

    def _failure_count(self, node_id: str, now: datetime) -> int:
        since = now - timedelta(seconds=self.config.safety.failure_window_seconds)
        return self._conn.execute(
            "SELECT COUNT(*) AS count FROM failure_events WHERE node_id = ? AND created_at >= ?",
            (node_id, iso(since)),
        ).fetchone()["count"]

    def _node_row(self, node_id: str) -> sqlite3.Row:
        row = self._conn.execute("SELECT * FROM nodes WHERE node_id = ?", (node_id,)).fetchone()
        if not row:
            raise KeyError(f"unknown node_id {node_id}")
        return row

    def _node_from_row(self, row: sqlite3.Row) -> NodeSnapshot:
        now = utcnow()
        return NodeSnapshot(
            node_id=row["node_id"],
            state=NodeState(row["state"]),
            role=row["role"],
            display_name=row["display_name"],
            last_heartbeat_at=dt(row["last_heartbeat_at"]),
            unstable_since=dt(row["unstable_since"]),
            cooldown_until=dt(row["cooldown_until"]),
            failures_in_window=self._failure_count(row["node_id"], now),
            restarts_in_window=self._restart_count(row["node_id"], now),
            metrics=Metrics.model_validate_json(row["metrics_json"] or "{}"),
        )

    def _job_from_row(self, row: sqlite3.Row) -> JobRecord:
        return JobRecord(
            job_id=UUID(row["job_id"]),
            type=row["type"],
            target_node=row["target_node"],
            fallback_node=row["fallback_node"],
            payload=json.loads(row["payload_json"]),
            status=JobStatus(row["status"]),
            attempts=row["attempts"],
            created_at=dt(row["created_at"]) or utcnow(),
            updated_at=dt(row["updated_at"]) or utcnow(),
            last_error=row["last_error"],
        )

    def _command_from_row(self, row: sqlite3.Row, status: CommandStatus | None = None) -> Command:
        return Command(
            command_id=UUID(row["command_id"]),
            node_id=row["node_id"],
            type=row["type"],
            payload=json.loads(row["payload_json"]),
            status=status or CommandStatus(row["status"]),
            created_at=dt(row["created_at"]) or utcnow(),
        )
