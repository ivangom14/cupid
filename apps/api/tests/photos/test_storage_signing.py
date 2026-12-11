"""Unit tests: local storage (keys, permissions, atomicity) and URL signing."""

import os
import stat
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from cupid_api.modules.photos.application.signing import MediaUrlSigner
from cupid_api.modules.photos.infrastructure.storage import LocalFileStorage, new_storage_key
from cupid_api.modules.profiles.domain.catalog import PhotoVariant

FULL, THUMB = PhotoVariant.FULL, PhotoVariant.THUMB


def test_keys_are_random_hex() -> None:
    keys = {new_storage_key() for _ in range(200)}
    assert len(keys) == 200
    assert all(len(k) == 32 and set(k) <= set("0123456789abcdef") for k in keys)


@pytest.mark.parametrize(
    "bad",
    ["../etc/passwd", "a" * 31, "a" * 33, "A" * 32, "a" * 31 + "/", "", "a" * 30 + "..", "é" * 32],
)
def test_invalid_keys_never_touch_the_file_system(tmp_path: Path, bad: str) -> None:
    storage = LocalFileStorage(tmp_path)
    for call in (
        lambda: storage.put_atomic(bad, FULL, b"x"),
        lambda: storage.open(bad, FULL),
        lambda: storage.exists(bad, FULL),
        lambda: storage.delete(bad),
    ):
        with pytest.raises(ValueError, match="invalid storage key"):
            call()
    assert list(tmp_path.iterdir()) == []


def test_layout_permissions_and_atomic_overwrite(tmp_path: Path) -> None:
    root = tmp_path / "media"
    storage = LocalFileStorage(root)
    key = new_storage_key()
    storage.put_atomic(key, FULL, b"one")
    storage.put_atomic(key, THUMB, b"t")
    target = root / "photos" / key[:2] / key / "full.webp"
    assert target.read_bytes() == b"one"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    for directory in (root, root / "photos", root / "photos" / key[:2], target.parent):
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    storage.put_atomic(key, FULL, b"two")
    assert storage.open(key, FULL) == b"two"
    assert sorted(p.name for p in target.parent.iterdir()) == [
        "full.webp",
        "thumb.webp",
    ]  # no temp files
    assert storage.exists(key, THUMB)
    assert storage.open(new_storage_key(), FULL) is None


def test_failed_write_leaves_no_partial_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    storage = LocalFileStorage(tmp_path)
    key = new_storage_key()
    storage.put_atomic(key, FULL, b"original")

    def boom(*a: object, **k: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="disk full"):
        storage.put_atomic(key, FULL, b"new")
    monkeypatch.undo()
    assert storage.open(key, FULL) == b"original"
    assert [p.name for p in (tmp_path / "photos" / key[:2] / key).iterdir()] == ["full.webp"]


def test_delete_is_idempotent_and_iter_keys(tmp_path: Path) -> None:
    storage = LocalFileStorage(tmp_path)
    assert list(storage.iter_keys()) == []
    a, b = new_storage_key(), new_storage_key()
    storage.put_atomic(a, FULL, b"1")
    storage.put_atomic(b, FULL, b"2")
    (tmp_path / "photos" / "zz").mkdir()
    (tmp_path / "photos" / "zz" / "not-a-key").mkdir()  # ignored
    assert sorted(k for k, _ in storage.iter_keys()) == sorted([a, b])
    storage.delete(a)
    storage.delete(a)
    assert storage.open(a, FULL) is None
    assert [k for k, _ in storage.iter_keys()] == [b]


NOW = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)


def test_signer_roundtrip_and_tampering() -> None:
    signer = MediaUrlSigner(b"k" * 32, 21600)
    pid = uuid.uuid4()
    exp = int(signer.expires_at(NOW).timestamp())
    sig = signer.sign(pid, FULL, NOW).split("sig=")[1]
    assert signer.verify(pid, FULL, exp, sig, NOW)
    assert not signer.verify(pid, THUMB, exp, sig, NOW)
    assert not signer.verify(uuid.uuid4(), FULL, exp, sig, NOW)
    assert not signer.verify(pid, FULL, exp + 1, sig, NOW)
    assert not signer.verify(pid, FULL, exp, "", NOW)
    assert not signer.verify(pid, FULL, exp, "é" * 64, NOW)
    assert not signer.verify(pid, FULL, exp, sig, NOW + timedelta(seconds=21600 + 1))
    assert not MediaUrlSigner(b"x" * 32, 21600).verify(pid, FULL, exp, sig, NOW)
    # far-future expiry is refused even with a valid signature
    far = int((NOW + timedelta(days=30)).timestamp())
    forged = MediaUrlSigner(b"k" * 32, 21600)._mac(pid, FULL, far)
    assert not signer.verify(pid, FULL, far, forged, NOW)


def test_expiry_alignment() -> None:
    signer = MediaUrlSigner(b"k" * 32, 21600)
    seen = {signer.expires_at(NOW + timedelta(seconds=s)) for s in range(0, 600, 30)}
    assert len(seen) == 1  # stable inside an interval (cacheable)
    for offset in range(0, 86400, 1800):
        at = NOW + timedelta(seconds=offset)
        remaining = (signer.expires_at(at) - at).total_seconds()
        assert 10800 < remaining <= 21600
