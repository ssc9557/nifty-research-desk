"""Atomic cache writes that stay safe when readers overlap writers."""
from __future__ import annotations

import os
import tempfile
import threading
import time
from pathlib import Path

LOCK = threading.RLock()


def replace_with_retry(tmp: Path, dest: Path) -> None:
    last_error: Exception | None = None
    for _ in range(8):
        try:
            os.replace(tmp, dest)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05)
    if last_error is not None:
        raise last_error


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        replace_with_retry(tmp, path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
