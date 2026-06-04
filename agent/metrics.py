from __future__ import annotations

import json
import os
import subprocess

from shared.schemas import Metrics


def collect_metrics() -> Metrics:
    return Metrics(
        cpu_percent=_load_average_percent(),
        ram_percent=None,
        gpu_percent=_nvidia_metric("utilization.gpu"),
        gpu_memory_percent=_nvidia_metric("utilization.memory"),
    )


def _load_average_percent() -> float | None:
    if not hasattr(os, "getloadavg"):
        return None
    try:
        load_1, _, _ = os.getloadavg()
        cpu_count = os.cpu_count() or 1
        return round(min(100.0, (load_1 / cpu_count) * 100), 2)
    except OSError:
        return None


def _nvidia_metric(field: str) -> float | None:
    try:
        proc = subprocess.run(
            [
                "nvidia-smi",
                f"--query-gpu={field}",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    first = proc.stdout.strip().splitlines()[0:1]
    if not first:
        return None
    try:
        return float(first[0].strip())
    except ValueError:
        return None


def metrics_json() -> str:
    return json.dumps(collect_metrics().model_dump())

