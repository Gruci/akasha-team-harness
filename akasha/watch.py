"""The watch: where GitHub cannot protect the default branch, a workflow examines each new commit after a push and
reports each problem to the administrators: a commit that no merged pull request brought, a merge before the required
checks passed, a pull request that was not an Akasha task or had no approved preview or no passed plan review (a
quick task of only text for people needs no review, as on the local side: quick.text_only), an agent task of a
person or without an approved result, a task without a screen of a person who is not an administrator, without an
approved plan, or with a change of a screen file, and a change by a teammate or an agent account of a file that only
an administrator changes, or of existing lines of core code without an approval of an administrator. It changes no
code: a revert would start a deployment that nobody asked for, and the administrators decide.

It also asks the rules of the code again, of each new commit (RULES): the check of a pull request asked them of the
head of the pull request, and a commit can come to the default branch without that answer, or with an answer about
other files: a push without a pull request, a merge before the checks passed, a merge of a pull request that was
behind the default branch. Each later check looks only at what its own change makes new, so nothing names such a
problem again. The watch names it once, to the administrators. It asks less than the check of a pull request in two
places. It reads no file in the folders of the records of the tasks: it does not know which records a commit owns.
And the limit of the lines of one task is off: a push is no task.

When GitHub makes no issue, the run of the watch fails, and its log holds the report: a report that nobody got is
no report."""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from akasha import checks, config, evidence, github, product, repo, quick, screen, version
from akasha.config import HELP_LABEL, Team
from akasha.task import folders_of, parse_block

EMPTY = "0" * 40
RULES = ("rules", "code", "ops", "size")     # the checks of the product that need only the files of one change


def _api(root: Path, path: str):
    found = repo.gh_json(root, "api", path)
    if found is None:
        raise RuntimeError(f"GitHub did not answer {path}")
    return found


def _team_at(root: Path, commit: str) -> Team:
    """The team rules before the push, as branch protection uses them."""
    text = config.shown(root, commit)
    return config.parse(text) if text is not None else config.load(root)


def _passed(root: Path, slug: str, sha: str, names: tuple[str, ...]) -> list[str]:
    """The required checks that did not pass on the commit. As in the landing, the latest run of a check that ended and
    did not skip decides: a skipped run alone is the draft, not a pass, and a run that still runs on the same commit,
    for example after the draft got ready, does not hide a run that passed."""
    runs = (_api(root, f"repos/{slug}/commits/{sha}/check-runs?per_page=100") or {}).get("check_runs") or []
    statuses = (_api(root, f"repos/{slug}/commits/{sha}/status") or {}).get("statuses") or []
    latest = {}
    for run in sorted(runs, key=lambda item: str(item.get("started_at") or "")):
        if run.get("conclusion") not in (None, "skipped"):      # a run that still runs has no conclusion yet
            latest[run.get("name")] = run.get("conclusion")
    good = {name for name, conclusion in latest.items() if conclusion in ("success", "neutral")}
    good |= {item.get("context") for item in statuses if item.get("state") == "success"}
    return [name for name in names if name not in good]


def _reason(root: Path, slug: str, team: Team, sha: str) -> str:
    """Why a commit on the default branch is not in order, or ""."""
    pulls = [pull for pull in _api(root, f"repos/{slug}/commits/{sha}/pulls") or [] if pull.get("merged_at")]
    if not pulls:
        return "it did not come from a merged pull request"
    pull = pulls[0]
    missing = _passed(root, slug, pull["head"]["sha"], team.status_checks)
    if missing:
        return f"pull request #{pull['number']} merged before {', '.join(missing)} passed"
    if config.shown(root, f"{sha}^1") is None:
        return ""                                     # the setup of Akasha itself: no task yet
    author = str((pull.get("user") or {}).get("login") or "").lower()
    from akasha.knowledge_format import is_path
    changed = repo.names(root, "diff", "--name-only", "--no-renames", f"{sha}^1", sha)
    if author in team.own_procedure and not any(map(is_path, changed)) and not str(
            (pull.get("head") or {}).get("ref") or "").startswith(team.branch_prefix):
        return ""                                     # the own procedure of the repository, of a person who keeps it
    task = parse_block(pull.get("body") or "")
    if task is None:
        return f"pull request #{pull['number']} was not an Akasha task"
    if task.kind == "agent" and author not in team.agents:
        return f"pull request #{pull['number']} is marked as an agent task, but @{author} is not an agent account"
    if author in team.agents and task.kind != "agent":
        return f"pull request #{pull['number']} of the agent account @{author} was not an agent task"
    if task.kind == "agent" and task.approval.get("source") != "result":
        return f"pull request #{pull['number']} merged without an approved result"
    # The records folder comes from the files of the merge commit: the path in the block can be old, when the
    # landing moved the records and the update of the pull request did not arrive
    own = folders_of(team, changed, [task.id])
    if screen.is_no_screen(task):
        found = screen.problems(team, changed, own)
        if not screen.allowed(team, author):
            return (f"pull request #{pull['number']} is marked as a task without a screen, but @{author} is not an "
                    "administrator")
        if task.approval.get("source") != "plan":
            return f"pull request #{pull['number']} merged without an approved plan"
        if found:
            return f"pull request #{pull['number']} is a task without a screen, but {found[0]}"
    # The evidence check below recomputes eligibility from the commit, independent of PR metadata.
    routine = task.kind == "quick" and team.routine_paths and task.stats.get("routine")
    if not task.approval and not routine:
        return f"pull request #{pull['number']} merged without an approved preview"
    text_only = task.kind == "quick" and quick.text_only(changed, own)
    if task.review.get("verdict") != "PASS" and not text_only and not routine:
        return f"pull request #{pull['number']} merged without a passed plan review"
    missing = _evidence(root, team, sha, changed, task, author)
    if missing:
        return f"pull request #{pull['number']} merged without its evidence: {missing}"
    locked = checks.locked_files(team, author, changed, own)
    if locked:
        return f"pull request #{pull['number']} of @{author} changed {locked[0]}, which only an administrator changes"
    found = task.checks.get("core") or {}
    if found and not task.checks.get("core_approved_by") and author not in team.admins + team.own_procedure:
        return (f"pull request #{pull['number']} of @{author} changed existing lines of {next(iter(found))}, which "
                "other areas use, without an approval of an administrator")
    return ""


def _evidence(root: Path, team: Team, sha: str, changed: list[str], task, author: str) -> str:
    """Why the records in the merge commit do not hold the evidence of the task, or "". The block of the pull
    request can say what the records do not: the server check reads the records, and so does the watch."""
    return evidence.merged(team, root, sha, changed, task, author)


@contextmanager
def _files(root: Path, sha: str) -> Iterator[Path]:
    """A folder with the files of a commit: the checkout itself for its head, else a work tree that lives for one
    examination. The rules read the files of a change, so a push of more commits than one needs the files of each."""
    if repo.git(root, "rev-parse", "HEAD").stdout.strip() == sha:
        yield root
        return
    folder = Path(tempfile.mkdtemp(prefix="akasha-watch-"))
    try:
        made = repo.git(root, "worktree", "add", "--detach", "--force", str(folder / "files"), sha)
        if made.returncode:
            raise RuntimeError(f"git made no work tree of {sha[:12]}: {made.stderr.strip()[:200]}")
        yield folder / "files"
    finally:
        repo.git(root, "worktree", "remove", "--force", str(folder / "files"))
        shutil.rmtree(folder, ignore_errors=True)
        repo.git(root, "worktree", "prune")


def _breaks(root: Path, sha: str) -> list[str]:
    """The rules of the code that a commit on the default branch breaks: what the checks RULES say of the change from
    its first parent, with the team rules of that parent, as the server check of a pull request takes them from the
    base branch. A commit before the setup of Akasha has no rules. The limit of a task is off: a push is no task.
    When the watch cannot ask, it says so: a commit that nobody examined is not in order. That holds for each
    error: a defect in one rule must not hide the other commits of the push."""
    parent = repo.git(root, "rev-parse", f"{sha}^1").stdout.strip()
    text = config.shown(root, parent) if parent else None
    if text is None:
        return []
    try:
        team = replace(config.parse(text), size_task=0)
        changed = repo.names(root, "diff", "--name-only", "--no-renames", parent, sha)
        with _files(root, sha) as tree:
            status, details, _notes = product.run(
                product.Change(team, tree, parent, changed, None, own=team.record_roots), only=RULES)
    except Exception as error:     # noqa: BLE001 — the issue names the commit that nobody examined
        return [f"the watch could not ask the rules of the code of this commit: {type(error).__name__}: {error}"]
    return [line for name in RULES if status.get(name) == "FAIL" for line in details[name].split("\n") if line]


def _issue(root: Path, slug: str, team: Team, title: str, text: str) -> None:
    """Open the issue for the administrators. When GitHub makes none, the error holds the report, so that the log of
    the run has it and the run fails."""
    people = " ".join(f"@{name}" for name in team.admins)
    repo.gh(root, "label", "create", HELP_LABEL, "--repo", slug, "--color", "d93f0b", "--force")
    made = repo.gh(root, "issue", "create", "--repo", slug, "--label", HELP_LABEL, "--title", f"[akasha] {title}",
                   "--body", f"{people}\n\n{text}".strip())
    if made.returncode:
        why = (made.stderr or made.stdout or "").strip()[-300:]
        raise RuntimeError(f"GitHub made no issue for the report of the watch ({why}). The report:\n\n"
                           f"[akasha] {title}\n\n{text}")


def version_problem(root: Path) -> str:
    """Why the run of the watch fails after its examination: the Akasha that runs is not the version in akasha.toml
    of the pushed commit, as in the server check (checks.ci). The run fails, and opens no issue for each push."""
    try:
        return version.server_problem((config.load(root).version,))
    except config.ConfigError:
        return ""


def watch(root: Path, slug: str, branch: str, before: str, after: str, forced: bool, pusher: str) -> str:
    team = _team_at(root, before) if before and before != EMPTY else config.load(root)
    if github.guards_checks(_api(root, f"repos/{slug}/branches/{branch}") or {}, team):
        return f"GitHub protects {branch} with the checks of the team, so the watch does nothing"
    if forced:
        _issue(root, slug, team, "A force push changed the default branch",
               f"{pusher} replaced the history of {branch} from {before[:12]} to {after[:12]}.")
        return "reported a force push"
    if not before or before == EMPTY:
        return "a new branch"
    commits = repo.git(root, "rev-list", "--first-parent", "--reverse", f"{before}..{after}").stdout.split()
    wrong = [(sha, reason) for sha in commits if (reason := _reason(root, slug, team, sha))]
    broken = [(sha, lines) for sha in commits if (lines := _breaks(root, sha))]
    if not wrong and not broken:
        return f"all {len(commits)} change(s) are in order"
    parts = []
    if wrong:
        listing = "\n".join(f"- {sha[:12]}: {reason}" for sha, reason in wrong)
        parts.append(f"Examine each change and undo it if necessary:\n\n{listing}")
    if broken:
        listing = "\n".join(f"- {sha[:12]}:\n" + "\n".join(f"  - {line}" for line in lines) for sha, lines in broken)
        parts.append("These changes break rules of the code that the check of a pull request asks. Each later check "
                     "looks only at what its own change makes new, so nothing names these again: repair them in a "
                     f"task.\n\n{listing}")
    title = "A change went around the rules of the team" if wrong else \
        f"A change on {branch} breaks the rules of the code"
    _issue(root, slug, team, title, f"{pusher} pushed to {branch}. " + "\n\n".join(parts))
    reported = [sha for sha in commits if sha in dict(wrong) or sha in dict(broken)]
    return f"reported {len(reported)} change(s): " + json.dumps([sha[:12] for sha in reported])
