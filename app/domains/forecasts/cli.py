"""Compute the forecasts now instead of waiting for the night.

    .venv/bin/python -m app.domains.forecasts.cli            # every account
    .venv/bin/python -m app.domains.forecasts.cli --cuenta 1 # one account

Needs ``FORECAST_PYTHON`` in the ``.env`` (see ops/forecast/README.md).
"""

from __future__ import annotations

import argparse
import asyncio
import json


async def _main(account_ids: list[int] | None) -> int:
    from app.core.db import get_session_factory
    from app.core.models_registry import import_all_models
    from app.domains.forecasts.service import compute_all

    import_all_models()
    async with get_session_factory()() as session:
        summary = await compute_all(session, account_ids=account_ids)
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if "error" in summary else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Calcula las previsiones (F18) ahora.")
    parser.add_argument("--cuenta", type=int, action="append", help="solo esta cuenta (repetible)")
    args = parser.parse_args()
    return asyncio.run(_main(args.cuenta))


if __name__ == "__main__":
    raise SystemExit(main())
