"""The lines that a change adds. The checks of the product (sheets.py, ops.py, size.py, code.py) look only at what a
change makes new, so that a repository with old code can turn each rule on."""

from __future__ import annotations

import difflib
import re
from functools import lru_cache
from pathlib import Path

from akasha.repo import batches, git, git_bytes

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
LONG = 3000                    # lines: git compares a longer file


def added(tree: Path, base: str, paths: list[str]) -> dict[str, list[tuple[int, str]]]:
    """path -> the lines that the work copy has and the base commit does not: (line number, text). One process of
    git reads the files of one command line. A binary file has no lines."""
    lines: list[str] = []
    for part in batches(paths):
        done = git(tree, "-c", "core.quotePath=false", "diff", "-U0", "--no-renames", "--no-color", base, "--", *part)
        if done.returncode:
            raise RuntimeError(f"git diff failed: {done.stderr.strip()[:300]}")
        lines += done.stdout.splitlines()
    found: dict[str, list[tuple[int, str]]] = {}
    path, at = "", 0
    for line in lines:
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
            continue
        hunk = HUNK.match(line)
        if hunk:
            at = int(hunk.group(1))
        elif path and line.startswith("+"):
            found.setdefault(path, []).append((at, line[1:]))
            at += 1
    return found


@lru_cache(maxsize=2048)
def raw(tree: Path, commit: str, path: str) -> bytes | None:
    """The bytes of a file at a commit, or None when the commit does not have it. Several checks ask for the same
    file: git reads it once. The check `code` parses the bytes: a text with a replaced byte can parse where the file
    does not."""
    shown = git_bytes(tree, "show", f"{commit}:{path}")
    return shown.stdout if shown.returncode == 0 else None


@lru_cache(maxsize=2048)
def at(tree: Path, commit: str, path: str) -> str | None:
    """The text of a file at a commit, or None when the commit does not have it. Each end of a line is one `\n`,
    as Python reads a text."""
    data = raw(tree, commit, path)
    return None if data is None else data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def of_file(tree: Path, base: str, path: str) -> list[tuple[int, str]]:
    """The lines that one file of the work copy has and the base commit does not, right after an edit. A new file is
    not in the index then, and `git diff` does not show it: each of its lines is new. The hook runs after each edit,
    so it starts git only for the text at the base commit (`at`), and compares the lines here."""
    try:
        now = (tree / path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    old = at(tree, base, path)
    if old is None:
        return list(enumerate(now, 1))
    before = old.splitlines()
    if max(len(now), len(before)) > LONG:
        return added(tree, base, [path]).get(path, [])
    found = []
    for kind, _from, _to, start, end in difflib.SequenceMatcher(None, before, now, autojunk=False).get_opcodes():
        if kind in ("insert", "replace"):
            found += [(line + 1, now[line]) for line in range(start, end)]
    return found


def counts(tree: Path, base: str, renames: bool = False) -> dict[str, tuple[int, int]]:
    """path -> (added lines, deleted lines) of each file that the work copy changed since the base commit. A binary
    file counts as (0, 0). `renames`: a file that moved counts only the lines that changed in it, under its new
    path."""
    done = git(tree, "-c", "core.quotePath=false", "diff", "--numstat", "-z", "-M" if renames else "--no-renames", base)
    if done.returncode:
        raise RuntimeError(f"git diff failed: {done.stderr.strip()[:300]}")
    found = {}
    items = done.stdout.split("\0")
    at = 0
    while at < len(items):
        parts = items[at].split("\t")
        at += 1
        if len(parts) != 3:
            continue
        path = parts[2]
        if not path and at + 1 < len(items):          # a move: the old path and the new path follow
            path, at = items[at + 1], at + 2
        found[path] = (int(parts[0]) if parts[0].isdigit() else 0, int(parts[1]) if parts[1].isdigit() else 0)
    return found
