"""The check `code`: what a machine sees in one Python file before the file runs.

    [code]
    on = ["nested", "any"]             # rules of the style of a team: Akasha asks them only when the team names them
    off = ["undefined"]                # rules that the team does not use
    allow = ["nested: src/cli/**"]     # one rule does not hold for some files

| Rule | It fails when | Why |
| parse | a changed file does not parse any more | Each rule that reads the code skips such a file without a word, so a change passes that nobody examined |
| undefined | the change leaves a name in capitals that the file does not define or import | A rename or a delete missed one use. The import of the file passes, and the line fails when it runs |
| header | the first line of a file is a comment with the path of a Python file, and it is not the path of this file | The file moved, and the comment sends the next reader to the old place |
| nested | the change makes a function inside a function (only with `on`) | No test and no other caller reaches the inner function |
| any | a new line gives the type `Any` (only with `on`) | The type check sees nothing of that value |

It looks only at what the change makes new: a file that did not parse before, a name that was undefined before, and a
function that was inside another before pass. A test file has only the rules `parse` and `header`. The rule `undefined` reads only
names in capitals, the names of the constants of a module: so it never takes a local name for a missing one. It says
nothing of a file that makes names while it runs (`from x import *`, `globals()`).

One file can answer each rule: the hook after an edit asks them of the edited file (`early`), so that the AI repairs
it at once. The Python that runs Akasha reads the file: a file with newer syntax than this Python does not parse here,
and the message names the version."""

from __future__ import annotations

import ast
import builtins
import re
import sys
from pathlib import Path

from akasha import core, diff
from akasha.checks import matches
from akasha.config import CODE_RULES, CODE_STYLE, Team
from akasha.task import outside

CHECK = "code"
SHOWN = 8
DYNAMIC = ("globals", "locals", "vars", "exec", "eval")      # a file that calls one of them can make any name
HEADER = re.compile(r"#\s*(\S+/\S+\.py)\s*$")                # a first line that names a path: `# src/orders/export.py`


def on(team: Team) -> tuple[str, ...]:
    """The rules that the team asks."""
    return tuple(rule for rule in CODE_RULES if rule not in team.code_off
                 and (rule not in CODE_STYLE or rule in team.code_on))


def _allowed(team: Team, rule: str, path: str) -> bool:
    return any(name == rule and matches(path, item) for name, item in team.code_allow)


def _tree(text: str | None) -> tuple[ast.Module | None, str]:
    """The syntax tree of a text, or why it has none."""
    if text is None:
        return None, ""
    try:
        return ast.parse(text), ""
    except SyntaxError as error:
        return None, f"line {error.lineno or 1}: {error.msg}"
    except (ValueError, RecursionError) as error:
        return None, str(error)


def _bound(tree: ast.Module) -> set[str] | None:
    """Each name that the file can give a value: an import, a definition, an assignment, an argument. None when the
    file makes names while it runs."""
    names = set(dir(builtins))
    params = tuple(kind for kind in (getattr(ast, name, None) for name in ("TypeVar", "ParamSpec", "TypeVarTuple"))
                   if kind is not None)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if any(alias.name == "*" for alias in node.names):
                return None
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load) and node.id in DYNAMIC:
                return None
            if not isinstance(node.ctx, ast.Load):
                names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names.update(node.names)
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            names.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            names.add(node.rest)
        elif params and isinstance(node, params):
            names.add(node.name)
    return names


def _undefined(tree: ast.Module | None) -> dict[str, int]:
    """name -> the first line that reads it, for each name in capitals that the file gives no value."""
    bound = _bound(tree) if tree is not None else None
    if bound is None:
        return {}
    found: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in bound and \
                node.id.lstrip("_").isupper():
            found[node.id] = min(node.lineno, found.get(node.id, node.lineno))
    return found


def _header(text: str | None, path: str) -> str:
    """The path that the first line names, when it is another one than the path of the file."""
    named = HEADER.match(text.split("\n", 1)[0].rstrip("\r")) if text else None
    return named.group(1) if named and named.group(1) != path else ""


def _nested(tree: ast.Module | None) -> dict[str, int]:
    """"outer > inner" -> the line of the inner one, for each function inside a function."""
    found: dict[str, int] = {}
    for node in ast.walk(tree) if tree is not None else ():
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for part in node.body:
                for inner in ast.walk(part):
                    if isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        found.setdefault(f"{node.name} > {inner.name}", inner.lineno)
    return found


def _any(tree: ast.Module, added: set[int]) -> list[int]:
    """The new lines that give the type Any."""
    return sorted({node.lineno for node in ast.walk(tree)
                   if isinstance(node, (ast.Name, ast.Attribute)) and node.lineno in added
                   and (node.id if isinstance(node, ast.Name) else node.attr) == "Any"})


def _of_file(team: Team, rules: tuple[str, ...], path: str, text: str, old: str | None, added: set[int]) -> list[str]:
    """What the rules say of one Python file: its text now, its text before the change, and its new lines."""
    tree, why = _tree(text)
    before, _why = _tree(old)
    if tree is None:
        broke = old is None or before is not None      # a file that did not parse before is not of this change
        if "parse" in rules and broke and not _allowed(team, "parse", path):
            version = ".".join(str(part) for part in sys.version_info[:2])
            return [f"parse — {path} does not parse ({why}; Python {version} read it). Each rule that reads the code "
                    "skips this file: repair the syntax first"]
        return []
    found = []
    if "header" in rules and _header(text, path) and not _header(old, path) and not _allowed(team, "header", path):
        found.append(f"header — {path}:1 the first line names {_header(text, path)}, and the file is {path}. Write "
                     "the path that the file has now")
    if core.TEST.search(path):
        return found
    if "undefined" in rules and not _allowed(team, "undefined", path):
        known = _undefined(before)
        found += [f"undefined — {path}:{line} reads {name}, and the file does not define or import it. A rename or "
                  "a delete missed this use: the line fails when it runs. Give it the new name, or import it"
                  for name, line in sorted(_undefined(tree).items(), key=lambda item: item[1]) if name not in known]
    if "nested" in rules and not _allowed(team, "nested", path):
        known = _nested(before)
        found += [f"nested — {path}:{line} {pair} is a function inside a function. No test and no other caller "
                  "reaches it: move it to the top of the file, and pass what it needs as arguments"
                  for pair, line in sorted(_nested(tree).items(), key=lambda item: item[1]) if pair not in known]
    if "any" in rules and added and not _allowed(team, "any", path):
        found += [f"any — {path}:{line} gives the type Any, and the type check then sees nothing of the value. Name "
                  "the real type" for line in _any(tree, added)]
    return found


def _python(path: str, own: tuple[str, ...]) -> bool:
    return path.endswith(core.PY) and outside(path, own)


def _read(tree: Path, path: str) -> str | None:
    try:
        if (tree / path).stat().st_size > core.BIGGEST:
            return None
        return (tree / path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def early(team: Team, tree: Path, base: str, path: str, own: tuple[str, ...] = ()) -> list[str]:
    """What the rules say of one edited file, right after the edit."""
    rules = on(team)
    text = _read(tree, path) if rules and _python(path, own) else None
    if text is None:
        return []
    added = {at for at, _text in diff.of_file(tree, base, path)} if "any" in rules else set()
    return _of_file(team, rules, path, text, diff.at(tree, base, path), added)


def examine(team: Team, tree: Path, base: str, changed: list[str], own: tuple[str, ...] = ()) \
        -> tuple[str, str, list[str]]:
    """The check: (PASS, FAIL, or NOT_NEEDED, what to do, the notes). `own`: the folders of the records of the task."""
    rules = on(team)
    if not rules:
        return "NOT_NEEDED", "the team turned each rule of [code] off", []
    files = [path for path in changed if _python(path, own)]
    lines = diff.added(tree, base, files) if "any" in rules and files else {}
    found: list[str] = []
    for path in files:
        text = _read(tree, path)
        if text is not None:
            found += _of_file(team, rules, path, text, diff.at(tree, base, path),
                              {at for at, _text in lines.get(path, [])})
    more = f"\n… and {len(found) - SHOWN} more" if len(found) > SHOWN else ""
    return ("FAIL" if found else "PASS"), "\n".join(found[:SHOWN]) + more, []
