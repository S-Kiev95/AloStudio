"""Runs TimesFM as a child process with the Python of ``.venv-forecast``.

A child process and not a service: the model takes ~2 GB while loaded and
is needed a few minutes a night, so it loads, predicts and exits.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from app.core.config import get_settings

log = logging.getLogger(__name__)

# ``{"id", "values", "horizon"}`` in, ``{id: {"p10", "p50", "p90"}}`` out.
Runner = Callable[[list[dict[str, Any]]], Awaitable[dict[str, dict[str, list[float]]]]]

# The repository root, so ``-m app.forecast_service.cli`` resolves from the
# other environment (which has none of the app's packages).
_REPO_ROOT = Path(__file__).resolve().parents[3]


class ForecastUnavailable(RuntimeError):
    """The model could not run (not installed, crashed, took too long)."""


def forecasts_enabled() -> bool:
    return bool(get_settings().forecast_python)


async def run_timesfm(series: list[dict[str, Any]]) -> dict[str, dict[str, list[float]]]:
    settings = get_settings()
    if not settings.forecast_python:
        raise ForecastUnavailable("FORECAST_PYTHON is not set")
    env = {
        **os.environ,
        "FORECAST_THREADS": str(settings.forecast_threads),
        "OMP_NUM_THREADS": str(settings.forecast_threads),
        "HF_HUB_DISABLE_PROGRESS_BARS": "1",
        "TOKENIZERS_PARALLELISM": "false",
    }
    try:
        proc = await asyncio.create_subprocess_exec(
            settings.forecast_python,
            "-m",
            "app.forecast_service.cli",
            cwd=str(_REPO_ROOT),
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as exc:
        raise ForecastUnavailable(f"could not start {settings.forecast_python}: {exc}") from exc
    try:
        out, err = await asyncio.wait_for(
            proc.communicate(json.dumps({"series": series}).encode()),
            timeout=settings.forecast_timeout_seconds,
        )
    except TimeoutError as exc:
        proc.kill()
        await proc.wait()
        raise ForecastUnavailable("the model took too long") from exc
    if proc.returncode != 0:
        tail = err.decode(errors="replace").strip().splitlines()[-5:]
        raise ForecastUnavailable(f"the model failed: {' | '.join(tail)}")
    try:
        payload = json.loads(out)
    except ValueError as exc:
        raise ForecastUnavailable("the model answered something that is not JSON") from exc
    log.info(
        "forecasts.model_run series=%s seconds=%s model=%s",
        len(series),
        payload.get("seconds"),
        payload.get("model"),
    )
    return {
        str(item["id"]): {"p10": item["p10"], "p50": item["p50"], "p90": item["p90"]}
        for item in payload.get("results", [])
    }
