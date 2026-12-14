"""The proof of a task: each rule and each value that the person approved has a test.

The preview names its rules and its values by a key (spec.py). A test tells which one it proves, in a comment:

    # akasha: rule=csv-filter
    def test_the_csv_keeps_the_filter(): ...

    // akasha: value=total-amount, rule=empty-list

The check `proof` fails for each key of the preview without such a mark in a test file of the work copy. It sees
that the test is there. The checks of the team run it, and the reviewer of the result judges that it proves the rule:
its expected value is the example of the preview, not what the new code gives.

A task without a preview has no keys, so the check is NOT_NEEDED: a quick task, an agent task, and a task without a
screen. To add a test never needs a new approval: a test changes nothing that the person approved."""

from __future__ import annotations

import posixpath
import re
from pathlib import Path

from akasha import core, spec
from akasha.repo import _without, git

CHECK = "proof"
MARK = re.compile(r"akasha:\s*((?:rule|value)\s*=\s*[\w.\-]+(?:\s*,\s*(?:rule|value)\s*=\s*[\w.\-]+)*)", re.I)
PAIR = re.compile(r"(rule|value)\s*=\s*([\w.\-]+)", re.I)
SHOWN = 8
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")
_TEST_WORDS = {"test", "tests", "spec", "specs"}
Marks = dict[tuple[str, str], list[str]]


def keys(preview: str) -> tuple[list[str], list[str]]:
    """The keys of the rules and of the values of a preview."""
    text = spec.plain(preview)
    body = spec._box(text, "rules")
    return (list(spec._rows(body, "data-akasha-rule")) if body is not None else []), spec.shown(text)


def is_test(path: str) -> bool:
    """Test paths of the import graph, or a word in a name like OrderTest.java, order_test.go or order.spec.ts."""
    stem = posixpath.splitext(posixpath.basename(path))[0]
    return bool(core.TEST.search(path)) or any(word.lower() in _TEST_WORDS for word in _WORD.findall(stem))


def marks(tree: Path, skip: tuple[str, ...] = ()) -> tuple[Marks, Marks]:
    """The files that carry each (kind, key), in tests and elsewhere. Include new files and skip task records."""
    done = git(tree, "-c", "core.quotePath=false", "grep", "-z", "-I", "--untracked", "-i", "-e", "akasha:",
               *_without(skip))
    tests: Marks = {}
    other: Marks = {}
    for line in done.stdout.splitlines():
        path, _, rest = line.partition("\0")
        found = tests if is_test(path) else other
        for said in MARK.findall(rest):
            for kind, key in PAIR.findall(said):
                files = found.setdefault((kind.lower(), key), [])
                if path not in files:
                    files.append(path)
    return tests, other


def examine(tree: Path, preview: str | None, skip: tuple[str, ...] = ()) -> tuple[str, str, list[str]]:
    """The check: (PASS, FAIL, or NOT_NEEDED, what to do, the notes). `preview`: the text of preview.html of the
    task, or None for a task without one. `skip`: the folders of the records."""
    if preview is None:
        return "NOT_NEEDED", "the task has no preview, so no rule and no value has a key", []
    text = spec.plain(preview)
    duplicates = spec.repeated(spec._box(text, "rules"), "data-akasha-rule") + \
        spec.repeated(spec._box(text, "data"), "data-akasha-key")
    if duplicates:
        return "FAIL", "; ".join(duplicates[:SHOWN]) + ". Repair the preview and get a new approval", []
    rules, values = keys(text)
    if not rules and not values:
        return "NOT_NEEDED", "the preview names no rule and no value", []
    tests, other = marks(tree, skip)
    needed = [("rule", key) for key in rules] + [("value", key) for key in values]
    missing = [f"{kind}={key}" for kind, key in needed if (kind, key) not in tests]
    if not missing:
        return "PASS", "", []
    misplaced = [f"The mark of {kind}={key} is in {other[kind, key][0]}, which is no test file."
                 for kind, key in needed if (kind, key) not in tests and (kind, key) in other]
    more = f" … and {len(missing) - SHOWN} more" if len(missing) > SHOWN else ""
    return "FAIL", (f"no test proves {', '.join(missing[:SHOWN])}{more}. Write a test for each one, with the example "
                    "of the preview as its expected value, and put the mark in a comment of the test: `akasha: "
                    f"{missing[0]}`. To add a test needs no new approval."
                    + "".join(f" {line}" for line in misplaced[:SHOWN])), []
