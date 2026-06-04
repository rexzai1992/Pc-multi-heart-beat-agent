# Windows Installation

## PC1 Control Plane

1. Install Python 3.11 or newer.
2. Copy this project to PC1.
3. Edit `config.yaml` so `control_plane_host` is reachable from PC2 and PC3, for example the PC1 LAN IP.
4. Double-click `run-cluster.bat` and choose `1`.

The batch file creates `.venv`, installs requirements, and starts the setup UI.

Manual alternative:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m control_plane.main
```

## PC2 and PC3 Agent Console Test

Before installing as a service, run the agent in a console:

```text
Double-click run-cluster.bat
Choose 2 on PC2
Choose 3 on PC3
```

Manual alternative:

```powershell
.\.venv\Scripts\Activate.ps1
python -m agent.main --node-id pc2
```

Use `pc3` on the third machine.

During installation, open this on PC1:

```text
http://PC1-IP:8000/setup
```

Save the real PC2 and PC3 addresses, confirm each worker status port, then press the Test button for each PC. The test checks recent heartbeat and the worker-local HTTP `/status` endpoint.

For Telegram without polling, set Webhook mode in `/setup` and use:

```text
https://teleheartbeat.izzul.xyz/telegram/webhook
```

That hostname must point to PC1 through a public HTTPS route such as Cloudflare Tunnel. After saving, click `Set Webhook`.

On PC1, run the tunnel from the batch menu:

```text
run-cluster.bat
Choose 5
```

Create this DNS record in Cloudflare for `izzul.xyz`:

```text
Type: CNAME
Name: teleheartbeat
Target: 46066613-6f1f-4722-bcff-adc2644a4530.cfargotunnel.com
Proxy: enabled
```

## NSSM Service Install

NSSM is the recommended service wrapper for this MVP because it is simple and predictable.

You can run this as Administrator:

```text
scripts\windows\install-nssm-services.bat
```

Example for PC2:

```powershell
nssm install PcClusterAgentPc2 C:\Path\To\Project\.venv\Scripts\python.exe
nssm set PcClusterAgentPc2 AppDirectory C:\Path\To\Project
nssm set PcClusterAgentPc2 AppParameters -m agent.main --node-id pc2
nssm set PcClusterAgentPc2 Start SERVICE_AUTO_START
nssm start PcClusterAgentPc2
```

Example for PC3:

```powershell
nssm install PcClusterAgentPc3 C:\Path\To\Project\.venv\Scripts\python.exe
nssm set PcClusterAgentPc3 AppDirectory C:\Path\To\Project
nssm set PcClusterAgentPc3 AppParameters -m agent.main --node-id pc3
nssm set PcClusterAgentPc3 Start SERVICE_AUTO_START
nssm start PcClusterAgentPc3
```

## Optional pywin32 Path

The MVP keeps pywin32 optional. If you prefer native Python service classes later, install the optional dependency and add a small service wrapper around `WorkerAgent.run_forever()`.

```powershell
pip install ".[windows-service]"
```
