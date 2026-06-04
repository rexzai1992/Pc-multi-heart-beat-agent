from __future__ import annotations

from fastapi import APIRouter, Request

from shared.schemas import JobCreate

router = APIRouter()


@router.get("/jobs")
def list_jobs(request: Request):
    return request.app.state.cluster_state.list_jobs()


@router.post("/run")
def run_job(request: Request, job: JobCreate):
    return request.app.state.job_router.submit(job)

