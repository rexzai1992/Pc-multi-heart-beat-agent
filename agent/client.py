from __future__ import annotations

import asyncio

import uvicorn
import websockets
from pydantic import ValidationError

from agent.executor import JobExecutor
from agent.metrics import collect_metrics
from agent.status_server import create_status_app
from shared.config import AppConfig
from shared.constants import NodeState
from shared.rules import is_off_hours, local_now
from shared.schemas import Command, HeartbeatMessage


class WorkerAgent:
    def __init__(self, config: AppConfig, node_id: str):
        if node_id not in config.nodes:
            raise ValueError(f"unknown node_id {node_id}")
        self.config = config
        self.node_id = node_id
        self.node_config = config.nodes[node_id]
        self.executor = JobExecutor(node_id)
        self.base_ws_url = f"ws://{config.cluster.control_plane_host}:{config.cluster.control_plane_port}"
        if config.cluster.control_plane_host == "0.0.0.0":
            self.base_ws_url = f"ws://127.0.0.1:{config.cluster.control_plane_port}"
        print(f"[{self.node_id}] control plane websocket base: {self.base_ws_url}")

    async def run_forever(self) -> None:
        tasks = [self._heartbeat_loop(), self._jobs_loop()]
        if self.node_config.agent_http_enabled:
            tasks.append(self._status_server_loop())
        await asyncio.gather(*tasks)

    async def _status_server_loop(self) -> None:
        app = create_status_app(self.config, self.node_id)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="0.0.0.0",
                port=self.node_config.agent_http_port,
                log_level="warning",
            )
        )
        print(f"[{self.node_id}] status server on 0.0.0.0:{self.node_config.agent_http_port}")
        await server.serve()

    async def _heartbeat_loop(self) -> None:
        async for _ in self._with_backoff():
            try:
                print(f"[{self.node_id}] connecting heartbeat websocket")
                async with websockets.connect(f"{self.base_ws_url}/ws/heartbeat") as websocket:
                    print(f"[{self.node_id}] heartbeat connected")
                    while True:
                        state = NodeState.DISABLED if is_off_hours(self.node_config, local_now(self.config.cluster.timezone)) else NodeState.HEALTHY
                        message = HeartbeatMessage(
                            node_id=self.node_id,
                            state=state,
                            metrics=collect_metrics(),
                        )
                        await websocket.send(message.model_dump_json())
                        await websocket.recv()
                        await asyncio.sleep(self.config.safety.heartbeat_interval_seconds)
            except Exception as exc:
                print(f"[{self.node_id}] heartbeat reconnect: {exc}")
                continue

    async def _jobs_loop(self) -> None:
        async for _ in self._with_backoff():
            try:
                print(f"[{self.node_id}] connecting jobs websocket")
                async with websockets.connect(f"{self.base_ws_url}/ws/jobs/{self.node_id}") as websocket:
                    print(f"[{self.node_id}] jobs connected")
                    while True:
                        raw = await websocket.recv()
                        try:
                            command = Command.model_validate_json(raw)
                        except ValidationError:
                            await asyncio.sleep(1)
                            continue
                        result = await self.executor.execute(command)
                        if result:
                            await websocket.send(result.model_dump_json())
            except Exception as exc:
                print(f"[{self.node_id}] jobs reconnect: {exc}")
                continue

    async def _with_backoff(self):
        backoff = self.config.safety.reconnect_backoff_seconds
        index = 0
        while True:
            yield
            await asyncio.sleep(backoff[min(index, len(backoff) - 1)])
            index += 1
