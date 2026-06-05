from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import WebSocketDisconnect

from control_plane.ws import jobs as jobs_ws_module


class _IdleState:
    def next_command_for_node(self, node_id: str):
        return None


class _DummyWebSocket:
    def __init__(self) -> None:
        self.accepted = False
        self.sent: list[dict[str, str]] = []
        self.receive_called = False
        self.app = SimpleNamespace(state=SimpleNamespace(cluster_state=_IdleState()))

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, payload: dict[str, str]) -> None:
        self.sent.append(payload)

    async def receive_json(self) -> dict[str, str]:
        self.receive_called = True
        return {}


@pytest.mark.asyncio
async def test_jobs_ws_stays_quiet_when_no_jobs(monkeypatch):
    websocket = _DummyWebSocket()

    async def stop_loop(_: float) -> None:
        raise WebSocketDisconnect(code=1000)

    monkeypatch.setattr(jobs_ws_module.asyncio, "sleep", stop_loop)

    await jobs_ws_module.jobs_ws(websocket, "pc2")

    assert websocket.accepted
    assert websocket.sent == []
    assert not websocket.receive_called
