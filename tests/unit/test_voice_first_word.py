"""The voice AI greets as soon as the call connects (F7 paso 3)."""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip("pipecat")

from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.services.google.gemini_live.llm import GeminiLiveLLMService


@pytest.mark.parametrize("model", ["gemini-3.8-live", "gemini-4-live"])
async def test_the_ai_speaks_first(model, monkeypatch):
    sent: list[str] = []

    class Session:
        async def send_client_content(self, **_kw: Any) -> None:
            sent.append("instructions")

        async def send_realtime_input(self, **_kw: Any) -> None:
            sent.append("go")

    async def nothing(*_args: Any, **_kw: Any) -> None:
        return None

    service = GeminiLiveLLMService(
        api_key="x", settings=GeminiLiveLLMService.Settings(model=f"models/{model}")
    )
    monkeypatch.setattr(service, "start_ttfb_metrics", nothing)
    service._session = Session()
    service._context = LLMContext(messages=[{"role": "user", "content": "Entró una llamada."}])

    await service._create_initial_response()

    # Without the second one it stays silent until the customer speaks.
    assert sent == ["instructions", "go"]
