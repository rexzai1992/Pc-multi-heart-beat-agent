from __future__ import annotations

from collections import defaultdict, deque

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()
LOG_BUFFERS: dict[str, deque[str]] = defaultdict(lambda: deque(maxlen=300))


@router.websocket("/ws/logs/{node_id}")
async def logs_ws(websocket: WebSocket, node_id: str):
    await websocket.accept()
    try:
        while True:
            message = await websocket.receive_json()
            line = str(message.get("line", ""))
            if line:
                LOG_BUFFERS[node_id].append(line)
            await websocket.send_json({"ok": True, "buffered": len(LOG_BUFFERS[node_id])})
    except WebSocketDisconnect:
        return

