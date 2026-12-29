"""Choose the least ceremony supported by the team's policy and the actual change.

A proposal only determines where to start. Never authorize a merge from a title, scope, task
metadata or a statement in a record. Recompute using the trusted base commit and the exact diff.
"""

from __future__ import annotations

import hashlib
import posixpath
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from akasha import codemap, config, core, definitions, diff, ops, quick, reuse, sheets
from akasha.checks import ADMIN_PATHS, matches, touches
from akasha.config import Team
from akasha.task import SUMMARY, Task, digest, each, outside, record

MAX_FILES = 5
MAX_LINES = 120
GENERATED = "<!-- akasha:impact "
ROUTINE = GENERATED + "routine "
SUMMARY_MARK = "<!-- akasha:summary -->"
MODES = re.compile(r"^(?:old mode|new mode|new file mode (?!100644)|Binary files|GIT binary patch)", re.MULTILINE)


@dataclass
class Assessment:
    files: dict[str, str]
    problems: list[str] = field(default_factory=list)
    routine: bool = False
    lines: int = 0
    users: dict[str, list[str]] = field(default_factory=dict)
    digest: str = ""
    graph: core.Graph | None = field(default=None, repr=False, compare=False)

    @property
    def mode(self) -> str:
        return "full" if self.problems else "routine" if self.routine else "quick"

    def report(self) -> str:
        rows = [f"{GENERATED}{self.mode} {self.digest} -->", f"## Impact · {self.mode} · {self.lines} lines"]
        for path, action in self.files.items():
            users = self.users.get(path, [])
            detail = f"{len(users)} static importers" if users else "no static importer found"
            if users:
                detail += " · " + ", ".join(users[:4])
            rows.append(f"- {action} {path} · {detail}" if path.endswith(core.READ) else f"- {action} {path}")
        return "\n".join(rows) + "\n"

    def current(self, path: Path) -> bool:
        return path.is_file() and path.read_text(encoding="utf-8", errors="replace") == self.report()


def _interface(path: str, text: str) -> tuple | None:
    held = codemap.read_file(path, text)
    if held.unread or held.routes:
        return None
    return sorted((s.name, s.kind, s.signature, s.returns) for s in held.symbols), sorted(held.exports)


def _paths(team: Team, tree: Path, start: str, result: Assessment, graph: core.Graph) -> None:
    from akasha import knowledge
    files = result.files
    try:
        if any(map(knowledge.is_path, files)) or (any(map(knowledge.is_path, graph.listed)) and
                                                  knowledge.touches(tree, start, team, files)):
            result.routine = False
            result.problems.append("team knowledge or its evidence requires a plan and independent review")
    except (ValueError, RuntimeError, OSError) as error:
        result.problems.append(f"cannot verify team knowledge: {error}")
    locked = set(touches(list(files), ADMIN_PATHS + team.risk_paths + config.PLACES))
    public = tuple(pattern for rule in team.boundaries for pattern in rule.public)
    areas = set()
    if team.core_areas:
        needed = {sheets.place(home) for path in files if (home := sheets.home(path, team))}
        for area, sheet in sheets.read_at(team, tree, start, sorted(needed & graph.listed)).items():
            public += tuple(f"{area}/{item}" for item in sheet.contracts)
            if sheet.problem and any(path.startswith(area + "/") for path in files):
                result.problems.append(f"{area}: cannot read its contracts")
    if team.definitions_on:
        try:
            items = definitions.parse(definitions.at(tree, start) or "")
        except ValueError as error:
            result.problems.append(str(error))
            items = []
        for item in items:
            for ref in item.implementation + item.entry + item.tests:
                path = definitions.split(ref)[0]
                if path in files:
                    result.problems.append(f"{path}: registered business definition {item.key}")
    subjects = {posixpath.splitext(posixpath.basename(p))[0] for p in files if p.endswith(core.READ)
                and not core.TEST.search(p) and files[p] == "M"}
    for path, action in files.items():
        users = result.users[path] = sorted(graph.users.get(path, ()))
        test = reuse.test_subject(path)
        code = path.endswith(core.PY + core.JS)
        if (not (quick._for_people(path) or code) or (core.TEST.search(path) and not test)
                or any(matches(path, p) for p in quick.TOOL_TEXT)):
            result.routine = False
        if path in locked or not outside(path, team.record_roots):
            result.problems.append(f"{path}: only an administrator changes it")
        elif path.endswith((definitions.FILE, "/" + sheets.AREA_FILE)) or path == sheets.AREA_FILE:
            result.problems.append(f"{path}: a team definition or area decision")
        elif any(matches(path, p) for p in team.data_paths):
            result.problems.append(f"{path}: it makes data that people see, so the preview defines its values")
        elif any(matches(path, p) for p in team.screen_paths) or (path.endswith((".tsx", ".jsx")) and not test):
            result.problems.append(f"{path}: a screen needs a preview")
        elif any(matches(path, p) for p in (team.ops_migrations or ops.MIGRATIONS) + public):
            result.problems.append(f"{path}: migration, public entry or contract")
        elif why := core.reason(path, team, graph):
            result.problems.append(f"{path}: {why}, so the change can reach other screens")
        elif any(core.area(user, team) != core.area(path, team) for user in users):
            result.problems.append(f"{path}: imported by another area")
        elif action == "A" and not (test and test in subjects and code):
            result.problems.append(f"{path}: a new file needs a plan except a matching regression test")
        elif action not in ("A", "M"):
            result.problems.append(f"{path}: a deleted file or a change of file type")
        elif not code and not any(matches(path, p) for p in quick.DOCS + team.quick_paths):
            result.problems.append(f"{path}: Akasha cannot tell which screens use this kind of file")
        elif code and not test:
            areas.add(core.area(path, team))
    if len(areas) > 1:
        result.problems.append("the code changes more than one area")


def assess(team: Team, tree: Path, start: str, own: Iterable[str] = (), end: str = "",
           scope: list[str] | None = None, graph: core.Graph | None = None) -> Assessment:
    """Assess a proposed scope, the work copy or an immutable commit pair. Only the latter two can land."""
    proposed = scope is not None
    own = each(own)
    if proposed and (not scope or any(any(ch in path for ch in "*?[") for path in scope)):
        return Assessment({}, ["a specific file scope is needed to estimate impact"])
    files = {} if proposed else quick.changes(tree, start, own, end)
    if len(scope or files) > MAX_FILES:
        return Assessment(files, [f"more than {MAX_FILES} files"])
    graph = graph or core.Graph(tree, start, team.record_roots, commit=start)
    if scope:
        files = {path: "M" if path in graph.listed else "A" for path in scope}
    allowed = bool(files) and all(any(matches(path, pat) for pat in team.routine_paths) for path in files)
    result = Assessment(files, routine=allowed, graph=graph if proposed else None)
    _paths(team, tree, start, result, graph)
    if proposed or result.problems or not files:
        return result
    patch = quick._diff(tree, start, own, end)
    result.digest = hashlib.sha256(patch.encode()).hexdigest()
    in_hunk = False
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
        elif line.startswith("@@ "):
            in_hunk = True
        elif in_hunk and line.startswith(("+", "-")):
            result.lines += 1
    if not patch or MODES.search(patch) or "\ufffd" in patch or result.lines > MAX_LINES or len(patch) > quick.MOST:
        result.problems.append(f"a quick change needs a readable text diff of at most {MAX_LINES} lines")
        return result
    for path in files:
        if not path.endswith(core.PY + core.JS) or reuse.test_subject(path):
            continue
        before = diff.at(tree, start, path)
        after = diff.at(tree, end, path) if end else (tree / path).read_text(encoding="utf-8", errors="replace")
        if before is None or after is None or (old := _interface(path, before)) is None or old != _interface(path, after):
            result.problems.append(f"{path}: changed public interface, public route or incomplete map")
        elif graph._imports(path, after) - graph._imports(path, before):
            result.problems.append(f"{path}: new internal dependencies need a plan")
        elif result.routine and _imports(path, before) != _imports(path, after):
            result.routine = False
    return result


def _imports(path: str, text: str) -> set:
    if path.endswith(core.PY):
        return set(core.PY_IMPORT.findall(text)) | set(core.PY_FROM.findall(text))
    return set(core.JS_IMPORT.findall(text))


def write(task: Task, result: Assessment) -> None:
    """Refresh generated records only. Leave a worker's own explanation intact."""
    note = record(task, quick.IMPACT)
    generated = task.stats.setdefault("generated", {})
    if note.exists() and digest(note) != generated.get(quick.IMPACT):
        result.routine = False
    else:
        note.parent.mkdir(parents=True, exist_ok=True)
        note.write_text(result.report(), encoding="utf-8")
        generated[quick.IMPACT] = digest(note)
    summary = record(task, SUMMARY)
    if not summary.exists() or digest(summary) == generated.get(SUMMARY):
        summary.write_text(f"{SUMMARY_MARK}\n## {task.title}\n\n{len(result.files)} files · {result.lines} changed "
                           "lines. See impact.md for paths and static imports.\n", encoding="utf-8")
        generated[SUMMARY] = digest(summary)
