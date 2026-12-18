"""What the person approves in a plan without a screen.

Only an explicit Decisions section opts a plan into the split. The implementation in
Approach and Steps belongs to the reviewer. All other text, including unfamiliar
sections, and the exact set of protected files belong to the person too. The reviewer
always sees the entire plan and checks that the implementation keeps these promises.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from akasha import checks, config, repo, steps
from akasha.task import PLAN, Task, digest_of, record

_HEADING = re.compile(r"^##[ \t]+(.+?)\s*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_IMPLEMENTATION = {"Approach", "Steps"}
_COMMENTS = re.compile(r"<!--.*?-->", re.DOTALL)


@dataclass(frozen=True)
class Scope:
    text: str
    protected: tuple[str, ...]

    @property
    def digest(self) -> str:
        data = json.dumps(["akasha-decisions-v1", self.text, self.protected], ensure_ascii=False)
        return digest_of(data.encode("utf-8"))

    def unexpected(self, team: config.Team, changed: list[str]) -> list[str]:
        """A new privileged file requires a concrete step and fresh approval, even under a glob."""
        return [path for path in checks.touches(changed, checks.ADMIN_PATHS + team.risk_paths)
                if path not in self.protected]


def extract(data: bytes, team: config.Team) -> Scope | None:
    """Missing, empty, or ambiguous decisions retain the stricter whole-plan binding."""
    try:
        plan = data.decode("utf-8").replace("\r\n", "\n")
    except UnicodeError:
        return None
    sections: list[tuple[str, list[str]]] = [("", [])]
    fence = ""
    for line in plan.split("\n"):
        if fence:
            marker = line.strip()
            if marker.startswith(fence) and not marker.strip(fence[0]):
                fence = ""
        elif start := _FENCE.match(line):
            fence = start[1]
        elif match := _HEADING.fullmatch(line):
            sections.append((match[1], []))
        sections[-1][1].append(line)
    titles = [title for title, _ in sections]
    if fence or any(titles.count(title) > 1 for title in _IMPLEMENTATION):
        return None
    decisions = ["\n".join(lines[1:]) for title, lines in sections if title == "Decisions"]
    if len(decisions) != 1 or not _COMMENTS.sub("", decisions[0]).strip():
        return None
    retained = ["\n".join(lines).strip("\n") for title, lines in sections if title not in _IMPLEMENTATION]
    files = [path for step in steps.parse(plan) for path in step.files + step.tests]
    protected = checks.touches(files, checks.ADMIN_PATHS + team.risk_paths)
    return Scope("\n".join(retained), tuple(sorted(set(protected))))


def current(task: Task, team: config.Team | None = None) -> Scope | None:
    """The local policy comes from the default branch, never from edits in the task."""
    if task.kind != "no-screen" or not task.stats.get("separate_decisions") or not task.workcopy:
        return None
    try:
        data = record(task, PLAN).read_bytes()
    except OSError:
        return None
    tree = Path(task.workcopy)
    return extract(data, team or config.shared(tree, repo.default_branch(tree)))


def outside_approval(task: Task, path: str) -> str:
    """Stop a newly added admin path before editing, also in a worker's work copy."""
    if task.approval.get("basis") != "decisions":
        return ""
    tree = Path(task.workcopy)
    team = config.shared(tree, repo.default_branch(tree))
    scope = current(task, team)
    if not scope or scope.digest != task.approval.get("plan_sha"):
        return "The approved decisions changed. Review the plan and show the changes to the person."
    if scope.unexpected(team, [path]):
        return (f"{path} is an administrator-only file outside the approved plan. Name it in a step, "
                "describe the risk, get a review and show the change to the person before editing.")
    return ""
