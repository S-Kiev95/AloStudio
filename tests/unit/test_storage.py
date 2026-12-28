"""Reading and handing out the files of the object store."""

from __future__ import annotations

import io

import httpx
import pytest
import respx
from fastapi import UploadFile
from starlette.datastructures import Headers

from app.core.errors import ChatwootHTTPException
from app.core.outbound import BlockedDestination
from app.core.storage import (
    belongs_to,
    object_url,
    serve_file,
    serving_headers,
    signed_read_url,
)
from app.domains.uploads.service import (
    MAX_IMAGE_BYTES,
    MAX_UPLOAD_BYTES,
    check_upload_size,
    store_upload_blob,
    video_filename,
)

pytestmark = pytest.mark.unit

NOTE = object_url("accounts/7/uploads/1/nota.ogg")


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


@respx.mock
async def test_a_player_gets_the_part_it_asks_for() -> None:
    store = respx.get(NOTE).mock(
        return_value=httpx.Response(
            206, content=b"bcd", headers={"accept-ranges": "bytes", "content-range": "bytes 1-3/10"}
        )
    )
    response = await serve_file(NOTE, part="bytes=1-3", content_type="audio/ogg")
    assert store.calls.last.request.headers["range"] == "bytes=1-3"
    assert response.status_code == 206
    assert b"".join([chunk async for chunk in response.body_iterator]) == b"bcd"
    assert response.headers["content-type"] == "audio/ogg"
    assert response.headers["accept-ranges"] == "bytes"
    assert response.headers["content-range"] == "bytes 1-3/10"
    assert response.headers["content-length"] == "3"


@respx.mock
async def test_a_part_past_the_end_and_a_missing_file() -> None:
    respx.get(NOTE).mock(side_effect=[httpx.Response(416), httpx.Response(404)])
    assert (await serve_file(NOTE, part="bytes=99-")).status_code == 416
    with pytest.raises(httpx.HTTPError):
        await serve_file(NOTE, part=None)


@respx.mock
async def test_a_file_is_stored_in_pieces_with_its_length() -> None:
    put = respx.put(url__startswith=object_url("")).mock(return_value=httpx.Response(200))
    video = b"v" * (1024 * 1024 + 5)
    file = UploadFile(io.BytesIO(video), size=len(video), filename="clip.mp4")
    await file.read(3)  # whatever was read before
    stored = await store_upload_blob(7, filename="clip.mp4", content_type="video/mp4", data=file)
    request = put.calls.last.request
    assert request.headers["content-length"] == str(len(video))
    assert "transfer-encoding" not in request.headers
    assert request.content == video
    assert belongs_to(stored["key"], 7)


def test_an_image_has_a_lower_limit_than_a_video() -> None:
    def file(content_type: str, size: int) -> UploadFile:
        return UploadFile(io.BytesIO(), size=size, headers=Headers({"content-type": content_type}))

    for content_type, limit in (("image/png", MAX_IMAGE_BYTES), ("video/mp4", MAX_UPLOAD_BYTES)):
        check_upload_size(file(content_type, limit))
        with pytest.raises(ChatwootHTTPException):
            check_upload_size(file(content_type, limit + 1))
