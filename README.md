# PC Multi Heart Beat Agent

Stable MVP for a 3-PC Windows GPU cluster over WLAN.

- PC1 runs the FastAPI control plane, WebSocket hub, scheduler, router, SQLite state, and Telegram hooks.
- PC2 runs the AI worker agent for ComfyUI or generic command jobs.
- PC3 runs the web/render worker agent.

The system favors stability over automation. Nodes are marked unhealthy before any restart is considered, jobs are deduplicated by UUID, commands are rate-limited per node, and cooldown nodes are skipped.

## Quick Start

On Windows, double-click:

```text
run-cluster.bat
```

Then choose:

- `1` on PC1 for the control plane and setup UI.
- `2` on PC2 for the AI worker.
- `3` on PC3 for the web worker.
- `5` on PC1 to run the Telegram webhook tunnel.

Manual startup:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m control_plane.main
```

In separate terminals:

```bash
python -m agent.main --node-id pc2
python -m agent.main --node-id pc3
```

Open the installation UI:

```text
http://127.0.0.1:8000/setup
```

Use it to edit PC addresses, worker status ports, Telegram settings, and test each PC connection.

After enabling Telegram in `/setup`, use Webhook mode with:

```text
https://teleheartbeat.izzul.xyz/telegram/webhook
```

Click `Set Webhook`, then send `/start` to the bot to show the control buttons.

Cloudflare DNS record needed:

```text
Type: CNAME
Name: teleheartbeat
Target: 46066613-6f1f-4722-bcff-adc2644a4530.cfargotunnel.com
Proxy: enabled
```

Submit a test job:

```bash
curl -X POST http://127.0.0.1:8000/run \
  -H "content-type: application/json" \
  -d '{"type":"run_script","target_node":"pc2","payload":{"command":"python --version"}}'
```

## REST API

- `GET /status`
- `GET /nodes`
- `GET /jobs`
- `POST /run`
- `POST /restart`
- `GET /setup`

## WebSockets

- `/ws/heartbeat`
- `/ws/jobs/{node_id}`
- `/ws/logs/{node_id}`

## Safety Defaults

- Workers start as `UNKNOWN` until the first heartbeat arrives.
- Heartbeat every 5 seconds.
- Missing heartbeat for 30 seconds marks the node `UNSTABLE`.
- Restart is allowed only after 60 seconds continuous failure for automated flows.
- Max 1 restart per node per 10 minutes.
- 5 failures inside 10 minutes enters 30-minute `COOLDOWN`.
- Commands are rate-limited to 1 command per node per 5 seconds.
- PC2 and PC3 hard off-hours are `22:00` to `08:00`.

See [docs/windows-install.md](docs/windows-install.md) and [docs/recovery.md](docs/recovery.md).
