"""Predictions with TimesFM 2.5 (F18): what is coming, not only what was.

The worker computes them at night (:mod:`app.domains.forecasts.service`),
each one checked against repeating the same week before; the panel only
reads them (:mod:`app.domains.forecasts.router`).
"""
