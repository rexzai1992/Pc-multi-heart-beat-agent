from __future__ import annotations

import asyncio
import subprocess
from uuid import UUID

from shared.constants import JobStatus
from shared.schemas import Command, JobResult


class JobExecutor:
    def __init__(self, node_id: str):
        self.node_id = node_id
        self._executed_job_ids: set[str] = set()
        self._lock = asyncio.Lock()

    async def execute(self, command: Command) -> JobResult | None:
        if command.type == "idle":
            return None
        if command.type == "restart_service":
            return await self._restart_placeholder(command)
        if command.type != "run_job":
            return None
        job_id = str(command.payload["job_id"])
        async with self._lock:
            if job_id in self._executed_job_ids:
                return JobResult(
                    job_id=UUID(job_id),
                    node_id=self.node_id,
                    status=JobStatus.SUCCESS,
                    error=None,
                )
            self._executed_job_ids.add(job_id)
            return await self._run_job(command)

    async def _run_job(self, command: Command) -> JobResult:
        job_id = UUID(command.payload["job_id"])
        payload = command.payload.get("payload", {})
        command_line = payload.get("command")
        if not command_line:
            return JobResult(job_id=job_id, node_id=self.node_id, status=JobStatus.SUCCESS)
        try:
            proc = await asyncio.create_subprocess_shell(
                command_line,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=float(payload.get("timeout_seconds", 300)))
        except Exception as exc:
            return JobResult(job_id=job_id, node_id=self.node_id, status=JobStatus.FAILED, error=str(exc))
        if proc.returncode != 0:
            return JobResult(
                job_id=job_id,
                node_id=self.node_id,
                status=JobStatus.FAILED,
                error=stderr.decode(errors="replace")[-1000:],
            )
        return JobResult(job_id=job_id, node_id=self.node_id, status=JobStatus.SUCCESS)

    async def _restart_placeholder(self, command: Command) -> JobResult | None:
        return None

