from __future__ import annotations

import uvicorn
from fastapi import FastAPI

from control_plane.api import jobs, nodes, setup, telegram
from control_plane.router.job_router import JobRouter
from control_plane.scheduler.engine import SchedulerEngine
from control_plane.state.cluster_state import ClusterState
from control_plane.telegram_bot.bot import TelegramBotService
from control_plane.ws import heartbeat, jobs as ws_jobs, logs
from shared.config import load_config


def create_app(config_path: str = "config.yaml") -> FastAPI:
    config = load_config(config_path)
    app = FastAPI(title="PC Multi Heart Beat Agent", version="0.1.0")
    cluster_state = ClusterState(config)
    app.state.config = config
    app.state.cluster_state = cluster_state
    app.state.scheduler = SchedulerEngine(config, cluster_state)
    app.state.job_router = JobRouter(config, cluster_state)
    app.state.telegram_bot = TelegramBotService(config, cluster_state, app.state.job_router)

    @app.on_event("startup")
    async def start_telegram_bot() -> None:
        app.state.telegram_bot.start()

    @app.on_event("shutdown")
    async def stop_telegram_bot() -> None:
        await app.state.telegram_bot.stop()

    app.include_router(nodes.router)
    app.include_router(jobs.router)
    app.include_router(setup.router)
    app.include_router(telegram.router)
    app.include_router(heartbeat.router)
    app.include_router(ws_jobs.router)
    app.include_router(logs.router)
    return app


app = create_app()


def main() -> None:
    config = load_config()
    uvicorn.run(
        "control_plane.main:app",
        host=config.cluster.control_plane_host,
        port=config.cluster.control_plane_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
