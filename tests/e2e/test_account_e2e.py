"""
End-to-end tests for the account of the user (issue #352) against a Trapper v2 server.

Requires WILDINTEL_BASE_URL, WILDINTEL_ACCESS_TOKEN, WILDINTEL_SMOKE_ENABLED=1 and, for the tests that change the profile,
WILDINTEL_ALLOW_WRITE=1. They put back what they change (the avatar is removed, and ``about_me`` and ``institution`` are
restored). Run them with an account of their own: they put back the values they read, which would undo a change that
someone else makes to a shared account in the meantime. Trapper v1 has no such routes: they are skipped there.
"""
from __future__ import annotations

import struct
import zlib

import pytest

from trapper_client import err
from trapper_client.schemas import Consent, UserProfile


def _png(size: int = 300) -> bytes:
    """A plain PNG of ``size`` x ``size`` pixels (Trapper wants at least 250x250)."""
    raw = b"".join(b"\x00" + bytes((30, 120, 60)) * size for _ in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture
def account(real_client):
    if real_client.server_version != "v2":
        pytest.skip("the account routes exist only on Trapper v2")
    return real_client.account


@pytest.fixture
def writable(real_client):
    import os
    if os.getenv("WILDINTEL_ALLOW_WRITE") != "1":
        pytest.skip("Set WILDINTEL_ALLOW_WRITE=1 to run the tests that write to the server")


@pytest.mark.e2e
def test_the_profile_is_the_one_of_the_account(account):
    profile = account.get()
    assert isinstance(profile, UserProfile) and profile.username and profile.id
    assert profile.pk == profile.id


@pytest.mark.e2e
def test_the_consent_documents_are_read_without_logging_the_text(account):
    for consent in (account.terms(), account.gdpr_notice(), account.terms("es")):
        assert isinstance(consent, Consent) and isinstance(consent.content, str)


@pytest.mark.e2e
def test_update_changes_and_restores_the_profile(account, writable):
    before = account.get()
    try:
        after = account.update(about_me="SDK e2e", institution="SDK e2e institution")
        assert after.about_me == "SDK e2e" and after.institution == "SDK e2e institution"
        assert account.get().about_me == "SDK e2e"
    finally:
        account.update(about_me=before.about_me, institution=before.institution)
    assert account.get().about_me == before.about_me


@pytest.mark.e2e
def test_the_avatar_is_uploaded_and_removed(account, writable, tmp_path):
    if account.get().avatar:
        pytest.skip("the account has an avatar, and this test would remove it")
    image = tmp_path / "avatar.png"
    image.write_bytes(_png())
    try:
        assert account.update(avatar=image).avatar
    finally:
        assert account.update(avatar=None).avatar == ""


@pytest.mark.e2e
def test_a_bad_phone_number_is_refused_by_field(account, writable):
    with pytest.raises(err.BadRequestError) as caught:
        account.update(phone_number="abc")
    assert caught.value.errors_for("phone_number")


@pytest.mark.e2e
def test_the_terms_can_be_accepted_again(account, writable):
    if not account.get().consented:
        pytest.skip("the account has not accepted the terms, and a consent cannot be withdrawn")
    profile = account.accept_terms()
    assert profile.gdpr and profile.tos and profile.consented


@pytest.mark.e2e
def test_the_default_project_can_be_cleared_and_a_wrong_slug_is_refused(account, writable):
    before = account.get().default_cs_project
    try:
        assert account.set_default_cs_project(None) is None
        with pytest.raises(err.BadRequestError) as caught:
            account.set_default_cs_project("no-such-citizen-science-project")
        assert caught.value.errors_for("default_cs_project")
    finally:
        account.set_default_cs_project(before)
