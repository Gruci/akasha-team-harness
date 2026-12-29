"""The landing of a task: bring it up to date with the default branch, make the pull request ready, and merge it
when the checks of the team pass on GitHub.

Where GitHub protects the default branch, GitHub merges with its auto-merge, as the person who turned it on, so the
workflows after a merge start, for example a deployment. Where it does not, for example a private repository on
GitHub Free, Akasha merges on this computer with the account of the person, after the same examination: the required
checks passed on the current head, and the branch is up to date. The preview approval, the plan check, and the checks
guard a task; an administrator approves only a change of existing lines of core code. Akasha asks GitHub before
each landing whether it protects the branch, so a missing or old [server] rules never sends a merge to an auto-merge
that nothing stops. In both cases Akasha brings a pull request that is behind up to date, because GitHub does not do
it. With [deploy] workflow, the landing then waits for that deployment, because the change is live only after it.

An agent task (agent.py) stops before the merge with ASK when its checks passed, until the person approved its
result. Then the next landing merges it."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from akasha import (VERSION, agent, archive, board, checks, core, github, pr, quick, repo, review, trace, turn, usage,
                    version, work)
from akasha.config import Team
from akasha.flow import (BRANCH_GONE, ask_help, drop, gate, pending, records_only, refuted, rules, save_records,
                         taken)
from akasha.task import SUMMARY, Task, load, outside, own_records, record, records, refresh, save

POLL_SECONDS = 15
DEPLOY_GRACE = 120             # seconds after the merge before Akasha decides that no deployment started
FAILED = {"FAILURE", "TIMED_OUT", "ERROR", "ACTION_REQUIRED", "STARTUP_FAILURE"}
PASSED = {"SUCCESS", "NEUTRAL"}
QUEUED = ("QUEUED", "PENDING", "WAITING", "REQUESTED")
_RUN = re.compile(r"/actions/runs/(\d+)")
# The results of a landing. WAITING and DEPLOYING ask for one more `akasha land <task> --wait`.
MERGED, CLOSED, WAITING, FAILED_CHECK, CONFLICT, BLOCKED = (
    "MERGED", "CLOSED", "WAITING", "FAILED", "CONFLICT", "BLOCKED")
DEPLOYED, DEPLOY_FAILED, DEPLOYING, VERIFY_FAILED = "DEPLOYED", "DEPLOY_FAILED", "DEPLOYING", "VERIFY_FAILED"
# An agent task whose checks passed waits for the person: `akasha result`, and the answer of the person (agent.py)
ASK = "ASK"
AGAIN = "Run `akasha land {task} --wait 540` again (shell timeout 600000 ms)"


def _ready(task: Task) -> str:
    """What stops the landing, or ""."""
    missing = gate(task)
    if missing:
        return missing
    waiting = pending(task)
    if waiting:
        return (f"the parts {', '.join(part['name'] for part in waiting)} did not join the task. Run `akasha join "
                f"{task.id}`, then `akasha check {task.id}`")
    if quick.is_quick(task):
        missing = quick.missing(rules(repo.main_root(Path(task.workcopy)) or Path(task.workcopy)), task)
        if missing:
            return missing
    if _moved(task):
        return f"the checks did not pass on the current work. Run `akasha check {task.id}` first"
    if review.result_needed(task) and not review.result_passed(task):
        return (f"the reviewer did not pass the result as it is now. Ask the akasha-reviewer agent to review the "
                f"result of task {task.id} (result digest {review.result_digest(task)})" + review.result_told(task))
    if not record(task, SUMMARY).is_file():
        return (f"write {records(task)}/{SUMMARY} first: why, what changed, and how to undo it when a revert is "
                "not enough")
    return ""


def _moved(task: Task) -> bool:
    """True when the work copy changed after the checks passed (or after the landing merged the default branch), or
    the checks ran again on the same code and failed (flow.refuted)."""
    tree = Path(task.workcopy)
    return work.dirty(tree) or work.head(tree) not in (task.checks.get("commit"), task.checks.get("landed")) \
        or refuted(task)


def land(root: Path, task_id: str, wait: float = 0) -> tuple[str, list[str]]:
    """Land the task, then wait up to `wait` seconds for the merge (and the deployment)."""
    team, task = rules(root), load(root, task_id)
    deadline = time.monotonic() + max(wait, 0)
    if task.status == "merged" and task.checks.get("merge"):
        return _deploy(root, team, task, deadline)
    if not board.available(root):
        return BLOCKED, ["origin of this repository is not on GitHub, so Akasha cannot land the task. The work stays "
                         f"in {task.workcopy} on the branch {task.branch}: tell an administrator"]
    if not task.number:
        return BLOCKED, ["Akasha lands a task through its pull request on GitHub, and this task has none. Run "
                         f"`akasha cancel {task.id}`, then start the task again"]
    holder = taken(root, task)
    if holder:
        return BLOCKED, [f"@{holder} holds task {task.id} now. Run `akasha tidy` to remove the copy on this computer"]
    stale = archive.sync(root, team, task)            # a landing that stopped between two steps continues from git
    if stale:
        return BLOCKED, [stale]
    akasha_merges = _merge_route(root, team)
    told: list[str] = []
    if task.status != "landing":
        if not gate(task) and records_only(task, team):
            # The answer of the review of the result, or the summary, is in no commit yet: the checks passed on the
            # code, so the landing saves the records itself, and asks for no check again
            try:
                told = save_records(root, team, task, push=False)
            except RuntimeError as error:             # a file of the product changed, or a record has a secret
                return BLOCKED, [str(error)]
        problem = _ready(task) or _core(root, team, task)
        if problem:
            return BLOCKED, [problem]
        state, told = _hand_over(root, team, task, akasha_merges)
        if state:
            return state, told
        # The hand-over fetched: the rules of now decide which checks of the CI the merge waits for, and who merges
        team = rules(root)
        akasha_merges = _merge_route(root, team)
    state, lines = follow(root, team, load(root, task_id), deadline, akasha_merges)
    return state, told + lines


def _merge_route(root: Path, team: Team) -> bool | None:
    """True for a merge by Akasha, False for GitHub auto-merge. Unknown permits neither."""
    if team.server_rules == "akasha":
        return True
    protected = github.protected(root, team)
    return None if protected is None else not protected


def _unknown_protection(task: Task) -> tuple[str, list[str]]:
    return WAITING, [f"Could not confirm branch protection for {task.pr}. No new merge requested. "
                     + AGAIN.format(task=task.id)]


def _core(root: Path, team: Team, task: Task) -> str:
    """What the core changes of the task still need, or "". Akasha asks the administrators once for each version of
    the work."""
    files = task.checks.get("core") or {}
    if not files:
        return ""
    who = core.approver(root, Path(task.workcopy), task.number, team, list(files))
    if who:
        task.checks["core_approved_by"] = who
        save(root, task)
        return ""
    if task.checks.get("core_asked") != task.checks.get("commit"):
        ask_help(root, task.id, core.request(task.id, files))
        task.checks["core_asked"] = task.checks.get("commit")
        save(root, task)
    return (f"the task changes existing lines of {', '.join(list(files)[:3])}, which other areas use, so an "
            f"administrator approves the pull request first: {task.pr}. Akasha asked them. Tell the person in one "
            f"simple sentence that an administrator checks one part, and land again later. Or change the task to "
            f"keep those lines, run `akasha check {task.id}`, and land again")


def _hand_over(root: Path, team: Team, task: Task, akasha_merges: bool | None) -> tuple[str, list[str]]:
    view = pr.view(root, task)
    if view is None:
        return WAITING, ["gh did not answer. " + AGAIN.format(task=task.id)]
    if view.get("state") != "OPEN":
        return "", []                                 # merged or closed on GitHub: follow ends the task
    if akasha_merges is None:
        return _unknown_protection(task)
    tree, branch = Path(task.workcopy), repo.default_branch(root)
    repo.fetch(root, branch)
    old = version.mismatch(rules(root).version, root=root)    # the rules after the fetch: a raise of the version counts
    if old:
        return BLOCKED, [old]
    checked = work.head(tree)                         # the checks passed on this commit (_ready)
    work.pull(tree, task.branch)
    merged = repo.git(tree, "merge", "-q", "--no-edit", f"origin/{branch}")
    if merged.returncode:
        files = repo.git(tree, "diff", "--name-only", "--diff-filter=U").stdout.split()
        repo.git(tree, "merge", "--abort")
        work.restore(tree)                            # a conflict can put files of the archive into the work copy
        return CONFLICT, [f"the task conflicts with the latest {branch} in {', '.join(files[:8]) or 'some files'}. "
                          f"In {tree}, run `git merge origin/{branch}`, repair the conflicts (keep the changes of both "
                          f"sides when they add different things), run `akasha check {task.id}`, then land again"]
    problem = work.restore(tree)
    if problem:
        return BLOCKED, [problem]
    if quick.is_quick(task) and work.head(tree) != checked:
        # The default branch may have added an importer, a definition or a stronger policy.
        problem = quick.missing(rules(root), task)
        if problem:
            return BLOCKED, [problem]
    if work.head(tree) != checked:
        moved = repo.names(tree, "diff", "--name-only", "--no-renames", checked, "HEAD")
        from akasha import knowledge
        try:
            if any(map(knowledge.is_path, moved)) or ((tree / knowledge.ROOT).is_dir() and
                                                      knowledge.touches(tree, checked, rules(root), moved)):
                return BLOCKED, [f"Shared knowledge or its evidence changed. Run akasha check {task.id} again."]
        except (RuntimeError, ValueError, OSError) as error:
            return BLOCKED, [f"Cannot verify changed team knowledge: {error}"]
    failed = _computer_checks(root, task, tree, checked)
    if failed:
        return failed
    if work.dirty(tree):
        # A file changed since the landing examined the work (_ready): the commits of the landing take the index
        # alone, and this change passed no check
        return BLOCKED, [f"the work copy changed after the checks. Run `akasha check {task.id}`, then land again"]
    # The checks hold for this commit: the checked work with the latest default branch. Akasha keeps it before the
    # push, so that a landing that stops here continues, and does not ask for the checks again
    task.checks["landed"] = work.head(tree)
    save(root, task)
    # The records go into the archive now: one commit, in the same push. No push and no commit comes after the
    # checks of GitHub only for the move
    try:
        archive.move(root, team, task)
    except RuntimeError as error:
        return BLOCKED, [str(error)]
    # The push of the landing starts the one run of the CI that the merge reads. The commits of a task before the
    # landing carry a skip mark, and GitHub starts no run for a head commit with one. The merge of the default branch
    # and the move of the records make a commit without the mark. When they made none (a second landing after a
    # repair: the records are in the archive already), the landing makes an empty one. Else no run would start, and
    # the landing would wait for ever
    if work.skips_ci(tree) or work.published(tree, task.branch):
        try:
            head = work.head(tree)                    # an empty commit: it holds the files of its parent
            work.commit_index(tree, f"akasha: land {task.title}", work.tree_of(tree, head), head, allow_empty=True)
        except RuntimeError as error:
            return BLOCKED, [f"{error}. Run `akasha check {task.id}`, then land again"]
    task.checks["landed"] = work.head(tree)
    save(root, task)
    # Ready only now: a draft is a task in work on the board, and ready asks the code owners for a review. Before the
    # push, so that the run of the push is a real run where the CI skips drafts.
    repo.gh(root, "pr", "ready", str(task.number))
    try:
        # After checks of this computer, the push adopts no commit of the server: no check ran on such a merge
        work.push(tree, task.branch, adopt=not rules(root).computer_checks)
    except RuntimeError as error:
        if not rules(root).computer_checks:
            raise
        return BLOCKED, [f"{error}. The branch of the task can have new commits on the server. Run `akasha land "
                         f"{task.id}` again: it merges them, and runs the checks of this computer on the result"]
    task.status = "landing"
    task.checks["landed"] = work.head(tree)
    task.stats.setdefault("akasha", {})["landed"] = VERSION     # for the retro: the Akasha that brought it to the merge
    turn.enter(task)                                  # the end of the line of the landings (turn.py)
    # The usage of the task so far goes into its stats, and with them into the pull request: the retro of the
    # team reads it there. The landing that sees the merge counts once more (_finish)
    usage.note_event(root, task, "landing", "land")
    usage.freeze(root, task, usage.LANDING)
    # The pull request names the folder of the records. When GitHub did not take the update, the landing writes it
    # again before anything merges: follow does it
    task.checks["unwritten"] = True
    save(root, task)
    _write(root, task)
    # The auto-merge of GitHub waits for the turn of the task in the line: follow turns it on
    board.forget(root)
    first = task.checks.get("first_area")              # once more at the landing: the next tasks read this code
    return "", [first] if first else []


def _computer_checks(root: Path, task: Task, tree: Path, checked: str) -> tuple[str, list[str]] | None:
    """After the merge brought commits: run the checks that only the computers run (server = false) on the merged
    work, before the push. The other checks run on GitHub at the push; these run nowhere else before the CI of the
    team, and a failure there is a failed run and a mail. Return the result of the landing when a check does not
    pass, else None.

    It runs before the landing keeps the commit (`landed`): a landing that stops in a check leaves a head that no
    check passed on, and the next landing asks for `akasha check` (_moved). That check counts the files of the
    merge for only_when too (flow._brought), so nothing pushes before the check ran on them."""
    team = rules(root)                                # after the fetch: a check that the default branch added counts
    if not team.computer_checks:
        return None
    anew = checks.ruled_anew(team, task.checks)       # other rules than `akasha check` ran: each check runs
    if work.head(tree) == checked and anew is team:
        return None                                   # the same commit and the same checks as `akasha check` passed
    base = repo.git(tree, "merge-base", "HEAD", f"origin/{repo.default_branch(root)}").stdout.strip() or task.base
    before = set(work.untracked(tree))
    result = checks.run(anew, tree, checks.changed_files(tree, base), team.computer_checks,
                        brought=repo.names(tree, "diff", "--name-only", "--no-renames", checked, "HEAD"), base=base)
    made = sorted(path for path in set(work.untracked(tree)) - before if outside(path, own_records(task)))
    if made:                                          # for example __pycache__ of the tests: never into a commit
        work.exclude_files(root, made)
    failed = [name for name, status in result.status.items() if status not in checks.PASSING]
    files = [line.strip() for line in repo.git(tree, "status", "--porcelain").stdout.splitlines()]
    changed = (f"the work copy changed while the checks of the landing ran ({', '.join(team.computer_checks)}): "
               f"{'; '.join(files[:8])}. A change that a check made is no work of the task: undo it in {tree} (`git "
               "restore --staged --worktree -- <file>`), and make the check write no file that git tracks. Keep a "
               f"change that is work of the task. Then run `akasha check {task.id}` and land again: that check "
               "commits what the work copy holds")
    if failed:
        counts = task.stats.setdefault("check_failures", {})
        for name in failed:
            counts[name] = counts.get(name, 0) + 1
            trace.note(root, "check_failed", task=task.id, check=name, detail=result.details[name][-300:])
        save(root, task)
        usage.note_event(root, task, "back", "build")     # the repair counts as a repair of the landing
        return FAILED_CHECK, [f"the check {', '.join(failed)} failed on this computer after the latest "
                              f"{repo.default_branch(root)} came into the work copy. Akasha pushed nothing. Repair it "
                              f"in the work copy, run `akasha check {task.id}`, then land again",
                              *(result.details[name] for name in failed if result.details[name]),
                              *([changed] if files else [])]
    if files:
        usage.note_event(root, task, "back", "build")
        return BLOCKED, [changed]
    task.checks["computer"] = checks.computer_rules(team)     # a landing again on this commit runs them no more
    return None


def _write(root: Path, task: Task) -> bool:
    """Write the state of the task into its pull request, and keep whether GitHub took it."""
    if not task.checks.get("unwritten"):
        return True
    task.checks.pop("unwritten")
    if pr.update(root, task):
        save(root, task)
        return True
    task.checks["unwritten"] = True
    save(root, task)
    return False


def _auto_merge(root: Path, task: Task) -> list[str]:
    done = repo.gh(root, "pr", "merge", str(task.number), "--auto", "--squash", "--subject",
                   f"{task.title} (#{task.number})", "--body", pr.commit_body(task))
    if done.returncode and "already" not in done.stderr.lower():
        return [f"GitHub did not turn on auto-merge: {done.stderr.strip()[:200]}. An administrator runs "
                "`akasha setup --apply`"]
    return []


def _result(item: dict) -> str:
    """One run of a check: RAN (it passed), SKIPPED, CANCELLED, FAIL, or WAIT."""
    result = (item.get("conclusion") or item.get("state") or "").upper()
    if (item.get("status") or "COMPLETED").upper() != "COMPLETED" or result in ("", "PENDING", "EXPECTED"):
        return "WAIT"
    if result in ("SKIPPED", "CANCELLED"):
        return result
    return "RAN" if result in PASSED else "FAIL" if result in FAILED else "WAIT"


def _states(view: dict, names: tuple[str, ...]) -> dict[str, str]:
    """The state of each required check of the team on the head of the pull request: PASS, FAIL, CANCELLED, WAIT, or
    MISSING (no run of that name).

    One check can have several runs on the head: a run that a draft skipped, a run that a newer run cancelled, a run
    again, and a run that marking the draft ready started. The latest run that ended and did not skip decides. When it
    passed, a run that still runs on the same commit does not hide it, so the landing does not wait for a second run
    of the same commit. Else a run that did not end decides first, for example
    the run again after a cancel. A skipped run alone is the draft: the real run has not started yet. The watch
    (watch.py) counts the runs in the same way."""
    runs: dict[str, list[tuple[str, str]]] = {}
    for item in view.get("statusCheckRollup") or []:
        name = item.get("name") or item.get("context") or ""
        if name in names:
            runs.setdefault(name, []).append((str(item.get("startedAt") or ""), _result(item)))
    states = {}
    for name in names:
        found = runs.get(name)
        done = [run for run in found or [] if run[1] not in ("WAIT", "SKIPPED")]
        if not found:
            states[name] = "MISSING"
        else:
            latest = sorted(done, key=lambda run: run[0])[-1][1] if done else "WAIT"
            if latest != "RAN" and any(result == "WAIT" for _start, result in found):
                latest = "WAIT"
            states[name] = "PASS" if latest == "RAN" else latest
    return states


def _behind(root: Path, view: dict) -> int:
    """How many commits of the default branch the pull request lacks, or -1 when GitHub does not tell."""
    found = repo.gh_json(root, "api", f"repos/{repo.origin(root)}/compare/{view.get('baseRefName')}..."
                         f"{view.get('headRefOid')}")
    if not isinstance(found, dict) or "behind_by" not in found:
        return -1
    return int(found["behind_by"])


def _rerun(root: Path, task: Task, view: dict, names: list[str]) -> bool:
    """Start a cancelled check again, once for each head. False when it was started again already."""
    head = str(view.get("headRefOid") or "")
    if task.checks.get("rerun") == head:
        return False
    for item in view.get("statusCheckRollup") or []:
        found = _RUN.search(str(item.get("detailsUrl") or ""))
        if (item.get("name") or "") in names and _result(item) == "CANCELLED" and found:
            repo.gh(root, "run", "rerun", found.group(1))
    task.checks["rerun"] = head
    save(root, task)
    return True


def _failed(root: Path, task: Task, view: dict, failed: list[str], cancelled: bool) -> tuple[str, list[str]]:
    trace.note(root, "server_check_failed", task=task.id, checks=failed)
    counts = task.stats.setdefault("server_check_failures", {})
    for name in failed:
        counts[name] = counts.get(name, 0) + 1
    task.status = "approved"
    save(root, task)
    usage.note_event(root, task, "back", "build")
    if cancelled:
        return FAILED_CHECK, [f"the check {', '.join(failed)} was cancelled on GitHub again: {view.get('url')}/checks. "
                              f"Ask an administrator: `akasha help {task.id} \"<the check was cancelled>\"`"]
    runs = _failed_runs(view, failed)
    read = ("Read what failed with " + " and ".join(f"`gh run view {run} --log-failed`" for run in runs)
            + ", make it pass on this computer") if runs else "Repair it in the work copy"
    return FAILED_CHECK, [f"the check {', '.join(failed)} failed on GitHub: {view.get('url')}/checks. {read}, run "
                          f"`akasha check {task.id}`, then land again"]


def _failed_runs(view: dict, failed: list[str]) -> list[str]:
    """For each of these checks, the number of its latest run of GitHub Actions that failed. Two jobs of one
    workflow have one run. A check of another service has no such run."""
    found = []
    for name in failed:
        runs = [(str(item.get("startedAt") or ""), run.group(1)) for item in view.get("statusCheckRollup") or []
                if (item.get("name") or item.get("context") or "") == name and _result(item) == "FAIL"
                and (run := _RUN.search(str(item.get("detailsUrl") or "")))]
        if runs and sorted(runs)[-1][1] not in found:
            found.append(sorted(runs)[-1][1])
    return found


def _merge(root: Path, task: Task, view: dict) -> str:
    """Ask GitHub to merge the pull request at its current head. "" when GitHub took the request: the pull request
    tells whether it merged (_follow). "later" when GitHub asks to try again (the head
    moved, or GitHub still computes whether it can merge), else the error."""
    done = repo.gh(root, "pr", "merge", str(task.number), "--squash", "--match-head-commit",
                   str(view.get("headRefOid")), "--subject", f"{task.title} (#{task.number})",
                   "--body", pr.commit_body(task))
    if done.returncode == 0:
        return ""
    error = done.stderr.strip()
    return "later" if any(word in error.lower() for word in ("head", "mergeable", "try again")) else \
        error[:200] or "gh failed"


def follow(root: Path, team: Team, task: Task, deadline: float, akasha_merges: bool | None) -> tuple[str, list[str]]:
    """Watch the pull request until it merges, a check fails, it conflicts, or the deadline passes."""
    notes: list[str] = []
    state, lines = _follow(root, team, task, deadline, akasha_merges, notes)
    return state, notes + lines


def _follow(root: Path, team: Team, task: Task, deadline: float, akasha_merges: bool | None,
            notes: list[str]) -> tuple[str, list[str]]:
    tree = Path(task.workcopy)
    clock: dict = {}                                  # since when the first task of the line stands still
    asked_auto = False

    def judge(seen: dict) -> tuple[dict[str, str], int]:
        return _states(seen, team.status_checks), _behind(root, seen)

    while True:
        waits = ""
        view = pr.view(root, task)
        if view is None:
            return WAITING, ["gh did not answer. " + AGAIN.format(task=task.id)]
        state, head = view.get("state"), str(view.get("headRefOid") or "")
        if state in (MERGED, CLOSED):
            return _finish(root, team, task, state, view, deadline)
        if akasha_merges is None:
            return _unknown_protection(task)
        gone = refresh(root, task)                    # what the other commands saved while this one waited
        if gone:
            return BLOCKED, [f"{gone} while the landing waited, so the landing stopped. `akasha status` tells where "
                             "the task is"]
        if task.checks.get(ASKED):
            # GitHub took the request to merge this head (gh ended with 0), and the pull request is still open: a
            # merge queue, or GitHub merges a moment later. Akasha only looks: no second request, no update, and
            # no push. What ends that: another head, a conflict, a draft, a check that failed, or a work copy that
            # is not the checked work any more. Then the landing judges the pull request anew, as before the request
            seen = _states(view, team.status_checks)
            if _holds(task, view, seen):
                if time.monotonic() >= deadline:
                    return _asked_late(root, task, view, seen)
                time.sleep(POLL_SECONDS)
                continue
            task.checks = {key: value for key, value in task.checks.items() if key not in (ASKED, ASKED + "_at")}
            save(root, task)
        # Before the landing changes anything: another call can have put the task into the line again, and
        # another computer can have passed this try
        if turn.rejoin(task, view):
            save(root, task)
            if task.checks.get("unwritten"):
                turn.back(root, task)
        if not _write(root, task):                    # the pull request still names the old folder of the records
            if time.monotonic() >= deadline:
                return WAITING, [f"GitHub did not take the update of the pull request.{pr.refused(root, task)} "
                                 + AGAIN.format(task=task.id)]
            time.sleep(POLL_SECONDS)
            continue
        if _moved(task):                              # for example an edit while the landing waits in the background
            task.status = "approved"
            save(root, task)
            usage.note_event(root, task, "back", "build")
            return BLOCKED, [f"the work copy changed after the checks. Run `akasha check {task.id}`, then land again"]
        if view.get("isDraft"):
            done = repo.gh(root, "pr", "ready", str(task.number))
            if done.returncode:
                return WAITING, [f"GitHub did not make the pull request ready: {done.stderr.strip()[:200]}. "
                                 + AGAIN.format(task=task.id)]
        if view.get("mergeStateStatus") == "DIRTY":
            task.status = "approved"
            save(root, task)
            usage.note_event(root, task, "back", "build")
            return CONFLICT, [f"the pull request conflicts with the latest {view.get('baseRefName')}. Run `akasha land "
                              f"{task.id}` again: it brings the latest {view.get('baseRefName')} into the work copy "
                              "and names the files"]
        states = _states(view, team.status_checks)
        failed = [name for name, value in states.items() if value == "FAIL"]
        cancelled = [name for name, value in states.items() if value == "CANCELLED"]
        if cancelled and not _rerun(root, task, view, cancelled):
            return _failed(root, task, view, cancelled, cancelled=True)
        if failed:
            return _failed(root, task, view, failed, cancelled=False)
        if not work.contains(tree, head, task.number):            # the checked work has commits that GitHub lacks
            try:
                work.push(tree, task.branch, adopt=not team.computer_checks)
            except RuntimeError as error:
                if not team.computer_checks:
                    raise
                task.status = "approved"              # the next landing merges the server, and checks the result
                save(root, task)
                usage.note_event(root, task, "back", "build")
                return BLOCKED, [f"{error}. The branch of the task can have new commits on the server. Run `akasha "
                                 f"land {task.id}` again: it merges them, and runs the checks of this computer on the "
                                 "result"]
        else:
            behind = _behind(root, view)
            # A branch update can dismiss a review. Bring the PR current before requesting one.
            if behind <= 0 and view.get("reviewDecision") == "REVIEW_REQUIRED":
                return _late(task, view, states)
            passed = behind == 0 and all(value == "PASS" for value in states.values())
            if passed and agent.is_agent(task) and (missing := agent.missing(task)):
                task.checks["asked"] = work.head(tree)                # `akasha result` shows this work
                save(root, task)
                return ASK, [missing]                     # the person answers also while others are before it
            # GitHub merges with its auto-merge as soon as the checks pass: it waits for the turn too. An
            # auto-merge would merge an agent task before the person approved its result
            auto = not akasha_merges and not agent.is_agent(task) and not view.get("autoMergeRequest") \
                and not asked_auto
            if behind > 0 or passed or auto:
                waits = turn.before(root, task, judge, clock) or ""
            if waits:
                pass                                      # no update, no merge, no auto-merge: not its turn
            elif behind > 0:
                done = repo.gh(root, "pr", "update-branch", str(task.number))
                if done.returncode:                       # the request failed: no new head comes
                    waits = f"GitHub did not bring the pull request up to date: {done.stderr.strip()[:200]}"
                else:
                    trace.note(root, "brought_up_to_date", task=task.id)
                    task.checks["updates"] = int(task.checks.get("updates") or 0) + 1
                    save(root, task)
                    if view.get("reviewDecision") == "REVIEW_REQUIRED":
                        waits = "The branch was updated. Waiting for GitHub to refresh the review requirements"
            elif auto:
                asked_auto = True
                notes.extend(_auto_merge(root, task))
            elif passed:
                if akasha_merges and view.get("mergeStateStatus") != "UNKNOWN":
                    error = _merge(root, task, view)
                    if not error:
                        # gh ended with 0: GitHub took the request. The pull request tells whether it merged: the
                        # next look comes at once, and only a merged pull request ends the task (_finish deletes
                        # the branch, and a deleted branch closes an open pull request)
                        task.checks = {**task.checks, ASKED: head, ASKED + "_at": time.strftime("%m-%d %H:%M")}
                        save(root, task)
                        continue
                    if error != "later":
                        return BLOCKED, [f"gh could not merge: {error}"]
                elif not akasha_merges and not view.get("autoMergeRequest"):
                    _auto_merge(root, task)
        if time.monotonic() >= deadline:
            return _late(task, view, states, waits)
        time.sleep(POLL_SECONDS)


ASKED = "merge_asked"          # in the checks of a task: the head that Akasha asked GitHub to merge, and when


def _holds(task: Task, view: dict, states: dict[str, str]) -> bool:
    """True while the request to merge can still end in a merge by itself. A view without a head tells of no new
    head: gh did not answer in full."""
    head = str(view.get("headRefOid") or "")
    return (not head or head == task.checks.get(ASKED)) and not view.get("isDraft") \
        and view.get("mergeStateStatus") != "DIRTY" \
        and not any(value in ("FAIL", "CANCELLED") for value in states.values()) and not _moved(task)


def _asked_late(root: Path, task: Task, view: dict, states: dict[str, str]) -> tuple[str, list[str]]:
    """The result when the deadline passed after GitHub took the request to merge: why the pull request can still
    be open, and how the person ends the wait."""
    if view.get("reviewDecision") == "REVIEW_REQUIRED":
        return _late(task, view, states)              # a rule of GitHub asks for a review: nothing merges before it
    behind = _behind(root, view)
    why = f": it is {behind} commits behind {view.get('baseRefName')}" if behind > 0 else ""
    return WAITING, [f"GitHub took the request to merge ({task.checks.get(ASKED + '_at', '?')}), and the pull request "
                     f"is not merged yet{why}. A merge queue merges it in its turn: " + AGAIN.format(task=task.id)
                     + f". When no queue holds it and it stays open, run `akasha check {task.id}`, then land again: "
                     "Akasha then asks GitHub anew"]


def _late(task: Task, view: dict, states: dict[str, str], waits: str = "") -> tuple[str, list[str]]:
    """The result when the deadline passed: what the landing waits for."""
    again = AGAIN.format(task=task.id)
    if waits.startswith("#"):
        # Nothing wakes a task that waits for its turn: the person runs the landing again
        return WAITING, [f"the task waited behind {waits} in the line of the landings: the task that came to the "
                         "landing first merges first. The command that watched it ended, and nothing else moves "
                         "the task. " + again]
    if waits:
        return WAITING, [f"{waits}. " + again]
    if view.get("reviewDecision") == "REVIEW_REQUIRED":
        names = [person.get("login") or person.get("name") for person in view.get("reviewRequests") or []
                 if isinstance(person, dict)]
        requested = ", ".join(name for name in names if isinstance(name, str) and name)
        who = f" Requested reviewers: {requested}." if requested else ""
        return BLOCKED, [f"A repository rule on GitHub asks for a review: {view.get('url') or task.pr}.{who} "
                         "Wait for the required review. " + again]
    rollup = view.get("statusCheckRollup") or []
    missing = [name for name, value in states.items() if value == "MISSING"]
    if missing:
        ran = sorted({str(item.get("name") or item.get("context") or "") for item in rollup} - {""})
        return WAITING, [f"no check named {', '.join(missing)} ran on this pull request yet (checks that ran: "
                         f"{', '.join(ran) or 'none'}). If it stays so, an administrator corrects [ci] required in "
                         "akasha.toml: use the name of the job, for example \"checks\", not the name of the workflow. "
                         + again]
    queued = sorted({str(item.get("name") or "") for item in rollup if (item.get("name") or "") in states
                     and str(item.get("status") or "").upper() in QUEUED})
    if queued:
        return WAITING, [f"{', '.join(queued)} waits for a runner of GitHub. If it waits long, ask an administrator: "
                         f"`akasha help {task.id} \"<the check waits for a runner>\"`. " + again]
    updates = int(task.checks.get("updates") or 0)
    if updates:
        return WAITING, [f"other tasks merged first, so Akasha brought this one up to date {updates} time(s), and its "
                         "checks run again. This is normal and needs no help. " + again]
    return WAITING, ["the checks of GitHub still run. " + again]


def _finish(root: Path, team: Team, task: Task, state: str, view: dict, deadline: float) -> tuple[str, list[str]]:
    head = str(view.get("headRefOid") or "?")
    again = task.status == state.lower()              # a landing before this one saw the end, with or without the head
    task.status, task.checks["head"] = state.lower(), head
    save(root, task)
    if not again:                                     # a task that stays for tidy ends once
        usage.note_event(root, task, state.lower(), "")
    if state == MERGED:
        _count_again(root, task)
    # The branch of a merged task leaves the server, so that a new task can take the name. An auto-merge of gh
    # deletes no branch later, and not each repository deletes branches on a merge
    kept = work.delete_remote(root, task.branch, task.checks["head"]) if state == MERGED else ""
    if state == MERGED and not kept:
        # GitHub has nothing more to tell of the task: when the work copy stays now, because the session works in
        # it, `akasha tidy` removes it later without a question to GitHub. The branch of a closed pull request
        # stays on the server until tidy asks GitHub about it
        task.checks["branch"] = BRANCH_GONE
        save(root, task)
    # A task whose branch is still on the server stays on this computer: it is what lets `akasha tidy` ask GitHub
    # and delete the branch. Without it the branch of a closed pull request, and one that git could not delete,
    # stayed on the server for good
    problem = _leave(root, task)
    used = usage.line(task) if state == MERGED else ""     # from the stats: what the pull request carries
    lines = [f"task {task.id} {state.lower()}: {task.pr}"] + [line for line in (problem, kept, used) if line]
    if state != MERGED or not team.deploy_workflow:
        return state, lines
    if not view.get("mergeCommit"):                   # Akasha merged it a moment ago
        view = pr.view(root, task) or view
    merge = str((view.get("mergeCommit") or {}).get("oid") or "")
    if not merge:
        return state, lines + ["GitHub did not tell the merge commit, so Akasha cannot follow the deployment"]
    task.checks.update({"merge": merge, "merged_at": time.time()})
    save(root, task)
    deployed, more = _deploy(root, team, task, deadline)
    return deployed, lines + more


def _leave(root: Path, task: Task) -> str:
    """Remove the ended task from this computer when its branch left the server. Return a problem, or ""."""
    if task.checks.get("branch") != BRANCH_GONE:
        return ""
    return drop(root, task, server=str(task.checks.get("head") or "?"))


def _count_again(root: Path, task: Task) -> None:
    """The usage up to the merge: the wait for the checks and an answer of the person came after the count of the
    start of the landing. Only the usage in the block of the pull request changes: a person can have changed its
    title or its text since the landing. When GitHub does not take the new sums, the task keeps the earlier count,
    which is what the pull request carries."""
    before = task.stats.get("usage")
    usage.freeze(root, task, usage.MERGE)             # it puts a new count in place, and changes no earlier one
    if task.stats.get("usage") == before:
        return
    if not pr.put_stat(root, task, "usage"):
        if before is None:
            task.stats.pop("usage", None)
        else:
            task.stats["usage"] = before
    save(root, task)


def _runs(root: Path, team: Team, *where: str) -> tuple[list | None, str]:
    """The runs of the deployment workflow, the newest first, or None and the error of gh."""
    done = repo.gh(root, "run", "list", "--workflow", team.deploy_workflow, *where, "--json",
                   "status,conclusion,url,createdAt", "--limit", "10")
    try:
        runs = json.loads(done.stdout or "null") if done.returncode == 0 else None
    except ValueError:
        runs = None
    return (runs if isinstance(runs, list) else None), done.stderr.strip()


def _deploy(root: Path, team: Team, task: Task, deadline: float) -> tuple[str, list[str]]:
    """Wait for the run of the deployment workflow on the merge commit. When a newer merge took the place of that run
    (a workflow with a concurrency group cancels a waiting run), the newer run on the default branch deploys this
    change too: the default branch only grows, so a later commit holds the merge."""
    while True:
        runs, error = _runs(root, team, "--commit", str(task.checks.get("merge")))
        latest = runs[0] if runs else None
        late = time.time() - float(task.checks.get("merged_at") or 0) > DEPLOY_GRACE
        if latest and str(latest.get("conclusion") or "").lower() == "cancelled":
            newer, _error = _runs(root, team, "--branch", repo.default_branch(root))
            later = [run for run in newer or [] if str(run.get("createdAt")) > str(latest.get("createdAt"))]
            # A newer run comes soon after a cancel by a newer merge; a run that a person cancelled stays the end
            latest = later[0] if later else latest if late else {"status": "waiting"}
        done_now = bool(latest) and str(latest.get("status") or "").lower() == "completed"
        if done_now or (late and not latest):
            task.checks.pop("merge", None)            # the task is an ended merged task again
            save(root, task)
            _leave(root, task)
        if done_now:
            if str(latest.get("conclusion") or "").lower() == "success":
                return _verify(root, team, task, latest)
            return DEPLOY_FAILED, [f"the deployment failed: {latest.get('url')}. Tell the person, and ask an "
                                   f"administrator: `akasha help {task.id} \"<the deployment failed>\"`"]
        if late and not latest:
            if runs is None:
                return MERGED, [f"Akasha cannot read the runs of the workflow {team.deploy_workflow}: "
                                f"{error[:200]}. Tell an administrator to correct [deploy] workflow"]
            return MERGED, ["no deployment started for this change (the deployment workflow skipped it): it needs "
                            "none"]
        if time.monotonic() >= deadline:
            return DEPLOYING, ["the deployment still runs. " + AGAIN.format(task=task.id)]
        time.sleep(POLL_SECONDS)


def _verify(root: Path, team: Team, task: Task, run: dict) -> tuple[str, list[str]]:
    """Run the command of [deploy] verify at the top of the main checkout, after a deployment that passed."""
    live = [f"the deployment put the change live: {run.get('url')}"]
    if not team.deploy_verify:
        return DEPLOYED, live
    status, detail = checks.shell(team.deploy_verify, root)
    if status == "PASS":
        return DEPLOYED, live + ["the check after the deployment passed"]
    trace.note(root, "verify_failed", task=task.id, detail=detail[-300:])
    return VERIFY_FAILED, live + [f"the check after the deployment failed: {detail[-500:]}. Tell the person in simple "
                                  f"words, ask an administrator: `akasha help {task.id} \"<the check after the "
                                  f"deployment failed>\"`, and offer to undo the change with a new task"]
