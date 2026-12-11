"""The check `rules`: the rules of the team itself, which one line or one file can break.

Akasha knows what holds for each product (code.py, ops.py, size.py). It cannot know that this team reads a table only
through a view, or sets a pause in one place. The team writes such a rule once, where the problem came up, as one
table of akasha.toml: no code, and each session after it meets the rule at the edit.

    [rules.raw-table]
    files = ["src/*.py"]                         # where the rule holds: * also matches /
    except = ["src/load/**"]                     # files where it does not hold
    pattern = '\\bfrom\\s+orders_raw\\b'            # a regular expression: a new line that matches it fails
    say = "Read the view orders: orders_raw has rows that are not ready to show"
    ok = "raw-ok"                                # a line with this word passes: the reason stands beside it

    [rules.typing-future]                        # a rule of the whole file has no pattern
    files = ["*.py"]
    with = ["if TYPE_CHECKING:"]                 # a file with each of these texts
    without = ["from __future__ import annotations"]     # and with none of these fails
    say = "Add `from __future__ import annotations` at the top: Python 3.13 and older read the annotations at once"

A rule with a pattern can have `with` and `without` too: it then holds only in such a file. `say` is for the AI that
broke the rule: tell what to do, and where the reason is. It can hold `{match}`, the text that matched, and `{line}`,
the start of the line.

The check looks only at what the change makes new: a line that the change adds, and a file that the change brings into
the state of a rule of the whole file. So a team turns a rule on in a repository that has old code, without a list of
the old problems. A line that is only a comment in the language of the file passes (comments.py): the code after
a comment on the same line does not, and in a file of a language that Akasha does not know, no line is a comment.
The hook after an edit asks the rules of the edited file (`early`), and `akasha check` asks them of the whole
change. A file larger than 1 MB is data: no rule reads it, and the check says so in a note."""

from __future__ import annotations

import re
from pathlib import Path

from akasha import comments, core, diff
from akasha.checks import matches
from akasha.config import Rule, Team
from akasha.task import outside

CHECK = "rules"
SHOWN = 8
LINE_SHOWN = 80


def held(team: Team, path: str) -> list[Rule]:
    """The rules that hold for the file, by its place."""
    return [rule for rule in team.rules if any(matches(path, item) for item in rule.files)
            and not any(matches(path, item) for item in rule.excepted)]


def _state(rule: Rule, text: str) -> bool:
    """The file has each text of `with`, and none of `without`."""
    return all(part in text for part in rule.needs) and not any(part in text for part in rule.lacks)


def _of_file(rules: list[Rule], path: str, text: str, old: str | None, added: list[tuple[int, str]]) -> list[str]:
    """What the rules say of one file: its text now, its text before the change, and its new lines."""
    found = []
    only: dict[int, str] | None = None          # the lines that are only a comment: read at the first line that hits
    for rule in rules:
        if not _state(rule, text):
            continue
        if not rule.pattern:
            if old is None or not _state(rule, old):
                found.append(f"{rule.name} — {path} {rule.say}")
            continue
        for at, line in added:
            hit = None if rule.ok and rule.ok in line else re.search(rule.pattern, line)
            if hit and only is None:
                only = comments.only(path, text)
            if hit and not comments.passes(only, at, line):
                said = rule.say.replace("{match}", hit.group(0)).replace("{line}", line.strip()[:LINE_SHOWN])
                found.append(f"{rule.name} — {path}:{at} {said}")
    return found


def _read(tree: Path, path: str) -> str | None:
    try:
        if core.too_large(tree, path):
            return None
        return (tree / path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _old(rules: list[Rule], tree: Path, base: str, path: str) -> str | None:
    """The text before the change: only a rule of the whole file reads it."""
    return diff.at(tree, base, path) if any(not rule.pattern for rule in rules) else None


def early(team: Team, tree: Path, base: str, path: str, own: tuple[str, ...] = ()) -> list[str]:
    """What the rules say of one edited file, right after the edit."""
    rules = held(team, path) if team.rules and outside(path, own) else []
    text = _read(tree, path) if rules else None
    if text is None:
        return []
    added = diff.of_file(tree, base, path) if any(rule.pattern for rule in rules) else []
    return _of_file(rules, path, text, _old(rules, tree, base, path), added)


def examine(team: Team, tree: Path, base: str, changed: list[str], own: tuple[str, ...] = ()) \
        -> tuple[str, str, list[str]]:
    """The check: (PASS, FAIL, or NOT_NEEDED, what to do, the notes). `own`: the folders of the records of the task."""
    if not team.rules:
        return "NOT_NEEDED", "the team has no rules of its own in [rules]", []
    asked = {path: rules for path in changed if outside(path, own) and (rules := held(team, path))}
    read = [path for path, rules in asked.items() if any(rule.pattern for rule in rules)]
    lines = diff.added(tree, base, read) if read else {}
    found: list[str] = []
    for path, rules in asked.items():
        text = _read(tree, path)
        if text is not None:
            found += _of_file(rules, path, text, _old(rules, tree, base, path), lines.get(path, []))
    more = f"\n… and {len(found) - SHOWN} more" if len(found) > SHOWN else ""
    notes = core.unread(tree, list(asked), "the rules of the team")
    return ("FAIL" if found else "PASS"), "\n".join(found[:SHOWN]) + more, notes
