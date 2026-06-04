from __future__ import annotations

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from shared.schemas import HeartbeatMessage

router = APIRouter()


@router.websocket("/ws/heartbeat")
async def heartbeat_ws(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            payload = await websocket.receive_json()
            try:
                message = HeartbeatMessage.model_validate(payload)
            except ValidationError as exc:
                await websocket.send_json({"ok": False, "error": exc.errors()})
                continue
            snapshot = websocket.app.state.cluster_state.record_heartbeat(message)
            websocket.app.state.scheduler.on_heartbeat_event(message.node_id)
            await websocket.send_json({"ok": True, "node": snapshot.model_dump(mode="json")})
    except WebSocketDisconnect:
        return

