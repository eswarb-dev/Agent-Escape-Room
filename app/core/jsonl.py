"""Cross-platform serialized JSONL appends for small synthetic audit/state records."""

import json
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from typing import TextIO


@contextmanager
def _exclusive_file_lock(stream: TextIO) -> Iterator[None]:
    """Use a one-byte OS lock on Windows or flock on POSIX systems."""
    stream.flush()
    if os.name == "nt":
        import msvcrt

        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)  # type: ignore[attr-defined]
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)  # type: ignore[attr-defined]


def append_jsonl(path: Path, value: Mapping[str, object], lock: Lock) -> None:
    """Append one complete JSON line with thread and process serialization."""
    encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":")) + "\n"
    with lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a+", encoding="utf-8", newline="\n") as stream:
            with _exclusive_file_lock(stream):
                stream.seek(0, os.SEEK_END)
                stream.write(encoded)
                stream.flush()
