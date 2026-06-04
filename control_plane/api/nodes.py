from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from shared.schemas import RestartRequest

router = APIRouter()


@router.get("/nodes")
def list_nodes(request: Request):
    return request.app.state.cluster_state.list_nodes()


@router.get("/status")
def status(request: Request):
    state = request.app.state.cluster_state
    scheduler = request.app.state.scheduler
    nodes = state.list_nodes()
    return {
        "ok": True,
        "failsafe_mode": scheduler.failsafe_mode,
        "nodes": nodes,
    }


@router.post("/restart")
def restart(request: Request, body: RestartRequest):
    ok, message, command = request.app.state.cluster_state.request_restart(
        body.node_id,
        override=body.override,
        reason=body.reason,
    )
    if not ok:
        raise HTTPException(status_code=409, detail=message)
    return {"message": message, "command": command}

