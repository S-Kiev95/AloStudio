"""Pydantic schemas for the agent chat endpoints."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class AgentMessageIn(BaseModel):
    """A message to the agent. Its length is checked by the service, so a
    too-long text gets a readable ``{"message"}`` like every other error."""

    model_config = ConfigDict(extra="ignore")

    content: str
    # The browser's IANA zone ("America/Montevideo"); UTC when missing.
    timezone: str | None = None
    # ``fast`` (OpenAI: guides and does) or ``free`` (the local model: only
    # guides); the first available when missing.
    mode: str | None = None
    # The panel path the person is on (``/accounts/1/agenda``), when asked
    # from the «?» over another screen.
    page: str | None = None
    # ``data:<type>;base64,…``: a screenshot and/or a voice question, read
    # as text before the agent answers (``app.core.media_ai``).
    image: str | None = None
    audio: str | None = None


class AgentConfirmIn(BaseModel):
    """What the person picked when the service behind a proposal asked them
    something of its own (Google before a mail leaves): one of its options."""

    model_config = ConfigDict(extra="ignore")

    choice: str | None = None
