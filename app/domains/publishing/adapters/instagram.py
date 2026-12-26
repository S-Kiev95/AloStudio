"""Instagram adapter: publishes through the existing Instagram service.

Each target becomes an :class:`InstagramPost` created with
``publishing_service.create_post`` and driven by ``publish_post`` — the
same path the Instagram screen uses — so the post shows up there and the
comment auto-replies keep working. Scheduling is the publishing domain's
job, so the post is created without ``scheduled_for`` and published
right away. The post id is kept in ``target.extra`` so a retry resumes
the same post instead of creating a second one, and asks Meta what became
of it before sending anything again.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.core.errors import ChatwootHTTPException
from app.domains.inboxes.models import (
    CHANNEL_TYPE_INSTAGRAM,
    Inbox,
    InstagramChannel,
)
from app.domains.publishing.adapters.base import (
    DeleteResult,
    MetricsResult,
    PublishingAdapter,
    PublishResult,
    RecentPost,
    channel_inbox,
    target_text,
)
from app.domains.publishing.models import (
    Publication,
    PublicationTarget,
    PublishingChannel,
)

log = logging.getLogger(__name__)

POST_TYPES: tuple[str, ...] = ("feed", "reels", "story")
CAPTION_MAX = 2200
CAROUSEL_MAX = 10
# Instagram removes a story (and its insights) 24 h after publishing.
STORY_LIFETIME = timedelta(hours=24)


def _post_type(target: PublicationTarget) -> str:
    return (target.settings or {}).get("post_type") or "feed"


def _media_source(item: dict[str, Any]) -> dict[str, Any]:
    key = "video_url" if item["type"] == "video" else "image_url"
    return {key: item["url"]}


def build_instagram_post(
    publication: Publication, target: PublicationTarget
) -> tuple[str, dict[str, Any]]:
    """``(media_type, source)`` in the shape ``create_post`` expects.
    Assumes :meth:`InstagramAdapter.validate` passed."""
    media = publication.media or []
    post_type = _post_type(target)
    if post_type == "story":
        return "STORIES", _media_source(media[0])
    if post_type == "reels":
        return "REELS", {"video_url": media[0]["url"]}
    if len(media) > 1:
        return "CAROUSEL", {"children": [_media_source(m) for m in media]}
    if media[0]["type"] == "video":
        # Meta retired single feed videos; a Reel shared to the feed is
        # how a video lands in the grid today.
        return "REELS", {"video_url": media[0]["url"], "share_to_feed": True}
    return "IMAGE", {"image_url": media[0]["url"]}


class InstagramAdapter(PublishingAdapter):
    network = "instagram"
    supports_delete = True

    def supports(self, inbox: Inbox) -> bool:
        return inbox.channel_type == CHANNEL_TYPE_INSTAGRAM

    def validate(self, publication: Publication, target: PublicationTarget) -> list[str]:
        errors: list[str] = []
        media = publication.media or []
        post_type = _post_type(target)
        if post_type not in POST_TYPES:
            errors.append("Tipo de publicación de Instagram inválido: usá feed, reels o story.")
            return errors
        if len(target_text(publication, target)) > CAPTION_MAX:
            errors.append(f"El texto para Instagram supera los {CAPTION_MAX} caracteres.")
        if not media:
            errors.append("Instagram necesita al menos una imagen o un video.")
        elif post_type == "feed" and len(media) > CAROUSEL_MAX:
            errors.append(
                f"Un carrusel de Instagram admite hasta {CAROUSEL_MAX} imágenes o videos."
            )
        elif post_type == "reels" and (len(media) != 1 or media[0]["type"] != "video"):
            errors.append("Un reel de Instagram lleva exactamente un video.")
        elif post_type == "story" and len(media) != 1:
            errors.append("Una historia de Instagram lleva exactamente una imagen o un video.")
        return errors

    async def publish(
        self,
        session: AsyncSession,
        publication: Publication,
        target: PublicationTarget,
    ) -> PublishResult:
        from app.domains.instagram import publishing_service as ig
        from app.domains.instagram.publisher import is_momentary_error

        inbox = await channel_inbox(session, target.channel_id)
        if inbox is None:
            return PublishResult(
                ok=False,
                error_code="missing_inbox",
                error_message="El canal de Instagram ya no existe.",
            )

        post = None
        existing_id = (target.extra or {}).get("instagram_post_id")
        if existing_id is not None:
            post = await ig.get_post(session, account_id=target.account_id, post_id=existing_id)
        if post is None:
            media_type, source = build_instagram_post(publication, target)
            text = target_text(publication, target)
            try:
                post = await ig.create_post(
                    session,
                    account_id=target.account_id,
                    inbox_id=inbox.id,
                    channel_instagram_id=inbox.channel_id,
                    media_type=media_type,
                    source=source,
                    caption=text or None,
                )
            except ChatwootHTTPException as exc:
                detail = exc.detail if isinstance(exc.detail, dict) else {}
                return PublishResult(
                    ok=False,
                    error_code="invalid_post",
                    error_message=detail.get("message") or "Instagram rechazó la publicación.",
                )
        elif post.state == "failed":
            post = await ig.reset_for_retry(session, post=post)

        extra = {"instagram_post_id": post.id}
        if post.state == "pending":
            post = await ig.publish_post(session, post_id=post.id)

        if post.state == "published":
            return PublishResult(
                ok=True,
                external_id=post.ig_media_id,
                permalink=post.ig_permalink,
                extra=extra,
            )
        message = post.error_message or "Instagram no pudo publicar el contenido."
        momentary = is_momentary_error(post.error_code)
        if post.error_code == "publish_unconfirmed":
            message += " Al reintentar se fija primero, para no repetirla."
        elif momentary:
            # Meta's text alone reads as if the file were at fault.
            message = f"Instagram tuvo un error momentáneo: {message}"
        return PublishResult(
            ok=False,
            extra=extra,
            error_code=post.error_code or "publish_failed",
            error_message=message,
            retryable=momentary,
        )

    async def delete_post(
        self, session: AsyncSession, target: PublicationTarget
    ) -> DeleteResult:
        """Through the Instagram screen's own delete, so the post there is
        marked deleted too. Only connections made with Facebook Login can
        delete; the error says so for Instagram Login ones."""
        from app.domains.instagram import publishing_service as ig

        if (
            _post_type(target) == "story"
            and target.published_at is not None
            and datetime.now(UTC) - target.published_at > STORY_LIFETIME
        ):
            return DeleteResult(ok=True)  # Instagram already took it down.
        post_id = (target.extra or {}).get("instagram_post_id")
        if post_id is None or not target.external_id:
            return DeleteResult(
                ok=False,
                error_message="No se encontró la publicación de Instagram para borrarla.",
            )
        try:
            await ig.delete_media_on_meta(session, account_id=target.account_id, post_id=post_id)
        except ChatwootHTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {}
            message = detail.get("message") or "Instagram no respondió."
            return DeleteResult(ok=False, error_message=f"Instagram no la dejó borrar: {message}")
        return DeleteResult(ok=True)

    async def fetch_post_metrics(
        self, session: AsyncSession, target: PublicationTarget
    ) -> MetricsResult | None:
        from app.domains.instagram import insights
        from app.domains.instagram.models import InstagramPost

        channel = await self._channel(session, target.channel_id)
        if channel is None or not target.external_id:
            return None
        is_story = _post_type(target) == "story"
        live_until = (target.published_at or datetime.now(UTC)) + STORY_LIFETIME
        if is_story and datetime.now(UTC) >= live_until:
            # An expired story no longer answers insights; the
            # ``story_insights`` webhook stored its final figures.
            post_id = (target.extra or {}).get("instagram_post_id")
            post = await session.get(InstagramPost, post_id) if post_id else None
            return MetricsResult(
                ok=True,
                metrics=insights.story_metrics_from_webhook(post.insights if post else None),
            )
        metrics, error = await insights.fetch_media_metrics(
            session, channel, ig_media_id=target.external_id, post_type=_post_type(target)
        )
        return MetricsResult(ok=error is None, metrics=metrics or {}, error_message=error)

    async def fetch_channel_metrics(
        self, session: AsyncSession, channel: PublishingChannel, *, days: list[date]
    ) -> MetricsResult | None:
        from app.domains.instagram import insights

        instagram = await self._channel(session, channel.id)  # type: ignore[arg-type]
        if instagram is None:
            return None
        current, daily, audience, error = await insights.fetch_account_metrics(
            session, instagram, days=days
        )
        return MetricsResult(
            ok=error is None,
            metrics=current or {},
            daily=daily,
            audience=audience,
            error_message=error,
        )

    async def list_recent_posts(
        self, session: AsyncSession, channel: PublishingChannel, *, since: datetime
    ) -> list[RecentPost] | None:
        from app.domains.instagram import insights

        instagram = await self._channel(session, channel.id)  # type: ignore[arg-type]
        if instagram is None:
            return None
        posts, error = await insights.list_media(session, instagram, since=since)
        if posts is None:
            log.info(
                "publishing.history.instagram_unavailable channel_id=%s reason=%s",
                channel.id,
                error,
            )
            return None
        return [
            RecentPost(
                external_id=p["id"],
                kind=p["kind"],
                post_type=p["post_type"],
                published_at=p["published_at"],
            )
            for p in posts
        ]

    async def fetch_external_metrics(
        self, session: AsyncSession, channel: PublishingChannel, post: RecentPost
    ) -> MetricsResult | None:
        from app.domains.instagram import insights

        instagram = await self._channel(session, channel.id)  # type: ignore[arg-type]
        if instagram is None:
            return None
        metrics, error = await insights.fetch_media_metrics(
            session, instagram, ig_media_id=post.external_id, post_type=post.post_type
        )
        return MetricsResult(ok=error is None, metrics=metrics or {}, error_message=error)

    @staticmethod
    async def _channel(session: AsyncSession, channel_id: int) -> InstagramChannel | None:
        inbox = await channel_inbox(session, channel_id)
        if inbox is None:
            return None
        return await session.get(InstagramChannel, inbox.channel_id)


__all__ = ["InstagramAdapter", "build_instagram_post"]
