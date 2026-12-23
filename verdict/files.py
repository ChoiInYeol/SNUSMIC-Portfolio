"""File writes that other processes never see half done: append under a lock, publish once, replace whole."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


def _lock(fd: int, release: bool = False) -> None:
    """Exclusive advisory lock on the whole file (POSIX flock) or on its first byte (Windows).

    Windows emulates O_APPEND as seek-then-write, so concurrent appenders interleave without a lock.
    """
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)  # msvcrt locks from the current position
        if release:
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            return
        for _ in range(60):  # each LK_LOCK attempt already retries for ~10 s
            try:
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                return
            except OSError:
                continue
        raise TimeoutError("could not lock append target")
    import fcntl
    fcntl.flock(fd, fcntl.LOCK_UN if release else fcntl.LOCK_EX)


def append_block(path: Path, data: bytes) -> None:
    """Append `data` as one locked O_APPEND write, so concurrent writers never interleave blocks."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o644)
    try:
        _lock(fd)
        try:
            if os.write(fd, data) != len(data):
                raise OSError(f"short append to {path}")
            os.fsync(fd)
        finally:
            _lock(fd, release=True)
    finally:
        os.close(fd)


def publish_new(path: Path, data: bytes) -> None:
    """Create `path` with `data` atomically; FileExistsError if it exists (never overwrites)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.link(tmp, path)  # atomic, and fails instead of replacing an existing file
    finally:
        os.unlink(tmp)


def replace_atomic(path: Path, write) -> None:
    """Write via `write(fileobj)` to a unique temp file in the same directory, then os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            write(fh)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
