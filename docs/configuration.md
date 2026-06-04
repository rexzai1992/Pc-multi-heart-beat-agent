# Configuration

Edit `config.yaml` before running on real PCs.

Important fields:

- `cluster.control_plane_host`: use PC1 LAN IP for real worker machines.
- `cluster.database_path`: SQLite state file on PC1.
- `safety.*`: heartbeat, cooldown, failure, restart, and command limits.
- `nodes.pc2.service_commands.restart`: NSSM restart command for PC2.
- `nodes.pc3.service_commands.restart`: NSSM restart command for PC3.
- `nodes.*.agent_http_enabled`: enable the worker-local `/status` and `/metrics` endpoints used by the setup UI.
- `nodes.*.agent_http_port`: worker status port used by PC1 connection tests.
- `telegram.enabled`: keep false until a bot token and allowlist are configured.

Telegram bot token can be saved as `telegram.bot_token` from `/setup`, or read from the environment variable named by `telegram.bot_token_env`.

For no-polling Telegram setup, use webhook mode:

```text
https://teleheartbeat.izzul.xyz/telegram/webhook
```

The domain must resolve publicly and forward HTTPS traffic to PC1. After enabling Telegram and saving config, click `Set Webhook` in `/setup`, then send `/start` to the bot. The bot shows buttons for status, heartbeat, nodes, jobs, restart PC2/PC3, and run PC2/PC3 test jobs.
