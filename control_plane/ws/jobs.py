from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from shared.schemas import JobResult

router = APIRouter()


@router.websocket("/ws/jobs/{node_id}")
async def jobs_ws(websocket: WebSocket, node_id: str):
    await websocket.accept()
    state = websocket.app.state.cluster_state
    try:
        while True:
            command = state.next_command_for_node(node_id)
            if command:
                await websocket.send_json(command.model_dump(mode="json"))
                raw = await websocket.receive_json()
                try:
                    result = JobResult.model_validate(raw)
                except ValidationError:
                    state.record_failure(node_id, "invalid job result")
                    continue
                if result.status.value == "FAILED":
                    state.fail_job_or_retry(result.job_id, result.error or "job failed")
                    state.record_failure(node_id, result.error or "job failed")
                else:
                    state.complete_job(result)
            else:
                await websocket.send_json({"type": "idle"})
                await asyncio.sleep(1)
    except WebSocketDisconnect:
        return

