"""The check `size`: a function, a file, and a task stay small enough to read and to undo.

    [size]
    function = 100     # lines of one function. 0 turns the rule off
    file = 800         # lines of one file of code
    task = 1500        # lines that one task changes in code, without tests and records

- function: a function that the change makes or makes longer is not over the limit. Python only: for another
  language the linter of the team holds the rule. A function at the top of the file or of a class counts, also
  inside an `if`, a `try`, or a `with` there. Two functions with one name (a getter and its setter) count each.
- file: a file over the limit does not grow. A file under the limit does not go over it. The lines are those that an
  editor shows: a file of 800 lines passes the limit 800, with or without an end of its last line.
- task: one task does not change more lines of code than the limit. A move of a file counts as no change. A larger
  change goes in parts: each part is its own task, so that a person can see what it does and a revert undoes one thing.

A limit is a signal, not the goal: the goal is code where one part changes for one reason. So the check never asks
to cut an old file into pieces. It looks only at what the change makes new or longer, and an administrator can change
each number. The limit of a task does not stop an administrator: a rename across the repository is their task.

One file can answer `function` and `file`: the hook after an edit asks them of the edited file (`early`), so that the
AI repairs it at once. `task` needs the whole change, and waits for `akasha check`."""

from __future__ import annotations

import ast
from pathlib import Path

from akasha import core, diff
from akasha.config import Team
from akasha.repo import names
from akasha.sheets import CODE
from akasha.task import outside

CHECK = "size"
SHOWN = 8


def _functions(text: str) -> dict[str, list[tuple[int, int, str]]]:
    """name with its classes -> (first line, lines, decorators) of each function of a Python file with that name. A
    function inside a function is part of the outer one. A function inside an `if`, a `try`, or a `with` of the file
    or of a class is a function of that place. One name can have more functions than one: a getter and its setter,
    the branches of an `if`. The decorators tell them apart."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return {}
    found: dict[str, list[tuple[int, int, str]]] = {}
    places: list[tuple[ast.AST, str]] = [(tree, "")]      # no recursion: a long expression is a deep tree
    while places:
        place, owner = places.pop()
        for node in ast.iter_child_nodes(place):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                size = (node.end_lineno or node.lineno) - node.lineno + 1
                role = " ".join(ast.unparse(decorator) for decorator in node.decorator_list)
                found.setdefault(owner + node.name, []).append((node.lineno, size, role))
            else:
                places.append((node, f"{owner}{node.name}." if isinstance(node, ast.ClassDef) else owner))
    return found


def _longer(now: dict[str, list[tuple[int, int, str]]], before: dict[str, list[tuple[int, int, str]]], limit: int) \
        -> list[tuple[int, str, int]]:
    """(first line, name, lines) of each function over the limit that the change makes or makes longer. Functions
    with one name stand against those of before in two steps. First those with the same decorators: the setter
    against the setter, so a setter that grows does not hide behind a getter that the change made shorter. Then the
    rest, the largest against the largest: an old long function that got a decorator is not new."""
    found = []
    for name, functions in now.items():
        old = sorted(before.get(name, []), key=lambda item: -item[1])
        rest = []
        for line, size, role in sorted(functions, key=lambda item: -item[1]):
            same = next((item for item in old if item[2] == role), None)
            if same is None:
                rest.append((line, size))
                continue
            old.remove(same)
            if size > limit and size > same[1]:
                found.append((line, name, size))
        for place, (line, size) in enumerate(rest):
            if size > limit and size > (old[place][1] if place < len(old) else 0):
                found.append((line, name, size))
    return sorted(found)


def lines_of(text: str) -> int:
    """The lines of a text, as an editor counts them: a last line counts with or without its end."""
    return text.count("\n") + (1 if text and not text.endswith("\n") else 0)


def _code(path: str, own: tuple[str, ...]) -> bool:
    return path.endswith(CODE) and not core.TEST.search(path) and outside(path, own)


def _of_file(team: Team, tree: Path, base: str, path: str) -> list[str]:
    """What the rules `file` and `function` say of one file of code."""
    try:
        text = (tree / path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    stops = []
    old = diff.at(tree, base, path)
    if team.size_file:
        now, before = lines_of(text), (lines_of(old) if old is not None else 0)
        if now > team.size_file and now > before:
            grew = f"this change makes it longer ({before} before)" if before > team.size_file else \
                "this change takes it over the limit" if old is not None else "it is new"
            stops.append(f"file — {path} has {now} lines, the limit is {team.size_file}, and {grew}. Put the new "
                         "code into a file of its own responsibility in the same area")
    if team.size_function and path.endswith(core.PY):
        for line, name, size in _longer(_functions(_python(_bytes(tree, path))),
                                        _functions(_python(diff.raw(tree, base, path))), team.size_function):
            stops.append(f"function — {path}:{line} {name} has {size} lines, and the limit is "
                         f"{team.size_function}. Extract the steps that have a name of their own; each one "
                         "does one thing")
    return stops


def _bytes(tree: Path, path: str) -> bytes | None:
    try:
        return (tree / path).read_bytes()
    except OSError:
        return None


def _python(source: bytes | None) -> str:
    """The text of a Python file as Python reads it, with the encoding that the file names (core.text_of): a text
    with a mark for each byte that is not UTF-8 does not parse, and its functions then have no limit. A file that
    has no text has no function to measure, and the rule `parse` of code.py names it."""
    return (core.text_of(source)[0] if source is not None else None) or ""


def early(team: Team, tree: Path, base: str, path: str, own: tuple[str, ...] = ()) -> list[str]:
    """What `function` and `file` say of one edited file, right after the edit."""
    if not (team.size_function or team.size_file) or not _code(path, own) or not (tree / path).is_file():
        return []
    return _of_file(team, tree, base, path)


def examine(team: Team, tree: Path, base: str, changed: list[str], own: tuple[str, ...] = (), admin: bool = False) \
        -> tuple[str, str, list[str]]:
    """The check: (PASS, FAIL, or NOT_NEEDED, what to do, the notes). `own`: the folders of the records of the task."""
    if not (team.size_function or team.size_file or team.size_task):
        return "NOT_NEEDED", "the team turned each limit of [size] off", []
    stops, notes = [], []
    for path in changed:
        if _code(path, own) and (tree / path).is_file():
            stops += _of_file(team, tree, base, path)
    if team.size_task:
        counted = {path: sum(count) for path, count in diff.counts(tree, base, renames=True).items()
                   if _code(path, own)}
        untracked = [path for path in names(tree, "ls-files", "--others", "--exclude-standard") if _code(path, own)]
        for path in untracked:
            try:
                counted.setdefault(path, lines_of((tree / path).read_text(encoding="utf-8", errors="replace")))
            except OSError:
                pass
        total = sum(counted.values())
        if total > team.size_task:
            line = (f"task — the change is {total} lines of code in {len(counted)} files, and one task is at most "
                    f"{team.size_task}. Land one part that works alone first, and make the next part a task of its "
                    "own: a person can then see what each one does, and a revert undoes one thing")
            (notes if admin else stops).append(("note — " if admin else "") + line)
    more = f"\n… and {len(stops) - SHOWN} more" if len(stops) > SHOWN else ""
    return ("FAIL" if stops else "PASS"), "\n".join(stops[:SHOWN]) + more, notes
