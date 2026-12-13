"""Replies to the account's stories (F21, step 7)."""

from __future__ import annotations

import pytest
from sqlmodel import select

from app.domains.conversations.models import Attachment, file_type_to_str
from app.domains.instagram.incoming import process_instagram_webhook
from tests.integration.test_instagram_inbound import _seed

pytestmark = pytest.mark.integration


def _reply(ig_id: str, mid: str, story: dict) -> dict:
    return {
        "object": "instagram",
        "entry": [
            {
                "id": ig_id,
                "time": 1700000000,
                "messaging": [
                    {
                        "sender": {"id": "IGSID-S"},
                        "recipient": {"id": ig_id},
                        "timestamp": 1700000001,
                        "message": {
                            "mid": mid,
                            "text": "¡Qué lindo!",
                            "reply_to": {"story": story},
                        },
                    }
                ],
            }
        ],
    }


async def test_a_story_reply_keeps_a_copy_of_the_story(db_session, monkeypatch) -> None:
    async def _stored(*, account_id, url, key_hint):
        assert url == "https://cdn.example/story.jpg"
        return {"external_url": f"s3://bucket/{key_hint}.jpg", "extension": "jpg"}

    monkeypatch.setattr("app.domains.instagram.incoming.download_and_store_ig_media", _stored)
    await _seed(db_session, instagram_id="IG-S1", suffix="-s1")

    out = await process_instagram_webhook(
        db_session,
        payload=_reply(
            "IG-S1", "ig.mid.s1", {"id": "STORY1", "url": "https://cdn.example/story.jpg"}
        ),
    )

    msg = out[0]
    assert msg.content == "¡Qué lindo!"
    assert msg.content_attributes["story_reply"] == {"id": "STORY1"}
    files = (await db_session.exec(select(Attachment).where(Attachment.message_id == msg.id))).all()
    assert [file_type_to_str(a.file_type) for a in files] == ["ig_story"]


async def test_a_story_already_gone_is_still_named(db_session, monkeypatch) -> None:
    async def _gone(**_kw):
        return None

    monkeypatch.setattr("app.domains.instagram.incoming.download_and_store_ig_media", _gone)
    await _seed(db_session, instagram_id="IG-S2", suffix="-s2")

    out = await process_instagram_webhook(
        db_session,
        payload=_reply(
            "IG-S2", "ig.mid.s2", {"id": "STORY2", "url": "https://cdn.example/old.jpg"}
        ),
    )

    assert out[0].content == "¡Qué lindo!"
    assert out[0].content_attributes["story_reply"] == {"id": "STORY2", "unavailable": True}
