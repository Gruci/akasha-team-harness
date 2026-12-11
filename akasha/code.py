"""The check `code`: what a machine sees in one Python file before the file runs.

    [code]
    on = ["nested", "any"]             # rules of the style of a team: Akasha asks them only when the team names them
    off = ["undefined"]                # rules that the team does not use
    allow = ["nested: src/cli/**"]     # one rule does not hold for some files

| Rule | It fails when | Why |
| parse | a changed file does not parse any more | Each rule that reads the code skips such a file without a word, so a change passes that nobody examined |
| undefined | the change leaves a name in capitals that the file does not define or import | A rename or a delete missed one use. The import of the file passes, and the line fails when it runs |
| header | the first line of a file is a comment that starts with the path of a Python file, and it is not the path of this file | The file moved, and the comment sends the next reader to the old place |
| nested | the change makes a function inside a function (only with `on`) | No test and no other caller reaches the inner function |
| any | a new line gives the type `Any` (only with `on`) | The type check sees nothing of that value |

It looks only at what the change makes new: a file that did not parse before, a name that was undefined before, and a
function that was inside another before pass. A test file has only the rules `parse` and `header`. The rule `undefined` reads only
names in capitals, the names of the constants of a module: so it never takes a local name for a missing one. It says
nothing of a file that makes names while it runs (`from x import *`, `globals()`, `vars()` without an argument).

The rule `parse` reads the bytes of the file, as Python reads a file: a file that is not UTF-8 and names no other
encoding does not parse, also when the wrong byte is in a comment. The rule `nested` knows an old function inside a
function by its place (its classes and the functions around it), and after a move by its text: so the class of an
old one can get a new name, and a new one with the name of an old one does not pass.

One file can answer each rule: the hook after an edit asks them of the edited file (`early`), so that the AI repairs
it at once. The Python that runs Akasha reads the file: a file with newer syntax than this Python does not parse here,
and the message names the version. A file larger than 1 MB is data: no rule reads it, and the check says so in a
note."""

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
# A first line that names a path: `# src/orders/export.py`. An address is no path. With a text after the path, only
# the usual letters of a path count: `# rate(lib/rates.py) — the rates` names no path
HEADER = re.compile(r"#\s*(?:(?!\S*://)(\S+/\S+\.py)\s*$|((?:[\w.-]+/)+[\w.-]+\.py)(?![\w./-]))")
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def on(team: Team) -> tuple[str, ...]:
    """The rules that the team asks."""
    return tuple(rule for rule in CODE_RULES if rule not in team.code_off
                 and (rule not in CODE_STYLE or rule in team.code_on))


def _allowed(team: Team, rule: str, path: str) -> bool:
    return any(name == rule and matches(path, item) for name, item in team.code_allow)


def _tree(source: bytes | None) -> tuple[ast.Module | None, str]:
    """The syntax tree of the bytes of a file, or why it has none. An older Python that parses bytes itself does not
    see a wrong byte in a comment, and still imports no such file: so Akasha makes the text first (core.text_of)."""
    if source is None:
        return None, ""
    text, why = core.text_of(source)
    if text is None:
        return None, why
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
    # `vars(x)` gives the names of x, and makes none in this file: only `vars()` without an argument is the file itself
    reads = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call) and (node.args or node.keywords)
             and isinstance(node.func, ast.Name) and node.func.id == "vars"}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if any(alias.name == "*" for alias in node.names):
                return None
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load) and node.id in DYNAMIC and id(node) not in reads:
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


def _header(source: bytes | None, path: str) -> str:
    """The path that the first line names, when it is another one than the path of the file."""
    first = source.split(b"\n", 1)[0].decode("utf-8", errors="replace").lstrip("\ufeff").rstrip("\r") if source else ""
    named = HEADER.match(first)
    found = (named.group(1) or named.group(2)) if named else ""
    return found if found != path else ""


def _nested(tree: ast.Module | None) -> list[tuple[str, ast.AST]]:
    """(its place, the function) of each function inside a function, in the order of the lines. The place is the
    classes and the functions around it, then its name: "Orders.export > row". The nearest function around it is
    the outer one, so a function three deep counts once."""
    found = []
    places = [(tree, (), False)] if tree is not None else []      # no recursion: a long expression is a deep tree
    while places:
        place, around, inside = places.pop()
        for node in ast.iter_child_nodes(place):
            if isinstance(node, FUNCTIONS):
                if inside:
                    found.append((f"{'.'.join(around)} > {node.name}", node))
                places.append((node, around + (node.name,), True))
            else:
                places.append((node, around + (node.name,) if isinstance(node, ast.ClassDef) else around, inside))
    return sorted(found, key=lambda item: item[1].lineno)


def _same(one: ast.AST, other: ast.AST) -> bool:
    """True when two functions have the same text, without their lines."""
    try:
        return ast.dump(one) == ast.dump(other)
    except RecursionError:
        return False                                  # a tree too deep to compare: the function counts as new


def _made(before: list[tuple[str, ast.AST]], now: list[tuple[str, ast.AST]]) -> list[tuple[str, int]]:
    """(its place, its line) of each function inside a function that the change makes. One of before is not new: one
    in the same place, and then one with the same text that left its place (its class or its outer function got a
    new name, or it moved). A second class that gets the names of an old one has another place and another text
    than what left, so it is new."""
    places = [place for place, _node in before]
    rest = []
    for place, node in now:
        if place in places:
            places.remove(place)
        else:
            rest.append((place, node))
    places = [place for place, _node in now]
    left = []
    for place, node in before:
        if place in places:
            places.remove(place)
        else:
            left.append(node)
    found = []
    for place, node in rest:
        moved = next((old for old in left if _same(old, node)), None)
        if moved is None:
            found.append((place, node.lineno))
        else:
            left.remove(moved)
    return found


def _any(tree: ast.Module, added: set[int]) -> list[int]:
    """The new lines that give the type Any."""
    return sorted({node.lineno for node in ast.walk(tree)
                   if isinstance(node, (ast.Name, ast.Attribute)) and node.lineno in added
                   and (node.id if isinstance(node, ast.Name) else node.attr) == "Any"})


def _of_file(team: Team, rules: tuple[str, ...], path: str, text: bytes, old: bytes | None, added: set[int]) \
        -> list[str]:
    """What the rules say of one Python file: its bytes now, its bytes before the change, and its new lines."""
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
        found += [f"nested — {path}:{line} {place} is a function inside a function. No test and no other caller "
                  "reaches it: move it to the top of the file, and pass what it needs as arguments"
                  for place, line in _made(_nested(before), _nested(tree))]
    if "any" in rules and added and not _allowed(team, "any", path):
        found += [f"any — {path}:{line} gives the type Any, and the type check then sees nothing of the value. Name "
                  "the real type" for line in _any(tree, added)]
    return found


def _python(path: str, own: tuple[str, ...]) -> bool:
    return path.endswith(core.PY) and outside(path, own)


def _read(tree: Path, path: str) -> bytes | None:
    """The bytes of the file, or None for a file that is larger than core.BIGGEST or is not there."""
    try:
        return None if core.too_large(tree, path) else (tree / path).read_bytes()
    except OSError:
        return None


def early(team: Team, tree: Path, base: str, path: str, own: tuple[str, ...] = ()) -> list[str]:
    """What the rules say of one edited file, right after the edit."""
    rules = on(team)
    text = _read(tree, path) if rules and _python(path, own) else None
    if text is None:
        return []
    added = {at for at, _text in diff.of_file(tree, base, path)} if "any" in rules else set()
    return _of_file(team, rules, path, text, diff.raw(tree, base, path), added)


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
            found += _of_file(team, rules, path, text, diff.raw(tree, base, path),
                              {at for at, _text in lines.get(path, [])})
    more = f"\n… and {len(found) - SHOWN} more" if len(found) > SHOWN else ""
    notes = core.unread(tree, files, "the rules of the code")
    return ("FAIL" if found else "PASS"), "\n".join(found[:SHOWN]) + more, notes
