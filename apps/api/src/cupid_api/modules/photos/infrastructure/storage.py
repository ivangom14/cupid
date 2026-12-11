"""Local-disk `ObjectStorage`: `<root>/photos/<2 hex>/<key>/<variant>.webp`.

Keys are random (`secrets.token_hex(16)`) and validated on every call, so no user-supplied string
ever reaches the file system. Writes go to a temporary file in the same directory, are fsynced and
moved with `os.replace` (readers see the whole object or nothing). Directories are 0700, files 0600.
"""

import contextlib
import os
import re
import secrets
import shutil
from collections.abc import Iterator
from pathlib import Path

from cupid_api.modules.profiles.domain.catalog import PhotoVariant

KEY_PATTERN = re.compile(r"^[0-9a-f]{32}$")


def new_storage_key() -> str:
    return secrets.token_hex(16)


class LocalFileStorage:
    def __init__(self, root: Path) -> None:
        self._root = root

    # ---- paths (never exposed outside this class)
    @staticmethod
    def _check(key: str) -> None:
        if not KEY_PATTERN.fullmatch(key):
            msg = "invalid storage key"
            raise ValueError(msg)

    def _dir(self, key: str) -> Path:
        self._check(key)
        return self._root / "photos" / key[:2] / key

    def _file(self, key: str, variant: PhotoVariant) -> Path:
        return self._dir(key) / f"{PhotoVariant(variant).value}.webp"

    @staticmethod
    def _mkdir(path: Path) -> None:
        for directory in reversed([path, *path.parents]):
            if directory.exists():
                continue
            with contextlib.suppress(FileExistsError):
                directory.mkdir(mode=0o700)
            if directory.is_dir():  # `mkdir(mode=)` is masked by the umask: be explicit
                directory.chmod(0o700)
            if directory == Path(directory.anchor):
                break

    # ---- port
    def put_atomic(self, key: str, variant: PhotoVariant, data: bytes) -> None:
        target = self._file(key, variant)
        self._mkdir(target.parent)
        tmp = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, target)
        except BaseException:
            with contextlib.suppress(OSError):
                tmp.unlink()
            raise
        self._fsync_dir(target.parent)

    @staticmethod
    def _fsync_dir(directory: Path) -> None:
        with contextlib.suppress(OSError):
            fd = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)

    def open(self, key: str, variant: PhotoVariant) -> bytes | None:
        try:
            return self._file(key, variant).read_bytes()
        except FileNotFoundError:
            return None

    def exists(self, key: str, variant: PhotoVariant) -> bool:
        return self._file(key, variant).is_file()

    def delete(self, key: str) -> None:
        directory = self._dir(key)
        shutil.rmtree(directory, ignore_errors=False) if directory.exists() else None
        with contextlib.suppress(OSError):  # the prefix directory goes when empty
            directory.parent.rmdir()

    def iter_keys(self) -> Iterator[tuple[str, float]]:
        base = self._root / "photos"
        if not base.is_dir():
            return
        for prefix in sorted(base.iterdir()):
            if not prefix.is_dir():
                continue
            for entry in sorted(prefix.iterdir()):
                if entry.is_dir() and KEY_PATTERN.fullmatch(entry.name):
                    try:
                        newest = max(
                            [entry.stat().st_mtime, *(f.stat().st_mtime for f in entry.iterdir())]
                        )
                    except FileNotFoundError:  # raced with a deletion
                        continue
                    yield entry.name, newest
