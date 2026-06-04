from __future__ import annotations

import os
import socket
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from shared.config import AppConfig, write_config
from control_plane.telegram_bot.bot import TelegramBotService

router = APIRouter()


class TelegramTestRequest(BaseModel):
    send_test_message: bool = False
    chat_id: str | None = None
    text: str = "PC cluster Telegram test OK"


class ConfigPayload(BaseModel):
    config: AppConfig


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


@router.get("/setup", response_class=HTMLResponse)
def setup_page() -> str:
    return SETUP_HTML


@router.get("/api/setup/config")
def get_setup_config(request: Request) -> dict[str, Any]:
    config: AppConfig = request.app.state.config
    payload = config.model_dump(mode="json")
    payload["telegram"]["bot_token_configured"] = bool(_telegram_token(config))
    if payload["telegram"].get("bot_token"):
        payload["telegram"]["bot_token"] = ""
    return {"config": payload}


@router.post("/api/setup/config")
def save_setup_config(request: Request, body: ConfigPayload) -> dict[str, Any]:
    config = body.config
    current: AppConfig = request.app.state.config
    if not config.telegram.bot_token:
        config.telegram.bot_token = current.telegram.bot_token
    if not config.telegram.webhook_secret:
        config.telegram.webhook_secret = current.telegram.webhook_secret
    write_config(config)
    request.app.state.config = config
    request.app.state.cluster_state.config = config
    request.app.state.cluster_state._seed_nodes()
    request.app.state.scheduler.config = config
    request.app.state.job_router.config = config
    request.app.state.telegram_bot.config = config
    return {"ok": True, "message": "config.yaml saved"}


@router.post("/api/setup/test/node/{node_id}")
async def test_node(request: Request, node_id: str) -> dict[str, Any]:
    config: AppConfig = request.app.state.config
    if node_id not in config.nodes:
        raise HTTPException(status_code=404, detail="Unknown node")
    node_cfg = config.nodes[node_id]
    snapshot = request.app.state.cluster_state.get_node(node_id)
    now = _utcnow()
    heartbeat_age = None
    heartbeat_recent = False
    if snapshot.last_heartbeat_at:
        heartbeat_age = round((now - snapshot.last_heartbeat_at).total_seconds(), 2)
        heartbeat_recent = heartbeat_age <= config.safety.heartbeat_unstable_after_seconds

    tcp = _tcp_check(node_cfg.address, node_cfg.agent_http_port, timeout=2.0) if node_cfg.agent_http_enabled else None
    http_status: dict[str, Any] | None = None
    if node_cfg.agent_http_enabled:
        http_status = await _agent_http_check(node_cfg.address, node_cfg.agent_http_port)
    return {
        "node_id": node_id,
        "state": snapshot.state,
        "heartbeat_recent": heartbeat_recent,
        "heartbeat_age_seconds": heartbeat_age,
        "tcp": tcp,
        "http_status": http_status,
    }


@router.post("/api/setup/test/telegram")
async def test_telegram(request: Request, body: TelegramTestRequest) -> dict[str, Any]:
    config: AppConfig = request.app.state.config
    token = _telegram_token(config)
    if not token:
        raise HTTPException(status_code=400, detail="Telegram token is not configured")
    async with httpx.AsyncClient(timeout=8.0) as client:
        get_me = await client.get(f"https://api.telegram.org/bot{token}/getMe")
        data = get_me.json()
        if not data.get("ok"):
            raise HTTPException(status_code=400, detail=data)
        sent = None
        if body.send_test_message:
            if not body.chat_id:
                raise HTTPException(status_code=400, detail="chat_id is required to send a test message")
            message = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": body.chat_id, "text": body.text},
            )
            sent = message.json()
            if not sent.get("ok"):
                raise HTTPException(status_code=400, detail=sent)
    return {"ok": True, "bot": data.get("result"), "message_sent": sent is not None}


def _telegram_token(config: AppConfig) -> str | None:
    return config.telegram.bot_token or os.getenv(config.telegram.bot_token_env)


def _tcp_check(host: str, port: int, timeout: float) -> dict[str, Any]:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"ok": True, "host": host, "port": port}
    except OSError as exc:
        return {"ok": False, "host": host, "port": port, "error": str(exc)}


async def _agent_http_check(host: str, port: int) -> dict[str, Any]:
    url = f"http://{host}:{port}/status"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(url)
        return {"ok": response.is_success, "url": url, "status_code": response.status_code, "data": response.json()}
    except Exception as exc:
        return {"ok": False, "url": url, "error": str(exc)}


SETUP_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PC Cluster Setup</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f5f7f8;
      --ink: #172026;
      --muted: #65727c;
      --line: #d8dee3;
      --panel: #ffffff;
      --accent: #0f766e;
      --warn: #b45309;
      --bad: #b91c1c;
      --good: #047857;
    }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: var(--bg); color: var(--ink); }
    header { padding: 20px 28px 14px; border-bottom: 1px solid var(--line); background: #fff; display: flex; align-items: center; justify-content: space-between; gap: 16px; }
    h1 { font-size: 22px; margin: 0; letter-spacing: 0; }
    main { padding: 20px 28px 36px; max-width: 1180px; margin: 0 auto; }
    section { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 16px; margin-bottom: 16px; }
    h2 { font-size: 16px; margin: 0 0 14px; }
    .grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
    .node-grid { display: grid; grid-template-columns: 1.1fr 0.9fr 0.6fr 0.6fr 0.7fr 0.8fr; gap: 10px; align-items: end; }
    label { display: grid; gap: 5px; font-size: 12px; color: var(--muted); }
    input, select { width: 100%; min-height: 36px; border: 1px solid var(--line); border-radius: 6px; padding: 8px 10px; color: var(--ink); background: #fff; font: inherit; }
    input[type="checkbox"] { width: 18px; min-height: 18px; padding: 0; }
    .checkline { display: flex; align-items: center; gap: 8px; min-height: 36px; color: var(--ink); }
    button { min-height: 36px; border: 1px solid #0d5f59; border-radius: 6px; padding: 8px 12px; background: var(--accent); color: white; font: inherit; cursor: pointer; }
    button.secondary { background: #fff; color: var(--ink); border-color: var(--line); }
    button.warn { background: var(--warn); border-color: var(--warn); }
    .actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    .status { color: var(--muted); font-size: 13px; min-height: 20px; }
    .pill { display: inline-flex; align-items: center; min-height: 24px; padding: 3px 8px; border-radius: 999px; font-size: 12px; border: 1px solid var(--line); background: #fff; }
    .ok { color: var(--good); }
    .bad { color: var(--bad); }
    .muted { color: var(--muted); }
    pre { margin: 10px 0 0; padding: 10px; background: #101820; color: #e7edf2; border-radius: 6px; overflow: auto; max-height: 240px; font-size: 12px; }
    .rows { display: grid; gap: 10px; }
    @media (max-width: 900px) {
      .grid, .node-grid { grid-template-columns: 1fr; }
      header { align-items: flex-start; flex-direction: column; }
    }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>PC Cluster Setup</h1>
      <div class="status">Configure PC addresses, agent ports, Telegram, and installation tests.</div>
    </div>
    <div class="actions">
      <a href="/docs" class="pill">API Docs</a>
      <a href="/status" class="pill">Status JSON</a>
    </div>
  </header>
  <main>
    <section>
      <h2>Control Plane</h2>
      <div class="grid">
        <label>Host <input id="control_plane_host"></label>
        <label>Port <input id="control_plane_port" type="number"></label>
        <label>Timezone <input id="timezone"></label>
        <label>SQLite Path <input id="database_path"></label>
      </div>
    </section>
    <section>
      <h2>PC Nodes</h2>
      <div id="nodes" class="rows"></div>
    </section>
    <section>
      <h2>Telegram</h2>
      <div class="grid">
        <label>Enabled <span class="checkline"><input id="telegram_enabled" type="checkbox"> Use Telegram bot</span></label>
        <label>Bot Token <input id="bot_token" type="password" placeholder="Leave blank to keep current token"></label>
        <label>Token Env <input id="bot_token_env"></label>
        <label>Allowed User IDs <input id="allowed_user_ids" placeholder="123,456"></label>
        <label>Mode
          <select id="telegram_delivery_mode">
            <option value="webhook">Webhook</option>
            <option value="polling">Polling</option>
          </select>
        </label>
        <label>Webhook URL <input id="telegram_webhook_url"></label>
        <label>Webhook Secret <input id="telegram_webhook_secret" type="password" placeholder="Optional"></label>
      </div>
      <div class="actions" style="margin-top:12px">
        <label>Test Chat ID <input id="telegram_chat_id" placeholder="Optional for sendMessage"></label>
        <button class="secondary" onclick="testTelegram(false)">Test Bot</button>
        <button class="secondary" onclick="testTelegram(true)">Send Test Message</button>
        <button class="secondary" onclick="setTelegramWebhook()">Set Webhook</button>
        <button class="secondary" onclick="getTelegramWebhookInfo()">Webhook Info</button>
      </div>
      <div class="status" style="margin-top:8px">Webhook mode uses https://teleheartbeat.izzul.xyz/telegram/webhook. Save config, Set Webhook, then send /start to the bot.</div>
      <pre id="telegram_result"></pre>
    </section>
    <section>
      <h2>Save</h2>
      <div class="actions">
        <button onclick="saveConfig()">Save config.yaml</button>
        <button class="secondary" onclick="loadConfig()">Reload</button>
        <span id="save_status" class="status"></span>
      </div>
    </section>
  </main>
  <script>
    let currentConfig = null;
    function nodeRow(id, node) {
      const off = node.off_hours || {start: "", end: ""};
      return `<div class="node-grid" data-node="${id}">
        <label>${id} Name <input data-field="display_name" value="${escapeHtml(node.display_name || "")}"></label>
        <label>Address <input data-field="address" value="${escapeHtml(node.address || "")}"></label>
        <label>HTTP Port <input data-field="agent_http_port" type="number" value="${node.agent_http_port || 8010}"></label>
        <label>Jobs <span class="checkline"><input data-field="allow_jobs" type="checkbox" ${node.allow_jobs ? "checked" : ""}> Allow</span></label>
        <label>HTTP Test <span class="checkline"><input data-field="agent_http_enabled" type="checkbox" ${node.agent_http_enabled ? "checked" : ""}> Enabled</span></label>
        <button class="secondary" onclick="testNode('${id}')">Test ${id}</button>
        <label>Role <input data-field="role" value="${escapeHtml(node.role || "")}"></label>
        <label>Off Start <input data-field="off_start" value="${escapeHtml(off.start || "")}"></label>
        <label>Off End <input data-field="off_end" value="${escapeHtml(off.end || "")}"></label>
        <label>Restart Command <input data-field="restart" value="${escapeHtml((node.service_commands || {}).restart || "")}"></label>
        <div class="status" id="node_${id}_status"></div>
      </div>`;
    }
    function escapeHtml(value) {
      return String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }
    async function loadConfig() {
      const res = await fetch('/api/setup/config');
      const data = await res.json();
      currentConfig = data.config;
      document.getElementById('control_plane_host').value = currentConfig.cluster.control_plane_host;
      document.getElementById('control_plane_port').value = currentConfig.cluster.control_plane_port;
      document.getElementById('timezone').value = currentConfig.cluster.timezone;
      document.getElementById('database_path').value = currentConfig.cluster.database_path;
      document.getElementById('telegram_enabled').checked = currentConfig.telegram.enabled;
      document.getElementById('bot_token_env').value = currentConfig.telegram.bot_token_env;
      document.getElementById('allowed_user_ids').value = (currentConfig.telegram.allowed_user_ids || []).join(',');
      document.getElementById('telegram_delivery_mode').value = currentConfig.telegram.delivery_mode || 'webhook';
      document.getElementById('telegram_webhook_url').value = currentConfig.telegram.webhook_url || 'https://teleheartbeat.izzul.xyz/telegram/webhook';
      document.getElementById('telegram_webhook_secret').value = '';
      document.getElementById('nodes').innerHTML = Object.entries(currentConfig.nodes).map(([id, node]) => nodeRow(id, node)).join('');
      document.getElementById('save_status').textContent = data.config.telegram.bot_token_configured ? 'Telegram token is configured.' : '';
    }
    function collectConfig() {
      const config = structuredClone(currentConfig);
      config.cluster.control_plane_host = document.getElementById('control_plane_host').value;
      config.cluster.control_plane_port = Number(document.getElementById('control_plane_port').value);
      config.cluster.timezone = document.getElementById('timezone').value;
      config.cluster.database_path = document.getElementById('database_path').value;
      config.telegram.enabled = document.getElementById('telegram_enabled').checked;
      config.telegram.bot_token = document.getElementById('bot_token').value || null;
      config.telegram.bot_token_env = document.getElementById('bot_token_env').value;
      config.telegram.allowed_user_ids = document.getElementById('allowed_user_ids').value.split(',').map(v => v.trim()).filter(Boolean).map(Number);
      config.telegram.delivery_mode = document.getElementById('telegram_delivery_mode').value;
      config.telegram.webhook_url = document.getElementById('telegram_webhook_url').value;
      config.telegram.webhook_secret = document.getElementById('telegram_webhook_secret').value || null;
      document.querySelectorAll('[data-node]').forEach(row => {
        const id = row.dataset.node;
        const node = config.nodes[id];
        row.querySelectorAll('[data-field]').forEach(input => {
          const field = input.dataset.field;
          const value = input.type === 'checkbox' ? input.checked : input.value;
          if (field === 'off_start' || field === 'off_end') return;
          if (field === 'restart') {
            node.service_commands = node.service_commands || {};
            node.service_commands.restart = value;
          } else if (field === 'agent_http_port') {
            node[field] = Number(value);
          } else {
            node[field] = value;
          }
        });
        const start = row.querySelector('[data-field="off_start"]').value;
        const end = row.querySelector('[data-field="off_end"]').value;
        node.off_hours = start && end ? {start, end} : null;
      });
      return config;
    }
    async function saveConfig() {
      const res = await fetch('/api/setup/config', {
        method: 'POST',
        headers: {'content-type': 'application/json'},
        body: JSON.stringify({config: collectConfig()})
      });
      const data = await res.json();
      document.getElementById('save_status').textContent = res.ok ? data.message : JSON.stringify(data);
      if (res.ok) await loadConfig();
    }
    async function testNode(id) {
      const el = document.getElementById(`node_${id}_status`);
      el.textContent = 'Testing...';
      const res = await fetch(`/api/setup/test/node/${id}`, {method: 'POST'});
      const data = await res.json();
      const httpOk = data.http_status ? data.http_status.ok : null;
      el.innerHTML = `State: <b>${data.state}</b> | Heartbeat: <span class="${data.heartbeat_recent ? 'ok' : 'bad'}">${data.heartbeat_recent ? 'recent' : 'missing'}</span> | HTTP: <span class="${httpOk ? 'ok' : 'bad'}">${httpOk === null ? 'off' : (httpOk ? 'ok' : 'fail')}</span>`;
    }
    async function testTelegram(send) {
      const res = await fetch('/api/setup/test/telegram', {
        method: 'POST',
        headers: {'content-type': 'application/json'},
        body: JSON.stringify({send_test_message: send, chat_id: document.getElementById('telegram_chat_id').value || null})
      });
      document.getElementById('telegram_result').textContent = JSON.stringify(await res.json(), null, 2);
    }
    async function setTelegramWebhook() {
      const res = await fetch('/api/setup/telegram/webhook/set', {method: 'POST'});
      document.getElementById('telegram_result').textContent = JSON.stringify(await res.json(), null, 2);
    }
    async function getTelegramWebhookInfo() {
      const res = await fetch('/api/setup/telegram/webhook/info');
      document.getElementById('telegram_result').textContent = JSON.stringify(await res.json(), null, 2);
    }
    loadConfig();
  </script>
</body>
</html>"""
