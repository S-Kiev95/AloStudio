"""The voice AI of a WhatsApp number searches the bases chosen for it (F19)."""

from __future__ import annotations

import pytest

from app.core.errors import ChatwootHTTPException
from app.domains.calls import router
from app.domains.calls.models import CallInboxSettings
from app.domains.calls.voice import base_ids, tool_config


def _row(**kw) -> CallInboxSettings:
    return CallInboxSettings(inbox_id=1, account_id=1, **kw)


def test_without_a_choice_it_searches_all_the_bases():
    row = _row()
    assert base_ids(row) is None
    assert tool_config(row).knowledge_base_ids is None


def test_it_searches_only_the_chosen_bases():
    row = _row(ai_knowledge_base_ids=[3, 5, 3])
    assert base_ids(row) == (3, 5)
    assert tool_config(row).knowledge_base_ids == (3, 5)


def test_none_chosen_searches_nothing():
    assert base_ids(_row(ai_knowledge_base_ids=[])) == ()


def test_the_settings_keep_the_choice_only_when_sent():
    row = _row(ai_knowledge_base_ids=[7])
    router._apply_ai(row, router.SettingsBody(enabled=True, ai_voice=None))
    assert row.ai_knowledge_base_ids == [7]
    router._apply_ai(row, router.SettingsBody(enabled=True, ai_knowledge_base_ids=[2, 2, 4]))
    assert row.ai_knowledge_base_ids == [2, 4]
    router._apply_ai(row, router.SettingsBody(enabled=True, ai_knowledge_base_ids=None))
    assert row.ai_knowledge_base_ids is None


def test_too_many_bases_are_refused():
    body = router.SettingsBody(enabled=True, ai_knowledge_base_ids=list(range(1, 102)))
    with pytest.raises(ChatwootHTTPException):
        router._apply_ai(_row(), body)
