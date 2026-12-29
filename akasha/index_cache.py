"""Disposable, versioned syntax facts. No resolved edges or policy decisions live here."""

from __future__ import annotations

import hashlib
import json
import posixpath
from pathlib import Path

from akasha.repo import write_whole


def key(path: str, blob: str, text: str | None = None) -> str:
    if not blob:
        if text is None:
            return ""
        blob = "text:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
    return posixpath.splitext(path)[1] + ":" + blob


def _digest(files: dict) -> str:
    return hashlib.sha256(json.dumps(files, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def read(path: Path | None, reader: int) -> dict:
    if path is None or path.is_symlink():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        files = data["files"]
        if data["reader"] == reader and isinstance(files, dict) and data["digest"] == _digest(files):
            return files
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return {}


def save(path: Path | None, reader: int, files: dict) -> None:
    if path is None or path.is_symlink():
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"reader": reader, "files": files, "digest": _digest(files)}
        write_whole(path, json.dumps(data, ensure_ascii=False))
    except OSError:
        pass
