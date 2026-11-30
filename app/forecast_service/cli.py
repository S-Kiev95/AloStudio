"""One TimesFM 2.5 run: series in (JSON on stdin), quantiles out (JSON on stdout).

The worker starts this at night with the Python of ``.venv-forecast``. It
loads the model (~2 GB of RAM), predicts every series it was given and
exits, so the memory goes back to the server: nothing stays loaded during
the day (measured on staging: ~40 s to load the first time, a few seconds
per batch of series, 2 CPU threads).

Input::

    {"series": [{"id": "a", "values": [3, 0, 5, ...], "horizon": 14}, ...]}

Output::

    {"model": "...", "seconds": 12.3,
     "results": [{"id": "a", "p10": [...], "p50": [...], "p90": [...]}, ...]}

``python -m app.forecast_service.cli --descargar`` only downloads the
weights, for the installer (``ops/forecast/instalar.sh``).
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import time
from collections import defaultdict
from typing import Any

MODEL_ID = os.environ.get("FORECAST_MODEL", "google/timesfm-2.5-200m-pytorch")
# 1024 points: almost three years of days, or six weeks of hours.
MAX_CONTEXT = 1024
# The longest horizon the app asks for is a week of hours (168).
MAX_HORIZON = 256
# Quantile head columns: mean, then the 10th to the 90th percentile.
P10, P50, P90 = 1, 5, 9


def _load_model() -> Any:
    import timesfm
    import torch

    torch.set_num_threads(int(os.environ.get("FORECAST_THREADS", "2")))
    model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(MODEL_ID)
    model.compile(
        timesfm.ForecastConfig(
            max_context=MAX_CONTEXT,
            max_horizon=MAX_HORIZON,
            normalize_inputs=True,
            use_continuous_quantile_head=True,
            force_flip_invariance=True,
            # Counts and money are never negative.
            infer_is_positive=True,
            fix_quantile_crossing=True,
        )
    )
    return model


def _round(values: Any) -> list[float]:
    return [round(max(float(v), 0.0), 3) for v in values]


def predict(model: Any, series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import numpy as np

    # One call per horizon: the model predicts a batch with a single one.
    by_horizon: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for item in series:
        by_horizon[int(item["horizon"])].append(item)
    results: list[dict[str, Any]] = []
    for horizon, items in by_horizon.items():
        inputs = [np.asarray(item["values"][-MAX_CONTEXT:], dtype=float) for item in items]
        _point, quantiles = model.forecast(horizon=horizon, inputs=inputs)
        for i, item in enumerate(items):
            results.append(
                {
                    "id": item["id"],
                    "p10": _round(quantiles[i, :, P10]),
                    "p50": _round(quantiles[i, :, P50]),
                    "p90": _round(quantiles[i, :, P90]),
                }
            )
    return results


def main(argv: list[str]) -> int:
    # Background work: let the panel and the AI answer first.
    with contextlib.suppress(AttributeError, OSError):
        os.nice(10)
    if "--descargar" in argv:
        from huggingface_hub import snapshot_download

        print(snapshot_download(MODEL_ID))
        return 0
    started = time.monotonic()
    payload = json.load(sys.stdin)
    series = [s for s in payload.get("series", []) if s.get("values")]
    results = predict(_load_model(), series) if series else []
    json.dump(
        {"model": MODEL_ID, "seconds": round(time.monotonic() - started, 1), "results": results},
        sys.stdout,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
