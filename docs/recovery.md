# Recovery and Circuit Breaker

## Safe Startup Sequence

1. Start PC1 first and confirm `GET /status` returns `ok: true`.
2. Start PC2 and PC3 agents in console mode.
3. Confirm both nodes appear in `GET /nodes`.
4. Submit one small `run_script` job to PC2.
5. Install NSSM services only after console mode is stable.

## Failure Recovery Strategy

- If a worker disappears for more than 30 seconds, PC1 marks it `UNSTABLE`.
- Automated restart is guarded and must wait for continuous failure.
- A node in `COOLDOWN` receives no jobs and no restart commands unless an override is used.
- Telegram override hooks exist, but REST can also pass `override: true` for manual recovery.

## Circuit Breaker Logic

The circuit breaker protects the WLAN cluster from restart loops and overloaded GPUs:

- `UNKNOWN`: node has never connected yet; no new jobs.
- `HEALTHY`: node can receive jobs.
- `DEGRADED`: node is alive but should not receive new work.
- `UNSTABLE`: heartbeat failure or health failure; no new jobs.
- `COOLDOWN`: repeated failures; no jobs or restarts without manual override.
- `DISABLED`: explicitly unavailable.

If a node fails 5 times in 10 minutes, it enters `COOLDOWN` for 30 minutes. This prevents thrashing when a GPU driver, Wi-Fi link, or worker process is repeatedly failing.

## Failsafe Mode

The scheduler marks `failsafe_mode` when multiple nodes are unstable. In failsafe mode, automation is paused and the control plane keeps collecting telemetry only.

