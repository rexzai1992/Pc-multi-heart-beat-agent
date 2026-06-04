from __future__ import annotations

from shared.config import AppConfig
from shared.constants import JobStatus
from shared.rules import is_off_hours, local_now
from shared.schemas import JobCreate, JobRecord

from control_plane.state.cluster_state import ClusterState, utcnow


class JobRouter:
    def __init__(self, config: AppConfig, state: ClusterState):
        self.config = config
        self.state = state

    def submit(self, job: JobCreate) -> JobRecord:
        node_cfg = self.config.nodes[job.target_node]
        if not node_cfg.allow_jobs:
            record, _ = self.state.create_job(job)
            return self.state.set_job_status(record.job_id, JobStatus.FAILED, "target does not allow jobs")
        if is_off_hours(node_cfg, local_now(self.config.cluster.timezone)):
            record, _ = self.state.create_job(job)
            return self.state.set_job_status(record.job_id, JobStatus.COOLDOWN, "target is in hard off-hours")
        assignable, reason = self.state.assignable(job.target_node)
        record, created = self.state.create_job(job)
        if not created:
            return record
        if not assignable:
            return self.state.set_job_status(record.job_id, JobStatus.COOLDOWN, reason)
        self.state.queue_command(command=record_to_command(record))
        return self.state.set_job_status(record.job_id, JobStatus.QUEUED)


def record_to_command(record: JobRecord):
    from shared.schemas import Command

    return Command(
        node_id=record.target_node,
        type="run_job",
        payload={
            "job_id": str(record.job_id),
            "type": record.type.value,
            "payload": record.payload,
        },
    )
