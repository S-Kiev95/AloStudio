"""TimesFM forecasts (F18), run in their own environment (``.venv-forecast``).

Nothing in this package imports the rest of the app: it runs with the
Python of ``.venv-forecast`` (torch + timesfm), which has none of the app's
dependencies. See :mod:`app.forecast_service.cli`.
"""
