"""A person's photo: uploaded, linked from everywhere and shown only to
whoever shares an account with them. The object store is mocked with respx."""

from __future__ import annotations

import io
from collections.abc import AsyncIterator
from html import escape
from urllib.parse import urlparse

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from PIL import Image

from app.core.auth.devise_token_auth import create_new_auth_token
from app.core.config import get_settings
from app.core.db import get_session
from app.core.storage import object_url
from app.domains.accounts.service import AccountBuilder, AccountBuilderParams
from app.domains.email.signatures_service import resolve_signatures
from app.domains.users.models import AccountUser, User
from app.main import app

pytestmark = pytest.mark.integration

UPLOAD = "/api/v1/profile/avatar"


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    async def _override() -> AsyncIterator:
        yield db_session

    app.dependency_overrides[get_session] = _override
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


class Person:
    def __init__(self, user: User, account_id: int, headers: dict[str, str]) -> None:
        self.user, self.account_id, self.headers = user, account_id, headers


@pytest.fixture
def person(db_session):
    """Someone signed in, with an account of their own."""

    async def _person(name: str) -> Person:
        owner = await AccountBuilder(
            db_session,
            AccountBuilderParams(
                email=f"{name}@photo.example.com",
                account_name=f"Cuenta de {name}",
                user_full_name=name.capitalize(),
                user_password="Password123!",
                confirmed=True,
            ),
        ).perform()
        headers, owner.user.tokens = create_new_auth_token(
            user_tokens=owner.user.tokens, uid=owner.user.uid
        )
        db_session.add(owner.user)
        await db_session.flush()
        return Person(owner.user, owner.account.id, headers.as_response_headers())

    return _person


async def _join(db_session, who: Person, account_id: int) -> AccountUser:
    membership = AccountUser(account_id=account_id, user_id=who.user.id, role=0)
    db_session.add(membership)
    await db_session.flush()
    return membership


async def _keep(db_session, who: Person, key: str) -> str:
    """The photo as it was saved before: whatever address the panel sent."""
    who.user.avatar_url = object_url(key)
    db_session.add(who.user)
    await db_session.flush()
    return who.user.avatar_url


def _route(link: str) -> str:
    """The link of the API as the proxy of the panel asks for it."""
    prefix = "/api/backend"
    assert link.startswith(f"{prefix}/api/v1/users/"), link
    return link.removeprefix(prefix)


def _phone_photo() -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "Telefono"  # the maker
    exif[0x8825] = {1: "S", 2: (34.0, 54.0, 0.0)}  # where it was taken
    out = io.BytesIO()
    Image.new("RGB", (3000, 2000), (200, 30, 30)).save(out, format="JPEG", exif=exif)
    return out.getvalue()


@respx.mock
async def test_a_photo_is_kept_small_and_shown_through_the_api(client, person):
    ana = await person("ana")
    put = respx.put(url__startswith=object_url("users/")).mock(return_value=httpx.Response(200))
    photo = _phone_photo()
    assert Image.open(io.BytesIO(photo)).getexif(), "the photo of the test says where it was taken"

    answer = await client.post(
        UPLOAD, headers=ana.headers, files={"file": ("IMG_1.jpg", photo, "image/jpeg")}
    )

    assert answer.status_code == 200, answer.text
    kept = put.calls.last.request
    assert f"/users/{ana.user.id}/avatar/" in kept.url.path
    with Image.open(io.BytesIO(kept.content)) as stored:
        assert stored.format == "JPEG" and max(stored.size) == 512
        assert not stored.getexif()
    link = answer.json()["data"]["avatar_url"]
    assert urlparse(ana.user.avatar_url).netloc not in answer.text

    respx.get(url__startswith=ana.user.avatar_url).mock(
        return_value=httpx.Response(200, content=kept.content)
    )
    shown = await client.get(_route(link), headers=ana.headers)
    assert shown.status_code == 200 and shown.content == kept.content
    assert shown.headers["content-type"] == "image/jpeg"


@respx.mock
async def test_what_is_not_a_picture_changes_nothing(client, db_session, person):
    ana = await person("ana")
    before = await _keep(db_session, ana, f"users/{ana.user.id}/avatar/1.jpg")

    answer = await client.post(
        UPLOAD, headers=ana.headers, files={"file": ("nota.jpg", b"hola", "image/jpeg")}
    )

    assert answer.status_code == 422
    assert answer.json()["code"] == "picture_unreadable"
    assert ana.user.avatar_url == before
    assert (await client.post(UPLOAD, files={"file": ("a.jpg", b"x")})).status_code == 401


@respx.mock
async def test_only_whoever_shares_an_account_sees_it(client, db_session, person):
    ana, beto, carla = [await person(name) for name in ("ana", "beto", "carla")]
    await _join(db_session, beto, ana.account_id)
    stored = await _keep(db_session, ana, f"users/{ana.user.id}/avatar/1.jpg")
    store = respx.get(url__startswith=stored).mock(return_value=httpx.Response(200, content=b"foto"))
    photo = f"/api/v1/users/{ana.user.id}/avatar"

    for who in (ana, beto):
        assert (await client.get(photo, headers=who.headers)).content == b"foto"
    asked = store.call_count
    assert (await client.get(photo, headers=carla.headers)).status_code == 404
    assert (await client.get(photo)).status_code == 401
    # Without a photo, and nobody at all.
    for user_id in (beto.user.id, 0):
        gone = await client.get(f"/api/v1/users/{user_id}/avatar", headers=ana.headers)
        assert gone.status_code == 404
    assert store.call_count == asked

    store.mock(return_value=httpx.Response(404))
    assert (await client.get(photo, headers=ana.headers)).status_code == 404

    # Nor a file that is not a picture.
    stored = await _keep(db_session, ana, f"accounts/{ana.account_id}/uploads/1/planilla.csv")
    respx.get(url__startswith=stored).mock(return_value=httpx.Response(200, content=b"x"))
    assert (await client.get(photo, headers=ana.headers)).status_code == 404


@respx.mock
async def test_a_photo_saved_before_is_seen_in_every_account_of_the_person(
    client, db_session, person
):
    """It was uploaded in one of their accounts, and nobody else in the other
    one is in it."""
    ana, beto = await person("ana"), await person("beto")
    await _join(db_session, ana, beto.account_id)
    stored = await _keep(db_session, ana, f"accounts/{ana.account_id}/uploads/1/yo.png")
    respx.get(url__startswith=stored).mock(return_value=httpx.Response(200, content=b"foto"))

    agents = (
        await client.get(f"/api/v1/accounts/{beto.account_id}/agents", headers=beto.headers)
    ).json()
    link = next(a["thumbnail"] for a in agents if a["id"] == ana.user.id)
    shown = await client.get(_route(link), headers=beto.headers)

    assert shown.content == b"foto" and shown.headers["content-type"] == "image/png"
    # The file itself is still only for its account.
    blob = f"/api/v1/accounts/{beto.account_id}/uploads/blob"
    theirs = await client.get(blob, params={"url": stored}, headers=beto.headers)
    assert theirs.status_code == 404


@respx.mock
async def test_nobody_gets_another_accounts_file_as_their_photo(client, db_session, person):
    """``PUT /profile`` takes any address, and some are easy to guess."""
    ana, beto = await person("ana"), await person("beto")
    store = respx.get(url__startswith=object_url("")).mock(
        return_value=httpx.Response(200, content=b"ajeno")
    )
    for key in (
        f"accounts/{beto.account_id}/contacts/7/avatar",
        f"accounts/{ana.account_id}/../{beto.account_id}/contacts/7/avatar",
        f"users/{beto.user.id}/avatar/1.jpg",
        f"users/{ana.user.id}/../{beto.user.id}/avatar/1.jpg",
        f"users/{ana.user.id}",
        "exports/todo.zip",
    ):
        saved = await client.put(
            "/api/v1/profile",
            headers=ana.headers,
            json={"profile": {"avatar_url": object_url(key)}},
        )
        link = saved.json()["data"]["avatar_url"]
        assert (await client.get(_route(link), headers=ana.headers)).status_code == 404, key
    assert not store.called


@respx.mock
async def test_leaving_the_account_takes_the_file_of_the_account_away(client, db_session, person):
    ana, beto = await person("ana"), await person("beto")
    joined = await _join(db_session, ana, beto.account_id)
    stored = await _keep(db_session, ana, f"accounts/{beto.account_id}/uploads/1/yo.png")
    respx.get(url__startswith=stored).mock(return_value=httpx.Response(200, content=b"foto"))
    photo = f"/api/v1/users/{ana.user.id}/avatar"
    assert (await client.get(photo, headers=ana.headers)).status_code == 200

    await db_session.delete(joined)
    await db_session.flush()

    for who in (ana, beto):
        assert (await client.get(photo, headers=who.headers)).status_code == 404


@respx.mock
async def test_an_email_signature_takes_a_photo_anybody_can_open(client, db_session, person):
    ana = await person("ana")
    signature = f"/api/v1/accounts/{ana.account_id}/email_signatures/personal"
    await client.put(signature, headers=ana.headers, json={"signature_html": "<p>{{foto}}</p>"})

    async def signed() -> tuple[str, str]:
        html = (await resolve_signatures(db_session, account_id=ana.account_id, user=ana.user)).user_html
        return html, (await client.get(signature, headers=ana.headers)).json()["photo_url"]

    stored = await _keep(db_session, ana, f"users/{ana.user.id}/avatar/1.jpg")
    respx.get(url__startswith=stored).mock(return_value=httpx.Response(200, content=b"foto"))
    html, url = await signed()
    assert f'<img src="{escape(url)}"' in html
    assert (await client.get(url.removeprefix(get_settings().app_base_url))).content == b"foto"

    # As it left the phone, it may say where it was taken: not for customers.
    await _keep(db_session, ana, f"accounts/{ana.account_id}/uploads/1/yo.jpg")
    assert await signed() == ("<p></p>", "")


async def test_a_new_photo_has_a_new_link_and_the_same_link_changes_nothing(
    client, db_session, person
):
    ana = await person("ana")
    links = []
    for n in (1, 2):
        kept = await _keep(db_session, ana, f"users/{ana.user.id}/avatar/{n}.jpg")
        profile = (await client.get("/api/v1/profile", headers=ana.headers)).json()["data"]
        links.append(profile["avatar_url"])
        # A client that saves the whole profile sends it back as it came, or
        # as it was when it was read.
        for link in links:
            await client.put(
                "/api/v1/profile",
                headers=ana.headers,
                json={"profile": {"name": "Ana", "avatar_url": link}},
            )
            assert ana.user.avatar_url == kept
    assert links[0] != links[1]
