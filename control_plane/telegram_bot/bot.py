from __future__ import annotations

import asyncio
import os
from contextlib import suppress
from typing import Any

import httpx

from control_plane.router.job_router import JobRouter
from control_plane.state.cluster_state import ClusterState
from shared.config import AppConfig
from shared.constants import JobType
from shared.schemas import JobCreate


def telegram_token(config: AppConfig) -> str | None:
    return config.telegram.bot_token or os.getenv(config.telegram.bot_token_env)


def telegram_enabled(config: AppConfig) -> bool:
    return config.telegram.enabled and bool(telegram_token(config))


class TelegramBotService:
    def __init__(self, config: AppConfig, state: ClusterState, job_router: JobRouter):
        self.config = config
        self.state = state
        self.job_router = job_router
        self.token = telegram_token(config)
        self.offset = 0
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()

    def start(self) -> None:
        if not telegram_enabled(self.config):
            return
        if self.config.telegram.delivery_mode != "polling":
            print(f"[telegram] webhook mode enabled: {self.config.telegram.webhook_url}")
            return
        if self._task and not self._task.done():
            return
        self._task = asyncio.create_task(self._poll_loop())

    async def process_webhook_update(self, update: dict[str, Any]) -> None:
        self.token = telegram_token(self.config)
        if not telegram_enabled(self.config):
            raise RuntimeError("Telegram is not enabled or token is missing")
        assert self.token
        base_url = f"https://api.telegram.org/bot{self.token}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            await self._handle_update(client, base_url, update)

    async def set_webhook(self, drop_pending_updates: bool = False) -> dict[str, Any]:
        self.token = telegram_token(self.config)
        if not self.token:
            raise RuntimeError("Telegram token is missing")
        payload: dict[str, Any] = {
            "url": self.config.telegram.webhook_url,
            "drop_pending_updates": drop_pending_updates,
            "allowed_updates": ["message", "callback_query"],
        }
        if self.config.telegram.webhook_secret:
            payload["secret_token"] = self.config.telegram.webhook_secret
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await self._api(client, f"https://api.telegram.org/bot{self.token}", "setWebhook", payload)

    async def get_webhook_info(self) -> dict[str, Any]:
        self.token = telegram_token(self.config)
        if not self.token:
            raise RuntimeError("Telegram token is missing")
        async with httpx.AsyncClient(timeout=10.0) as client:
            return await self._api(client, f"https://api.telegram.org/bot{self.token}", "getWebhookInfo", {})

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task

    async def _poll_loop(self) -> None:
        assert self.token
        base_url = f"https://api.telegram.org/bot{self.token}"
        async with httpx.AsyncClient(timeout=35.0) as client:
            await self._api(client, base_url, "deleteWebhook", {"drop_pending_updates": False})
            while not self._stop.is_set():
                try:
                    response = await self._api(
                        client,
                        base_url,
                        "getUpdates",
                        {"timeout": 25, "offset": self.offset, "allowed_updates": ["message", "callback_query"]},
                    )
                    for update in response.get("result", []):
                        self.offset = max(self.offset, int(update["update_id"]) + 1)
                        await self._handle_update(client, base_url, update)
                except Exception as exc:
                    print(f"[telegram] polling error: {exc}")
                    await asyncio.sleep(5)

    async def _handle_update(self, client: httpx.AsyncClient, base_url: str, update: dict[str, Any]) -> None:
        if "message" in update:
            await self._handle_message(client, base_url, update["message"])
        elif "callback_query" in update:
            await self._handle_callback(client, base_url, update["callback_query"])

    async def _handle_message(self, client: httpx.AsyncClient, base_url: str, message: dict[str, Any]) -> None:
        chat_id = message["chat"]["id"]
        user_id = message.get("from", {}).get("id")
        text = (message.get("text") or "").strip().lower()
        if not self._allowed(user_id):
            await self._send_message(
                client,
                base_url,
                chat_id,
                f"Unauthorized.\nYour Telegram user ID is: {user_id}\nAdd this ID in /setup > Allowed User IDs.",
            )
            return
        if text in {"/start", "/menu", "menu"}:
            await self._send_menu(client, base_url, chat_id)
        elif text == "/status":
            await self._send_message(client, base_url, chat_id, self._status_text())
        elif text == "/nodes":
            await self._send_message(client, base_url, chat_id, self._nodes_text())
        elif text == "/jobs":
            await self._send_message(client, base_url, chat_id, self._jobs_text())
        else:
            await self._send_menu(client, base_url, chat_id, "Choose a cluster action:")

    async def _handle_callback(self, client: httpx.AsyncClient, base_url: str, callback: dict[str, Any]) -> None:
        query_id = callback["id"]
        chat_id = callback["message"]["chat"]["id"]
        user_id = callback.get("from", {}).get("id")
        action = callback.get("data", "")
        await self._api(client, base_url, "answerCallbackQuery", {"callback_query_id": query_id})
        if not self._allowed(user_id):
            await self._send_message(client, base_url, chat_id, f"Unauthorized. Your Telegram user ID is: {user_id}")
            return

        if action == "menu":
            await self._send_menu(client, base_url, chat_id)
        elif action == "status":
            await self._send_message(client, base_url, chat_id, self._status_text())
        elif action == "nodes":
            await self._send_message(client, base_url, chat_id, self._nodes_text())
        elif action == "jobs":
            await self._send_message(client, base_url, chat_id, self._jobs_text())
        elif action == "heartbeat":
            await self._send_message(client, base_url, chat_id, self._heartbeat_text())
        elif action.startswith("restart:"):
            node_id = action.split(":", 1)[1]
            ok, message, _ = self.state.request_restart(node_id, override=False, reason="telegram")
            await self._send_message(client, base_url, chat_id, f"Restart {node_id}: {message if ok else 'blocked - ' + message}")
        elif action.startswith("run_test:"):
            node_id = action.split(":", 1)[1]
            job = JobCreate(type=JobType.RUN_SCRIPT, target_node=node_id, payload={"command": "python --version"})
            record = self.job_router.submit(job)
            await self._send_message(client, base_url, chat_id, f"Test job queued for {node_id}\n{record.job_id}\nStatus: {record.status}")
        else:
            await self._send_menu(client, base_url, chat_id)

    def _allowed(self, user_id: int | None) -> bool:
        return bool(user_id) and user_id in set(self.config.telegram.allowed_user_ids)

    async def _send_menu(self, client: httpx.AsyncClient, base_url: str, chat_id: int, text: str = "PC cluster menu:") -> None:
        await self._send_message(
            client,
            base_url,
            chat_id,
            text,
            reply_markup={
                "inline_keyboard": [
                    [
                        {"text": "Status", "callback_data": "status"},
                        {"text": "Heartbeats", "callback_data": "heartbeat"},
                    ],
                    [
                        {"text": "Nodes", "callback_data": "nodes"},
                        {"text": "Jobs", "callback_data": "jobs"},
                    ],
                    [
                        {"text": "Restart PC2", "callback_data": "restart:pc2"},
                        {"text": "Restart PC3", "callback_data": "restart:pc3"},
                    ],
                    [
                        {"text": "Run PC2 Test", "callback_data": "run_test:pc2"},
                        {"text": "Run PC3 Test", "callback_data": "run_test:pc3"},
                    ],
                    [{"text": "Refresh Menu", "callback_data": "menu"}],
                ]
            },
        )

    async def _send_message(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text[:3900]}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        await self._api(client, base_url, "sendMessage", payload)

    async def _api(self, client: httpx.AsyncClient, base_url: str, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        response = await client.post(f"{base_url}/{method}", json=payload)
        data = response.json()
        if not data.get("ok"):
            raise RuntimeError(f"Telegram {method} failed: {data}")
        return data

    def _status_text(self) -> str:
        nodes = self.state.list_nodes()
        return "Cluster status\n" + "\n".join(f"{node.node_id}: {node.state}" for node in nodes)

    def _nodes_text(self) -> str:
        lines = []
        for node in self.state.list_nodes():
            heartbeat = node.last_heartbeat_at.isoformat(timespec="seconds") if node.last_heartbeat_at else "never"
            gpu = node.metrics.gpu_percent if node.metrics.gpu_percent is not None else "n/a"
            lines.append(f"{node.node_id} | {node.state} | heartbeat: {heartbeat} | gpu: {gpu}")
        return "Nodes\n" + "\n".join(lines)

    def _jobs_text(self) -> str:
        jobs = self.state.list_jobs()[:10]
        if not jobs:
            return "No jobs."
        return "Latest jobs\n" + "\n".join(f"{job.job_id} | {job.status} | {job.target_node} | attempts {job.attempts}" for job in jobs)

    def _heartbeat_text(self) -> str:
        lines = []
        for node in self.state.list_nodes():
            if not node.last_heartbeat_at:
                age = "never"
            else:
                from control_plane.state.cluster_state import utcnow

                age = f"{round((utcnow() - node.last_heartbeat_at).total_seconds(), 1)}s ago"
            lines.append(f"{node.node_id}: {node.state}, heartbeat {age}")
        return "Heartbeats\n" + "\n".join(lines)
