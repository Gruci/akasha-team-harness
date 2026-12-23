"""Small changes. The same impact classification runs before landing and on the server."""

from __future__ import annotations

import hashlib
import html
import re
import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path

from akasha import forms
from akasha.checks import matches
from akasha.config import Team
from akasha.repo import batches, default_branch, git, names
from akasha.task import PLAN, Task, each, folders_of, outside, own_records, record, record_folders, records

IMPACT = "impact.md"
DOCS = ("**/*.md", "**/*.txt", "**/*.rst", "**/*.adoc")      # text for people: no code imports it
TOOL_TEXT = ("**/requirements*.txt", "**/constraints*.txt", "**/CMakeLists.txt", "**/robots.txt",    # read by tools
             "**/CLAUDE.md", "**/AGENTS.md", "**/GEMINI.md", "**/SKILL.md", "**/agents/*.md",     # read by agents
             "**/.claude/**", "**/.agents/**", "**/.codex/**", "**/.cursor/**")
CHANGE_META = re.compile(r'<meta name="akasha-change" content="([0-9a-f]{12})">')
MOST = 200_000                       # characters of the change that the preview shows


def is_quick(task: Task) -> bool:
    return task.kind == "quick"


def display(task: Task, current: str) -> tuple[str, str]:
    """Show the policy for the checked version without changing the task format used by older clients."""
    if is_quick(task) and current and task.stats.get("routine") == current:
        return "routine", "team policy" if task.status == "preview" else task.status
    return task.kind, task.status


def base(tree: Path) -> str:
    """The commit where the changes of the task start: after a merge of the default branch, its newer commits are
    not changes of the task."""
    found = git(tree, "merge-base", "HEAD", f"origin/{default_branch(tree)}").stdout.strip()
    return found or git(tree, "rev-parse", "HEAD").stdout.strip()


def changes(tree: Path, start: str, own: Iterable[str], end: str = "") -> dict[str, str]:
    """The files that the task changed since `start`, without its records (the folders `own`): path -> A (added),
    D (deleted), or M. Without `end`, the work copy as it is, also new files that git does not track; with `end`,
    only that commit."""
    own = each(own)
    listed = names(tree, "diff", "--name-status", "--no-renames", start, *([end] if end else []))
    found = {listed[at + 1]: listed[at][:1] for at in range(0, len(listed) - 1, 2)}
    if not end:
        found.update({path: "A" for path in names(tree, "ls-files", "--others", "--exclude-standard")})
    return {path: kind for path, kind in sorted(found.items()) if outside(path, own)}


def problems(team: Team, tree: Path, start: str, end: str = "", own: Iterable[str] = ()) -> list[str]:
    """Why the change of the work copy since `start` (or up to the commit `end`) is not a quick change, or [] when it
    is one. `own`: the records folders of the task, which are no part of the change. The same rules hold for each
    person: an administrator who needs more makes a full task."""
    from akasha import impact
    return impact.assess(team, tree, start, own, end).problems


def _for_people(path: str) -> bool:
    """True for text that only people read: DOCS, but not a file that a tool or an agent reads (TOOL_TEXT), such as
    requirements.txt or CLAUDE.md."""
    return any(matches(path, item) for item in DOCS) and not any(matches(path, item) for item in TOOL_TEXT)


def text_only(changed: Iterable[str], own: Iterable[str]) -> bool:
    """True when each changed file outside the records of the task (the folders `own`) is text for people. No code
    reads such a file, and the person reads all of the change in the preview: a quick task of only such files needs
    no review of another AI."""
    own = each(own)
    files = [path for path in changed if outside(path, own)]
    return bool(files) and all(_for_people(path) for path in files)


def needs_review(task: Task) -> bool:
    """True when the quick task needs the review of the akasha-reviewer agent: its change is more than text."""
    tree = Path(task.workcopy)
    return not text_only(changes(tree, base(tree), own_records(task)), own_records(task))


def reviewed(task: Task, now: str, changed: Iterable[str] | None = None) -> bool:
    """True when the change needs no review, or the reviewer passed this version of it (digest `now`)."""
    if task.review.get("verdict") == "PASS" and task.review.get("plan_sha") == now:
        return True
    return text_only(changed, own_records(task)) if changed is not None else not needs_review(task)


def from_records(names: set[str]) -> bool:
    """A quick task makes a preview of its change. An upgrade adds a plan and can leave the old impact.md."""
    return IMPACT in names and PLAN not in names


def marked(team: Team, changed: list[str]) -> list[str]:
    """The quick tasks in the records of the pull request, in work or in the archive."""
    return sorted({task for task, names in record_folders(team, changed).values() if from_records(names)})


def server(team: Team, root: Path, base: str, changed: list[str]) -> tuple[str, str] | None:
    """The quick check of the server: None when the pull request marks no quick task, else PASS or FAIL and why."""
    tasks = marked(team, changed)
    if not tasks:
        return None
    start = git(root, "merge-base", base, "HEAD").stdout.strip()
    if not start:
        return "FAIL", f"git cannot find where the pull request starts from {base}"
    found = problems(team, root, start, "HEAD", folders_of(team, changed, tasks))
    if found:
        return "FAIL", (f"task {', '.join(tasks)} is marked quick ({IMPACT}), but its change is not a quick change: "
                        + "; ".join(found[:10]))
    return "PASS", ""


def _diff(tree: Path, start: str, own: Iterable[str], end: str = "") -> str:
    """The text of the change since `start`, without the records of the task (the folders `own`): of the work copy,
    or up to the commit `end`. The line ends do not count, as in the digest of a file. The move of the records to
    the archive changes nothing of it: both folders are records. The settings of git of a computer do not count
    either: the server and each computer get the same text for the same change."""
    own = each(own)
    args = ("-c", "core.quotePath=false", "-c", "diff.algorithm=myers", "diff", "--no-renames",
            "--no-color", "--no-ext-diff", "--no-textconv", "--full-index", "-U3", "--src-prefix=a/",
            "--dst-prefix=b/", start, *([end] if end else []), "--",
            ".", *(f":(exclude){folder.rstrip('/')}/**" for folder in own))
    untracked = [] if end else [path for path in names(tree, "ls-files", "--others", "--exclude-standard")
                                if outside(path, own)]
    if untracked:
        # Include a regression test in the preview and digest even before the first check stages it.
        # Copy the index to preserve staged additions and deletions without touching the user's index.
        with tempfile.TemporaryDirectory() as folder:
            index = Path(folder) / "index"
            source = git(tree, "rev-parse", "--git-path", "index").stdout.strip()
            shutil.copyfile(tree / source, index)
            env = {"GIT_INDEX_FILE": str(index)}
            for group in batches(untracked):
                added = git(tree, "--literal-pathspecs", "add", "-N", "--", *group, env=env)
                if added.returncode:
                    raise RuntimeError(f"Cannot include new files in the change: {added.stderr[:300]}")
            shown = git(tree, *args, env=env)
    else:
        shown = git(tree, *args)
    if shown.returncode:
        raise RuntimeError(f"Cannot read the change: {shown.stderr[:300]}")
    return shown.stdout.replace("\r\n", "\n")


def change_digest(tree: Path, start: str, own: Iterable[str], impact: str, end: str = "") -> str:
    """The digest of a change since `start` and of the text of impact.md, without a task object: the server and the
    watch count it again from the pull request (evidence.py)."""
    return _digest(_diff(tree, start, own, end), impact)


def _digest(change: str, impact: str) -> str:
    text = impact.replace("\r\n", "\n")
    return hashlib.sha256(f"{change}\n--- impact.md ---\n{text}".encode()).hexdigest()[:12]


def digest(task: Task, start: str = "") -> str:
    """The digest of the change and of impact.md, or "" before impact.md. The review and the approval hold it."""
    note = record(task, IMPACT)
    if not task.workcopy or not forms.written(note):
        return ""
    tree = Path(task.workcopy)
    return change_digest(tree, start or base(tree), own_records(task), note.read_text(encoding="utf-8", errors="replace"))


def _outcome(change: str, count: int) -> str:
    """Summarize one complete replacement. A partial diff cannot establish the outcome."""
    fallback = "Behavior not verified from the diff. Review the impact and the change below."
    if count != 1 or len(change) > MOST:
        return fallback
    before = [line[1:] for line in change.splitlines() if line.startswith("-") and not line.startswith("--- ")]
    after = [line[1:] for line in change.splitlines() if line.startswith("+") and not line.startswith("+++ ")]
    if len(before) != 1 or len(after) != 1:
        return fallback
    old, new = before[0].strip(), after[0].strip()
    if not old or not new or old == new or max(len(old), len(new)) > 200:
        return fallback
    return f'<del>{html.escape(old)}</del> → <ins>{html.escape(new)}</ins>'


def preview_text(task: Task) -> str:
    """The preview of a quick task: impact.md and the change itself. The digest of the change is in the page."""
    tree = Path(task.workcopy)
    start = base(tree)
    impact = record(task, IMPACT).read_text(encoding="utf-8", errors="replace")
    change = _diff(tree, start, own_records(task))
    current = _digest(change, impact)
    paths = changes(tree, start, own_records(task))
    outcome = _outcome(change, len(paths))
    if len(change) > MOST:
        change = change[:MOST] + "\n…"
    files = "".join(f"<li><code>{html.escape(path)}</code></li>" for path in paths)
    return (f'<!doctype html><html><meta charset="utf-8"><meta name="akasha-change" '
            f'content="{current}"><title>{html.escape(task.title)}</title>'
            '<body style="font-family:sans-serif;max-width:960px;margin:32px auto;padding:0 16px;line-height:1.6">'
            f'<h1>{html.escape(task.title)}</h1>'
            '<section id="akasha-decisions"><h2>Quick change</h2>'
            f'<p>{outcome}</p><p>Changed files · {len(paths)}</p>'
            f'<pre style="white-space:pre-wrap">{html.escape(impact)}</pre></section>'
            f'<h2>Files</h2><ul>{files}</ul><h2>Change</h2>'
            '<pre style="background:#f6f8fa;padding:12px;overflow:auto;font-size:13px">'
            f'{html.escape(change)}</pre></body></html>\n')


def shown_change(task: Task) -> str:
    """The digest of the change in the preview as Akasha made it, or ""."""
    try:
        found = CHANGE_META.search(record(task, "preview.html").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return ""
    return found.group(1) if found else ""


def missing(team: Team, task: Task) -> str:
    """What the quick task still needs before the landing, or "". The checks and the summary come after."""
    tree = Path(task.workcopy)
    from akasha import impact
    start = base(tree)
    assessment = impact.assess(team, tree, start, own_records(task))
    found = assessment.problems
    if found:
        return ("this is not a quick change: " + "; ".join(found[:5]) + f". Run `akasha upgrade {task.id}`: the "
                "task becomes a full task with a preview and a plan")
    if task.stats.get("routine"):
        if assessment.routine and assessment.current(record(task, IMPACT)):
            return ""
        return f"The routine policy or change has moved. Run akasha check {task.id} to update its impact."
    now = digest(task, start)
    if not now:
        return (f"write {records(task)}/{IMPACT}: each changed file, which screens use it, and why no other screen "
                "changes")
    if not reviewed(task, now, assessment.files):
        return (f"the akasha-reviewer agent did not pass this version of the change (digest {now}). Ask it to "
                f"review the quick task {task.id}")
    if not task.approval or task.approval.get("change_sha") != now:
        return (f"the person did not approve this version of the change. Show it with `akasha preview {task.id}` "
                "and ask the person in the chat")
    return ""
