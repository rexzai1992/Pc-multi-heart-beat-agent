from __future__ import annotations

from fastapi import FastAPI

from agent.metrics import collect_metrics
from shared.config import AppConfig


def create_status_app(config: AppConfig, node_id: str) -> FastAPI:
    app = FastAPI(title=f"{node_id} Agent Status", version="0.1.0")
    node = config.nodes[node_id]

    @app.get("/status")
    def status():
        return {
            "ok": True,
            "node_id": node_id,
            "role": node.role,
            "display_name": node.display_name,
            "metrics": collect_metrics(),
        }

    @app.get("/metrics")
    def metrics():
        return collect_metrics()

    return app

