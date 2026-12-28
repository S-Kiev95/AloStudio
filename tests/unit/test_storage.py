"""Reading and handing out the files of the object store."""

from __future__ import annotations

import pytest

from app.core.outbound import BlockedDestination
from app.core.storage import belongs_to, object_url, serving_headers, signed_read_url
from app.domains.uploads.service import video_filename

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("key", "own"),
    [
        ("accounts/7/uploads/1/a.png", True),
        ("accounts/7/contacts/3/avatar", True),
        ("accounts/7/uploads/1/a..b.png", True),
        ("accounts/71/uploads/1/a.png", False),
        ("accounts/8/uploads/1/a.png", False),
        ("accounts/7", False),
        ("accounts/7/../8/uploads/1/a.png", False),
        ("7/uploads/a.png", False),
        ("", False),
    ],
)
def test_whose_file_it_is(key: str, own: bool) -> None:
    assert belongs_to(key, 7) is own


def test_a_file_of_the_account_is_signed() -> None:
    url = object_url("accounts/7/uploads/1/a b.png")
    signed = signed_read_url(url, account_id=7)
    assert signed.startswith(f"{url}?")
    assert "X-Amz-Signature=" in signed


@pytest.mark.parametrize(
    "key",
    ["accounts/8/uploads/1/a.png", "accounts/7/../8/uploads/1/a.png", "accounts%2F8/uploads/a.png"],
)
def test_any_other_file_is_refused(key: str) -> None:
    with pytest.raises(BlockedDestination):
        signed_read_url(object_url("") + "/" + key, account_id=7)


def test_an_outside_link_stays_as_it_is() -> None:
    assert signed_read_url("https://cdn.example.com/a.png", account_id=7) == "https://cdn.example.com/a.png"


@pytest.mark.parametrize("content_type", ["image/png", "audio/ogg; codecs=opus", "video/mp4", "application/pdf"])
def test_what_the_browser_shows(content_type: str) -> None:
    headers = serving_headers(content_type)
    assert headers["Content-Disposition"] == "inline"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy" not in headers


@pytest.mark.parametrize("content_type", ["text/html", "image/svg+xml", "application/xhtml+xml", ""])
def test_anything_else_only_downloads_sandboxed(content_type: str) -> None:
    headers = serving_headers(content_type, filename="página.html")
    assert headers["Content-Disposition"] == "attachment; filename*=UTF-8''p%C3%A1gina.html"
    assert headers["Content-Security-Policy"] == "sandbox"


@pytest.mark.parametrize(
    ("name", "kept"),
    [
        ("clip.MOV", "clip.MOV"),
        ("mi video.mp4", "mi-video.mp4"),
        ("pagina.html", "pagina.html.mp4"),
        ("clip", "clip.mp4"),
        (None, "video.mp4"),
    ],
)
def test_a_video_keeps_a_video_extension(name: str | None, kept: str) -> None:
    assert video_filename(name) == kept
