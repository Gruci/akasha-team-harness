"""The steps of a task before the landing: start, preview, plan review, checks, and the review of the result. Also
the steps between people: resume, hand off, cancel, and ask an administrator for what only they can do."""

from __future__ import annotations

import html
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from collections.abc import Iterable

from akasha import (VERSION, agent, approval, archive, board, checks, codemap, config, consistency, core, decisions,
                    definitions, diagnostics, evidence, forms, guard, impact, pr, product, quick, repo, review, screen,
                    sheets, spec, told, trace, usage, version, work)
from akasha import notes as step_notes     # `notes` names the lines that a command gives
from akasha.config import Team
from akasha.task import (PLAN, PREVIEW, RESEARCH, SUMMARY, TASK_ID, Task, all_local, digest, forget, load, moved_on,
                         new_id, own_records, record, records, released, replaced, save)
from akasha.task import outside as task_outside

STUCK = 3                      # failed checks in a row before Akasha suggests to ask an administrator
DECISIONS = 'id="akasha-decisions"'       # the box of the questions and the answers of the person, in the preview
QUICK = "quick"                            # the check that the change of a quick task is a quick change
DATA = "data"                              # the check that a change of data has the values of its preview defined
GATE = "gate"                              # the check that the person approved and the plan passed its review
UNCHANGED = "unchanged"                    # the check that the commit holds the files that the checks read
LAST = "last_check"                        # last failure in a full check or a local check before the push
REFUTED = "refuted"                        # in the checks of a task: the checks that failed on the files of the pass
# The records that no check reads: a session writes them after the checks passed, or while they run. A quick task
# has no plan and no preview that a check reads: its impact.md and the preview that Akasha makes from it are free too
FREE_RECORDS = (SUMMARY, RESEARCH, step_notes.NOTES, review.REVIEW, review.RESULT, evidence.APPROVAL)
OPEN_SECONDS = 30                          # the time that the command of the team has to open a preview


def rules(root: Path) -> Team:
    """The team rules on the default branch as git fetched it last."""
    return config.shared(root, repo.default_branch(root))


def gate(task: Task) -> str:
    """What the task still needs before its code can change, or "" when it is ready to build. A quick task changes
    its code first: its review and its approval come after the change (quick.missing). An agent task has no preview:
    the request of the person decides what to make, and the person approves the result before the merge (agent.py).
    A task without a screen has no preview either: the person approves its plan after the review (screen.py)."""
    if agent.is_agent(task):
        if not record(task, agent.REQUEST).is_file():
            return (f"The request of the person is missing: {records(task)}/{agent.REQUEST}. Cancel the task, and "
                    "start it again right after the prompt of the request.")
        return _unreviewed(task)
    if quick.is_quick(task):
        return ""
    if screen.is_no_screen(task):
        return _plan_step(task)
    if task.status == "preview" or not task.approval:
        if task.shown_at and task.preview_sha and time.time() - task.shown_at <= approval.MAX_AGE and \
                digest(record(task, PREVIEW)) == task.preview_sha:
            return ("The person did not approve its preview yet. Wait for their reply. "
                    "Do not repeat the question or show this version again on progress or worker updates.")
        return (f"The person did not approve its preview yet. Write the preview at {records(task)}/{PREVIEW}, "
                f"show it with `akasha preview {task.id}`, and ask the person in the chat. When their own message "
                f"approves it, run `akasha approve {task.id}` (an answer in a choice tool such as AskUserQuestion is "
                "not a message of the person).")
    if digest(record(task, PREVIEW)) != task.approval.get("preview_sha"):
        return f"The preview changed after the approval. Show it again with `akasha preview {task.id}`."
    return _unreviewed(task)


def _unreviewed(task: Task) -> str:
    """What the plan of the task still needs before the build, or "": the pass of the akasha-reviewer agent, and the
    notes of the step for the build (notes.py). The notes come first: the agent that wrote the plan writes them
    before it returns, and the reviewer does not read them. Before both, the plan names its steps, their files, and
    each rule of the preview (steps.unready): the reviewer reads no plan that the check `scope` stops for that."""
    lacks = step_notes.missing(task, "plan")
    if review.passed(task):
        return lacks
    from akasha import steps
    stops = steps.unready(task)
    if stops:                                         # before the review: a repair after it asks for the review again
        return (f"The plan did not pass the review, and is not ready for it: {stops.replace(chr(10), '; ')}. Repair "
                f"{records(task)}/{PLAN} first, then ask the akasha-reviewer agent to review the plan of task "
                f"{task.id}.")
    if lacks and forms.written(record(task, PLAN)):
        return f"{lacks} Then ask the akasha-reviewer agent to review the plan of task {task.id}."
    return (f"The plan did not pass the review. Write {records(task)}/{PLAN} (the approach, and the work as steps), "
            f"ask the akasha-reviewer agent to review the plan of task {task.id}, and repair the plan until it "
            "passes." + review.told(task))


def _plan_step(task: Task) -> str:
    """Review all plan changes. Only a change of what the person approved asks them again."""
    missing = _unreviewed(task)
    if missing:
        return missing
    now = review.plan_digest(task)
    if task.approval.get("plan_sha") == now:
        return ""
    if task.status != "preview" or not task.shown_at or task.preview_sha != now:
        return (f"The person did not approve this plan yet. Show it with `akasha preview {task.id}`, then ask the "
                "person in the chat.")
    if time.time() - task.shown_at > approval.MAX_AGE:
        return f"The person saw the plan more than a day ago. Show it again: `akasha preview {task.id}`."
    return (f"Wait for the message of the person. Do not repeat the question on progress or worker updates. "
            f"When it approves the plan, run `akasha approve {task.id}`. Answer questions without changing the "
            "plan. Review requested changes again.")


def stage(task: Task, reviews: bool = False) -> str:
    """The step of the task now, for the record of the usage (usage.py): preview, plan, build, or land, and "" for
    a task that ended. `reviews`: the step of a reviewer that stops now: the review of the plan, or the review of
    the result, which comes after the checks passed once. A quick task has no plan: its review judges the change."""
    if reviews:
        return "result" if quick.is_quick(task) or (review.passed(task) and task.checks.get("commit")) else "review"
    if task.status in ("merged", "closed"):
        return ""
    if task.status == "landing":
        return "land"
    if quick.is_quick(task):
        return "build"
    if task.kind == "full" and (task.status == "preview" or not task.approval):
        return "preview"
    return "build" if not gate(task) else "plan"


def next_step(task: Task) -> str:
    """The next step of the task, for the agent engine."""
    if task.status == "merged" and task.checks.get("merge"):
        return f"Wait for the deployment: `akasha land {task.id} --wait 540` (shell timeout 600000 ms)."
    if task.status in ("merged", "closed"):
        return f"The task is {task.status}."
    if task.status == "landing":
        return _agent_landing(task) if agent.is_agent(task) else \
            f"Wait for the merge: `akasha land {task.id} --wait 540` (shell timeout 600000 ms)."
    if quick.is_quick(task):
        return _quick_step(task)
    if screen.is_no_screen(task) and (waits := _plan_step(task)):
        return waits
    if task.status == "preview":
        if not forms.written(record(task, PREVIEW)):
            return ("Ask the person only what changes the result and remains undecided after checking existing "
                    "rules and examples. Never ask them to classify or register a rule. Then write the preview "
                    f"at {records(task)}/{PREVIEW}: the decisions, the look (an HTML mockup of the screen, or a diagram "
                    "of the flow and the data), the values from data with their source and formula, and the rules "
                    "with an example each (akasha-build step 2).")
        lacks = step_notes.missing(task, "preview")
        if lacks:
            return lacks
        if not task.shown_at or digest(record(task, PREVIEW)) != task.preview_sha:
            return f"Show the preview: `akasha preview {task.id}`."
        if time.time() - task.shown_at > approval.MAX_AGE:
            return f"The person saw the preview more than a day ago. Show it again: `akasha preview {task.id}`."
        return (f"Wait for the message of the person. Do not repeat the question on progress or worker updates. "
                f"When it approves the preview, run `akasha approve {task.id}`. Answer questions without changing "
                "the preview. Revise it only for requested changes.")
    missing = gate(task)
    if missing:
        return missing
    waiting = pending(task)
    if waiting:
        listed = ", ".join(f"{part['name']} ({part['workcopy']})" for part in waiting)
        return (f"The workers build in the parts: {listed}. When each one is done, run `akasha join {task.id}`, then "
                f"`akasha check {task.id}`.")
    tree = Path(task.workcopy)
    if refuted(task):
        return (f"The checks ran again on the code of their last pass and failed ({', '.join(task.checks[REFUTED])}): "
                f"that pass does not count any more. Repair it, then run `akasha check {task.id}`.")
    if (work.dirty(tree) or task.checks.get("commit") != work.head(tree)) and not records_only(task):
        return f"Build the change in {task.workcopy}, then run `akasha check {task.id}`." + _steps_line(task)
    lacks = step_notes.missing(task, "build")
    if lacks:
        return f"{lacks} Then run `akasha check {task.id}` again: it saves the notes."
    if review.result_needed(task) and not review.result_passed(task):
        return (f"Ask the akasha-reviewer agent, in a new context, to review the result of task {task.id} (result "
                f"digest {review.result_digest(task)}): it reads the change against the preview and the plan. Repair "
                f"what it finds, run `akasha check {task.id}`, and ask again until it passes."
                + review.result_told(task))
    if not record(task, SUMMARY).is_file():
        what = ("the problem, the cause, what changed, what other areas it reaches, and how to undo it when a revert "
                "is not enough" if agent.is_agent(task) else
                "why, what changed, how to undo it when a revert is not enough")
        return (f"Write {records(task)}/{SUMMARY} ({what}), run `akasha check {task.id}` again, then `akasha land "
                f"{task.id}`.")
    return f"Land the task: `akasha land {task.id} --wait 540` (shell timeout 600000 ms)."


def _steps_line(task: Task) -> str:
    """How far the build is, and its next step, from the steps of the plan and the change (steps.py). "" without
    steps."""
    from akasha import steps
    tree = Path(task.workcopy)
    try:
        found = steps.parse(_text(record(task, PLAN)))
        said = steps.line(found, tree, checks.changed_files(tree, quick.base(tree))) if found else ""
    except (RuntimeError, OSError):
        said = ""
    return f" {said[0].upper()}{said[1:]}." if said else ""


def kind_of(task: Task) -> str:
    """The kind of a task for its stages (progress.py): full, no-screen, quick, or agent."""
    return "quick" if quick.is_quick(task) else "no-screen" if screen.is_no_screen(task) else \
        "agent" if agent.is_agent(task) else "full"


def progress_of(root: Path, task: Task, cost: bool = False):
    """How far the task is (progress.py): its facts from the task, the work copy, and the record of the usage. With
    `cost`, also the price of what it used so far, which reads the transcripts. Nothing of it stops a command."""
    from akasha import progress, steps
    kind, tree = kind_of(task), Path(task.workcopy)
    if kind == "no-screen":
        current = review.plan_digest(task)
        approved = bool(task.approval) and task.approval.get("plan_sha") == current
    elif kind == "full":
        page = record(task, PREVIEW)
        current = digest(page) if page.is_file() else ""
        approved = bool(task.approval) and task.approval.get("preview_sha") == current
    elif kind == "quick":
        # The review and the approval of a quick task hold the digest of its change and impact.md
        try:
            start = quick.base(tree) if tree.is_dir() else ""
            quick_files = quick.changes(tree, start, own_records(task)) if start else {}
            current = quick.digest(task, start) if quick_files else ""
        except (RuntimeError, OSError):
            current = ""
        approved = bool(current) and bool(task.approval) and task.approval.get("change_sha") == current
    else:
        current, approved = task.preview_sha, bool(task.approval)
    lines = usage.lines(root)
    phase, number = usage.timeline([line for line in lines if line.get("key") == usage.key(task)],
                                   usage.carried(task)).last()
    found, areas, now, outside, changed = [], [], "", 0, []
    if task.status not in ("merged", "closed") and tree.is_dir():
        try:
            changed = checks.changed_files(tree, quick.base(tree))
            found = steps.parse(_text(record(task, PLAN))) if kind != "quick" else []
        except (RuntimeError, OSError):
            pass
    done = steps.progress(found, tree, changed) if found else []
    following = next((step for step, ended in done if not ended), None)
    if following is not None:
        named = [path for path in following.files[:2] if path.rsplit("/", 1)[-1] not in following.title]
        now = f"{following.id} {following.title}" + (f" ({', '.join(named)})" if named else "")
    try:
        team = rules(root)
        planned = [item for step in found for item in step.files] or list(task.scope) or changed
        areas = sheets.areas_of(team, planned) or sorted({path.split("/")[0] for path in planned if "/" in path})
        outside = sum(1 for path in changed if found and not steps._planned(path, found)
                      and not steps._free(path, own_records(task)))
    except (config.ConfigError, OSError, RuntimeError):
        pass
    try:
        # A record that no commit has yet, for example the answer of a review, moves no task back to its build
        passed_now = bool(task.checks.get("commit")) and checks.passed(task.checks.get("status") or {}) and \
            tree.is_dir() and not refuted(task) and (
                records_only(task) or (not work.dirty(tree) and task.checks.get("commit") == work.head(tree)))
    except (RuntimeError, OSError):
        passed_now = False
    if kind == "quick":
        routine = bool(current and current == task.stats.get("routine") and passed_now)
        shown = task.status == "preview" and bool(task.shown_at) and bool(current) and not approved \
            and quick.shown_change(task) == current
        plan_ready, plan_passed = bool(current), routine or (bool(current) and quick.reviewed(task, current, quick_files))
        if routine:
            kind = "routine"
    else:
        shown = bool(task.shown_at) and bool(current) and task.preview_sha == current and not approved
        plan_ready = forms.written(record(task, PLAN)) and not step_notes.missing(task, "plan")
        plan_passed = review.passed(task)
    try:
        result_passed = review.result_passed(task)
    except RuntimeError as error:
        # git could not show the change. The hooks that call this keep no error (the end of a turn, the session
        # start): the cause goes to stderr, and the task keeps its other lines
        print(f"Akasha could not read the result of task {task.id}: {error}", file=sys.stderr)
        result_passed = False
    facts = progress.Facts(
        kind=kind, status=task.status, approved=approved, shown=shown, plan_ready=plan_ready,
        plan_passed=plan_passed, checks_passed=passed_now, result_needed=review.result_needed(task),
        result_passed=result_passed, deploying=task.status == "merged" and bool(task.checks.get("merge")),
        steps=(sum(1 for _step, ended in done if ended), len(done)),
        repair=(phase, number) if phase in progress.REPAIRS else ("", 0))
    price = None
    if cost:
        try:
            rows = usage.rows_of(usage.totals(root, task))
            price = usage.dollars(rows)[0] if rows else None
        except Exception:     # noqa: BLE001 — the price is only a part of the progress
            price = None
    return progress.build(task, facts, lines, areas, now, outside, price)


def progress_lines(root: Path, task: Task, cost: bool = False) -> list[str]:
    """The four lines of the progress for the person, and the snapshot in the stats of the task. [] when Akasha
    cannot tell it."""
    from akasha import progress
    try:
        found = progress_of(root, task, cost)
    except Exception:     # noqa: BLE001 — the progress never stops a command
        return []
    task.stats["progress"] = progress.snapshot(found)
    return progress.card(found)


def _agent_landing(task: Task) -> str:
    """The next step of an agent task in its landing: the merge waits for the approval of the result."""
    now = agent.digest(task)
    land_again = f"`akasha land {task.id} --wait 540` (shell timeout 600000 ms)"
    if not agent.missing(task):
        return f"Land the task: {land_again}."
    if task.shown_at and task.preview_sha == now:
        return (f"Wait for the message of the person: the relay gives it as the next prompt. When it approves the "
                f"result, run `akasha approve {task.id}`, then {land_again}; else change the work as the person tells.")
    return (f"Wait for the checks and the merge: {land_again}. When it says ASK, run `akasha result {task.id}`, give "
            "its text as your whole answer, and end the turn.")


def _quick_step(task: Task) -> str:
    tree = Path(task.workcopy)
    start = quick.base(tree)
    files = quick.changes(tree, start, own_records(task))
    if not files:
        return (f"Make the local change in {task.workcopy}. A matching regression test may be added. "
                f"Run akasha check {task.id} to verify the impact." if task.stats.get("auto") else
                f"Make the change in {task.workcopy}. Include a matching regression test when needed.")
    now = quick.digest(task, start)
    if task.stats.get("auto"):
        if not now or not task.checks.get("commit") or refuted(task) or \
                (work.dirty(tree) and not records_only(task)) or task.checks.get("commit") != work.head(tree):
            return f"Run akasha check {task.id} to verify the impact and update the records."
        if task.stats.get("routine") == now:
            return f"Team routine policy applies. Land with akasha land {task.id} --wait 540."
    if not now:
        return (f"Write {records(task)}/{quick.IMPACT}: each changed file, which screens use it, and why no other "
                "screen changes.")
    if not quick.reviewed(task, now, files):
        return (f"Ask the akasha-reviewer agent to review the change of the quick task {task.id} (change digest "
                f"{now}), and repair the change until it passes." + review.told(task))
    if not task.approval or task.approval.get("change_sha") != now:
        if task.status == "preview" and task.shown_at and quick.shown_change(task) == now:
            return (f"Wait for the message of the person. Do not repeat the question on progress or worker updates. "
                    f"When it approves the change, run `akasha approve {task.id}`; else change it as the person tells.")
        return f"Show the change to the person: `akasha preview {task.id}`, and ask in the chat."
    if not task.stats.get("auto") and (work.dirty(tree) or task.checks.get("commit") != work.head(tree) or refuted(task)):
        return f"Run `akasha check {task.id}`."
    if not record(task, SUMMARY).is_file():
        return (f"Write {records(task)}/{SUMMARY} (why, what changed, how to undo it when a revert is not enough), "
                f"run `akasha check {task.id}` again, then `akasha land {task.id}`.")
    return f"Land the task: `akasha land {task.id} --wait 540` (shell timeout 600000 ms)."


def _name_taken(root: Path, task: Task, branch: str, entries: list[board.Entry], online: bool) -> bool:
    """True when the name of the task is in use by a task that is open: on this computer, on the board, or on the
    server. A merged task of the same name does not hold the name: its records are in the archive under their date,
    and Akasha does not read the archive to find a name."""
    if any(other.id == task.id for other in all_local(root)) or \
            repo.git(root, "rev-parse", "-q", "--verify", f"refs/heads/{task.branch}").returncode == 0:
        return True
    if any(entry.task.id == task.id or entry.branch == task.branch for entry in entries):
        return True
    return online and repo.git(root, "ls-remote", "--exit-code", "origin",
                               f"refs/heads/{task.branch}").returncode == 0


def context(root: Path, task: Task, scope: list[str] | None = None, *, review: bool = False) -> list[str]:
    """Keep reviewers isolated from all worker notes, including the error path."""
    from akasha import context as output, steps
    tree = Path(task.workcopy)
    notes = [] if review else step_notes.handoff(task)
    if not review and task.check_output and task.status not in ("merged", "closed"):
        notes.insert(0, f"Last failure · akasha status {task.id} --brief · "
                        + diagnostics.compact(task.check_output, 600))
    try:
        changed = list(quick.changes(tree, quick.base(tree), own_records(task))) if task.base else []
        title = task.title
        if review:
            plan = steps.parse(_text(record(task, PLAN)))
            planned = [p for step in plan for p in step.files + step.tests]
            scope = list(dict.fromkeys([*(scope or ()), *changed, *planned, *task.scope]))
        elif not scope and task.notes and step_notes.now(task) == "build":
            plan = steps.parse(_text(record(task, PLAN)))
            pending_step = next((step for step, done in steps.progress(plan, tree, changed) if not done), None)
            if pending_step:
                scope = pending_step.files + pending_step.tests
                step_title = pending_step.title or title
                title = " ".join(dict.fromkeys([title, step_title]))
                notes.append(f"Build {pending_step.id} · {step_title} · see plan.md for the approved scope and tests")
        scope = scope or list(dict.fromkeys(changed + task.scope))
        handoff = {} if review else task.stats.get("handoff") or {}
        if handoff.get("commit"):
            notes.insert(0, f"Handoff at {handoff['commit'][:10]} · {handoff['state']} · {len(changed)} changed files")
        facts = codemap.start_lines(rules(root), tree, root, scope, title, collect=True, review=review)
        if review:
            source = PREVIEW if task.approval.get("preview_sha") else PLAN
            facts.insert(0, output.ContextItem("review", f"Review · {records(task)}/{source} · "
                                               f"compare {PLAN} with {len(changed)} changed files", 0))
        return output.render([*output.handoff(notes), *facts])
    except (RuntimeError, OSError) as error:
        return output.render([*output.handoff(notes), f"Could not read the code map ({error}). Try akasha find."])


def start(root: Path, title: str, name: str = "", scope: tuple[str, ...] = (),
          fast: bool = False, no_screen: bool = False, *, automatic: bool = False) -> tuple[Task, list[str]]:
    """Record a new task: a work copy on a new branch from the latest default branch, and a draft pull request on
    the board. Return the task and the other tasks that plan the same files. `fast` makes a quick task, and
    `no_screen` a task without a screen of an administrator, whose plan the person approves (screen.py). An agent
    account always makes an agent task, from the last prompt of its session (agent.py). The CLI requests automatic
    selection. Small changes stay with one worker. Each step of a full task has its own context."""
    branch = repo.default_branch(root)
    online = board.available(root)
    if online and repo.fetch(root, branch).returncode:
        raise RuntimeError(f"git cannot fetch {branch} from origin. Examine the network and the GitHub login of git")
    team = rules(root)                                 # the rules after the fetch: a raise of the version counts now
    old = version.mismatch(team.version, root=root)    # an Akasha of another version runs other rules than the server
    if old:
        raise ValueError(old)
    owner = (repo.me(root) if online else "") or repo.person(root, kept=False)
    patterns = [config.pattern(item) for item in scope]
    if no_screen:
        if fast:
            raise ValueError("a quick task has no plan: start a task without a screen without --quick")
        problem = screen.start_problem(team, owner, patterns, repo.paths(root, team.record_roots))
        if problem:
            raise ValueError(problem)
    request = _request(root, team, owner, fast)
    estimate = None
    if automatic and not (request or fast or no_screen):
        start_at = f"origin/{branch}" if online else "HEAD"
        # This is only an initial estimate. Checks on a real diff never take a graph from a local cache.
        estimate_graph = None
        if patterns and len(patterns) <= impact.MAX_FILES and not any(set("*?[") & set(p) for p in patterns):
            estimate_graph = codemap.Map(root, team, root, commit=start_at).graph
        estimate = impact.assess(team, root, start_at, scope=patterns, graph=estimate_graph)
        fast = not estimate.problems
    task = Task(id=new_id(title, name), title=title.strip(), scope=patterns, records_dir=team.records_dir,
                stats={"uid": usage.new_uid()},
                kind="agent" if request else "quick" if fast else screen.KIND if no_screen else "full")
    # For the retro: the Akasha that started the task, and its kind at the start (a quick task can become a full one)
    task.stats["akasha"] = {"started": VERSION, "as": task.kind}
    # A 2.4.0 server only understands whole-plan approvals. Keep active tasks on their original policy.
    if no_screen and (not team.version or version.number(team.version) >= (2, 4, 1)):
        task.stats["separate_decisions"] = True
    task.stats["started_at"] = time.time()
    task.branch = team.branch_prefix + task.id
    task.records_name = task.id
    task.notes = step_notes.parts(task.kind)
    if estimate and fast:
        task.stats["auto"] = True
    entries = board.read(root) if online else []
    if entries is None:
        raise RuntimeError("gh cannot read the board. Log in to GitHub: gh auth login. Then do the step again")
    if _name_taken(root, task, branch, entries, online):
        raise ValueError(f"the name {task.id} is in use by another task, now or before. Give another name with --name")
    task.owner = owner
    if request:
        task.status = "approved"                      # no preview: the request decides what to make
    path = root / team.work_dir / task.id
    work.exclude(root, team.work_dir)
    work.leave_out(root, team.archive_dir)            # the main checkout holds no archive either, where git allows
    task.base = work.create(root, path, task.branch, f"origin/{branch}" if online else "HEAD",
                            archive=team.archive_dir)
    task.workcopy = str(path)
    record(task, PREVIEW).parent.mkdir(parents=True, exist_ok=True)
    if request:
        agent.write_request(task, request)
    save(root, task)
    notes = [f"overlap — {line}" for line in board.overlaps(task, [], entries, team.record_roots)]
    if estimate:
        reason = estimate.problems[0] if estimate.problems else "provisional until the checks read the diff"
        notes.append(f"workflow — {estimate.mode} · {reason}")
    if task.notes:
        notes.append("Use a fresh worker per stage · " + " → ".join(task.notes) + " · hand off in notes.md")
    locked = checks.touches(task.scope, checks.locked(team, task.owner))
    if locked:
        notes.append(f"admin only — the task plans {', '.join(locked[:3])}, which only an administrator changes. "
                     f"Plan without it, or ask an administrator: `akasha help {task.id} \"<what the task needs>\"`")
    # A quick task holds for each person: the core of an administrator is no quick change either
    planned = {}
    graph = estimate.graph if estimate else None
    if task.scope and not (fast and estimate) and (fast or not core.exempt(team, task.owner)):
        graph = graph or codemap.Map(path, team, root).graph
        planned = core.planned(team, path, task.scope, graph=graph)
    if planned and fast:
        notes.append(f"not quick — {', '.join(f'{name} ({why})' for name, why in planned.items())}. Other areas use "
                     f"these files: run `akasha upgrade {task.id}` for a full task with a preview and a plan")
    elif planned:
        notes.append(f"core — {', '.join(f'{name} ({why})' for name, why in planned.items())}. Other areas use "
                     "these files: use what they have, and extend them when the task needs it. A change of their "
                     "existing lines waits for an approval of an administrator. Do not copy their code into a new "
                     "function to go around it")
    planned_data = [] if request or fast else checks.touches(task.scope, team.data_paths)
    if planned_data and no_screen:
        notes.append(f"data — the task plans {', '.join(planned_data[:3])}, which make data that people see. Define "
                     "each value in plan.md: its source, formula, value now, and check")
    elif planned_data:
        notes.append(f"data — the task plans {', '.join(planned_data[:3])}, which make data that people see. Mark each "
                     "value of the preview and define its source, formula, value, and check (akasha-build step 2)")
    _forms(team, task)
    task.session, task.active_at = approval.session(root, sure=True), time.time()     # the session that starts it
    save(root, task)
    try:                                              # what the repository has, before the AI plans new code
        shown = codemap.start_lines(team, path, root, task.scope, task.title, graph=graph)
        notes += shown
        task.stats["context"] = {"chars": len("\n".join(shown)), "candidates": sum(
            line.startswith(("registered —", "match —", "nearby —")) for line in shown)}
        save(root, task)
    except (RuntimeError, OSError) as error:
        notes.append(f"map — Akasha could not read the code ({error}). `akasha map` shows it")
    if online:
        pushed = ""
        try:
            # No CI run for a commit without a change: GitHub skips the workflows of a head commit with [skip ci]
            work.commit(path, f"akasha: start {task.title} [skip ci]", allow_empty=True)
            work.push(path, task.branch, adopt=False)         # rejected: another task took the name a moment ago
            pushed = work.head(path)
            task.pr = pr.create(root, task, branch)
        except RuntimeError as error:                 # undo the start, so that the same step can run again
            if pushed:                                # only the commit of this start: never the branch of another task
                repo.git(root, "push", "-q", f"--force-with-lease=refs/heads/{task.branch}:{pushed}", "origin",
                         f":refs/heads/{task.branch}", timeout=60)
            work.remove(root, path, task.branch, force=True)
            forget(root, task.id)
            if "rejected" in str(error):
                raise ValueError(f"the name {task.id} is in use by another task. Give another name with --name") \
                    from None
            raise
        task.number = pr.number(task.pr)
        save(root, task)
        if not pr.update(root, task):                 # the pull request carries the state of the task: tell it now
            notes.append(f"GitHub did not take the update of the pull request #{task.number}, so it does not show "
                         f"the state of the task.{pr.refused(root, task)} The next step writes it again")
        board.forget(root)
    usage.note_event(root, task, "start", stage(task), task_kind=kind_of(task))
    return task, notes + _prepare(team, path)        # after the pull request: a slow setup does not lose the task


def _request(root: Path, team: Team, owner: str, fast: bool) -> str:
    """The request of the person for an agent account, or "" for a person. A person cannot make an agent task, and
    an agent account cannot make a task with a preview or a quick task: the GitHub name decides."""
    if not agent.account(team, owner):
        return ""
    if fast:
        raise ValueError("an agent account makes agent tasks only: start it without --quick")
    request = agent.kept_request(root, approval.session(root))
    if not request:
        raise ValueError("an agent task starts from the request of a person: the last prompt of this session, in the "
                         "last ten minutes. Akasha found none. Start the task right after the prompt of the request")
    return request


def _prepare(team: Team, path: Path) -> list[str]:
    """Run the setup command of the team in a new work copy, for example npm ci."""
    if not team.setup:
        return []
    status, detail = checks.shell(team.setup, path)
    return [] if status == "PASS" else [f"note — the setup command failed in the work copy: {diagnostics.compact(detail, 300)}"]


def _simple_preview(title: str, text: str) -> str:
    lines = "".join(f"<p>{html.escape(line)}</p>" for line in text.splitlines() if line.strip())
    return (f'<!doctype html><html><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<body style="font-family:sans-serif;max-width:720px;margin:40px auto;line-height:1.6">'
            f'<h1>{html.escape(title)}</h1><section id="akasha-decisions">{lines}</section></body></html>\n')


def _quick_preview(root: Path, task: Task) -> None:
    """Make the preview of a quick task from its change. The change must be a quick one, with impact.md and a review
    that passed, or of only text for people (quick.needs_review)."""
    tree = Path(task.workcopy)
    found = quick.problems(rules(root), tree, quick.base(tree), own=own_records(task))
    if found:
        raise ValueError("this is not a quick change: " + "; ".join(found[:5]) + f". Run `akasha upgrade {task.id}`")
    now = quick.digest(task)
    if not now:
        raise ValueError(f"write {records(task)}/{quick.IMPACT} first: each changed file, which screens use it, and "
                         "why no other screen changes")
    if not quick.reviewed(task, now):
        raise ValueError(f"the akasha-reviewer agent did not pass this version of the change (digest {now}) yet")
    path = record(task, PREVIEW)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(quick.preview_text(task), encoding="utf-8")


def _open(command: str, path: Path, tree: Path) -> str:
    """Open the preview for the person, and tell where: with the command of the team ([preview] open), which gets the
    path as its last argument, else in the default browser. Only this function opens a preview: the agent engine
    opens it nowhere else. A command that fails does not hide the preview: the browser opens it."""
    if command:
        try:
            done = subprocess.run(f'{command} "{path}"', shell=True, cwd=tree, capture_output=True,
                                  timeout=OPEN_SECONDS)
        except subprocess.TimeoutExpired:
            return f"with the command of the team ([preview] open), which did not end in {OPEN_SECONDS} seconds"
        if done.returncode == 0:
            return "with the command of the team ([preview] open)"
        why = checks._decode(done.stdout + done.stderr).strip()[-200:] or f"exit code {done.returncode}"
        webbrowser.open(path.resolve().as_uri())
        return f"in the browser, because the command of [preview] open failed ({why})"
    webbrowser.open(path.resolve().as_uri())
    return "in the browser"


def _seen(task: Task, sha: str, session: str) -> bool:
    """True when the person saw this very version of the preview in this session, in the last day: a second window
    would show nothing new."""
    return bool(task.shown_at) and task.preview_sha == sha and task.shown_in == session and \
        time.time() - task.shown_at <= approval.MAX_AGE


def preview(root: Path, task_id: str, text: str = "", show: bool = True, again: bool = False) -> tuple[Task, str]:
    """Show the preview to the person and wait for the approval. A preview that changed after an approval needs a new
    approval. `text` makes a plain preview for a change without a screen, when the file is not there.

    Each version of a preview opens one window. For the version that the person already saw in this session, the
    command examines the preview and changes nothing: no window, and the answer of the person since then still
    counts. `again` opens the window once more, when the person asks for it."""
    task = load(root, task_id)
    holder = taken(root, task)
    if holder:
        raise ValueError(f"@{holder} holds task {task.id} now. Run `akasha tidy` to remove the copy on this computer")
    if screen.is_no_screen(task):
        return _show_plan(root, task)
    path = record(task, PREVIEW)
    if quick.is_quick(task):
        _quick_preview(root, task)
    if text and not forms.written(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_simple_preview(task.title, text), encoding="utf-8")
    if not forms.written(path):
        raise ValueError(f"write the preview first: {path}" + (" (fill the form, and delete its first line)"
                                                              if path.is_file() else ""))
    _examine_preview(root, task, path)
    lacks = step_notes.missing(task, "preview")
    if lacks:                                         # the agent that wrote the preview is still there to write them
        raise ValueError(lacks)
    opener, tree = rules(root).preview_open, Path(task.workcopy)
    sha, session = digest(path), approval.session(root)
    if _seen(task, sha, session) or (task.status == "approved" and task.approval.get("preview_sha") == sha):
        if again and show:
            return task, (f"Opened {path} again {_open(opener, path, tree)}. It is the version that the person "
                          f"already saw. next: {next_step(task)}")
        return task, (f"The preview {path} did not change since the person saw it: Akasha opened no window again, and "
                      f"the answer of the person since then still counts. next: {next_step(task)} Only when the "
                      f"person asks to see it again: `akasha preview {task.id} --open`.")
    changed = bool(task.approval) and task.approval.get("preview_sha") != sha
    if changed:
        task.approval, task.status = {}, "preview"
        evidence.forget(task)
    # Claude Code gives its commands the session: only a message of that session, after now, approves this preview
    task.preview_sha, task.shown_at, task.shown_in = sha, time.time(), session
    task.heard = {}
    told.shown(root, task)
    save(root, task)
    from akasha import questions
    questions.presented(root, task)
    usage.note_event(root, task, "shown", stage(task) if changed else None, digest=sha)
    if board.available(root) and task.number:
        # Only a record: no run of the CI. The push of the landing runs it
        work.commit(Path(task.workcopy), f"akasha: preview of {task.title} [skip ci]")
        try:
            work.push(Path(task.workcopy), task.branch)
        except RuntimeError:
            pass                                      # the next push sends it
        pr.update(root, task)
    if show:
        shown = (f"Showed {path} {_open(opener, path, tree)}. Akasha opened it for the person: open it nowhere "
                 "else, and do not show this version again.")
    else:
        shown = f"Preview ready at {path}. No window was opened (--no-open). Show this version to the person once."
    renewed = " The preview changed after the approval, so the person approves it again." if changed else ""
    return task, (f"{shown}{renewed} If several tasks wait, bind the question with `akasha ask <task> ...` "
                  "first. Tell the person in simple words what they see, and ask them "
                  "in plain chat whether to build it like this, or what to change. When their own message approves "
                  f"it, run `akasha approve {task.id}`. Do not ask with AskUserQuestion or another choice tool: only a "
                  "message that the person types counts. After a repair of the preview, examine it with `akasha "
                  f"preview {task.id} --check`, which shows nothing; show only a version that the person did not see.")


def preview_check(root: Path, task_id: str) -> str:
    """`akasha preview <task> --check`: examine the preview as `akasha preview` does, and change nothing: no state
    of the task, no commit, no push, and nothing is shown. A step in a new context uses it; the main session then
    runs `akasha preview`, which examines it again and shows it to the person."""
    task = load(root, task_id)
    if quick.is_quick(task) or screen.is_no_screen(task) or agent.is_agent(task):
        raise ValueError(f"task {task.id} has no preview to write: {next_step(task)}")
    path = record(task, PREVIEW)
    if not forms.written(path):
        raise ValueError(f"write the preview first: {path}" + (" (fill the form, and delete its first line)"
                                                              if path.is_file() else ""))
    _examine_preview(root, task, path)
    lacks = step_notes.missing(task, "preview")
    return (f"The preview {path} passes its check. " + (f"{lacks} Then the" if lacks else "The")
            + f" main session shows it to the person: `akasha preview {task.id}`.")


def brief(root: Path, task_id: str) -> str:
    """`akasha status <task> --brief`: one screen for a step in a new context and for the main session that leads
    the steps. The kind, the paths, the next step, the digest of the input of the review, what stops the task, and
    the guides of the team. Long texts stay in the records: it names their path."""
    task, team = load(root, task_id), rules(root)
    sha = review.subject_digest(task)
    kind, state = quick.display(task, sha)
    lines = [f"{task.id} · {task.title} · {kind} · {state}" + (f" · {task.pr}" if task.pr else ""),
             f"work copy: {task.workcopy}", f"records: {Path(task.workcopy) / records(task)}",
             f"next: {next_step(task)}"]
    lines += progress_lines(root, task, cost=True)
    if sha:
        said = "team routine policy" if task.stats.get("routine") == sha else (
            task.review.get("verdict") if task.review.get("plan_sha") == sha else "no review of this version")
        lines.append(f"review: {said} · digest {sha}"
                     + (f" · the answer is in {record(task, review.REVIEW)}" if task.review else ""))
    unmarked = review.missed(root, task)
    if unmarked:
        lines.append(unmarked)
    stops = "" if task.status in ("merged", "closed", "landing") else gate(task)
    if stops:
        lines.append(f"stops: {stops}")
    failed = failed_line(task)
    if failed:
        lines.append(failed)
    if task.status not in ("merged", "closed", "landing", "preview") and not stops:
        said = _steps_line(task).strip()
        if said:
            lines.append(said[0].lower() + said[1:].rstrip("."))
        if review.result_needed(task) and task.result:
            now = review.result_digest(task)
            said = task.result.get("verdict") if task.result.get("sha") == now else "no review of this code"
            lines.append(f"result: {said} · digest {now} · the answer is in {record(task, review.RESULT)}")
    noted = "" if task.status in ("merged", "closed", "landing") else step_notes.line(task)
    if noted:
        lines.append(noted)
    names = {"preview": "before the preview", "plan": "before the plan", "build": "while you build",
             "review": "for the reviewer"}
    lines += [f"guides {names[step]}: {', '.join(files)}" for step, files in team.guides.items() if step in names]
    if team.models:
        lines.append("models — " + " · ".join(f"{step}: {name}" for step, name in team.models.items())
                     + " (start the agent of that step with this model)")
    waits = task.status == approval._wanted(task) and bool(task.shown_at)
    if not waits and task.status not in ("merged", "closed"):
        # A session that holds the whole talk can start again here: the records and this status hold the task
        lines.append(f"safe point: a new session loses nothing here. It continues with `akasha status {task.id} "
                     "--resume`")
    return "\n".join(lines)


def _proposals(team: Team) -> bool:
    """The server must be able to check that the build registered a proposed definition."""
    return not team.version or version.number(team.version) >= (2, 4, 2)


def _examine_preview(root: Path, task: Task, path: Path) -> None:
    """The check of a preview before the person sees it: the box of the decisions, the specification (the rules,
    the values, the definitions), and the check of the team. ValueError with what to repair."""
    shown = path.read_text(encoding="utf-8", errors="replace")
    if DECISIONS not in shown:
        raise ValueError(f'the preview has no box of the decisions. At the top of {path}, add <section '
                         f'id="akasha-decisions"> with each question that you asked and the answer of the person')
    if not quick.is_quick(task):
        team = rules(root)
        found = spec.problems(shown, data_required=bool(checks.touches(task.scope, team.data_paths)))
        if found:
            raise ValueError(f"the preview {path} does not specify the change yet: " + "; ".join(found[:5]))
        if team.definitions_on:                       # each value of the screen names its definition, or is local
            found = definitions.preview_problems(shown, _definition_keys(Path(task.workcopy)),
                                                 proposals=_proposals(team))
            if found:
                raise ValueError(f"the preview {path} does not name the definition of each value: "
                                 + "; ".join(found[:5]))
        if team.preview_check:                        # the check of the team, once, before the person sees the preview
            status, detail = checks.shell(f'{team.preview_check} "{path}"', Path(task.workcopy))
            if status != "PASS":
                raise ValueError(f"the check of the preview ([preview] check) did not pass:\n{detail}")


def _show_plan(root: Path, task: Task) -> tuple[Task, str]:
    """Show exactly the part of the reviewed plan the person decides."""
    if not review.passed(task):
        raise ValueError("the akasha-reviewer agent did not pass this version of the plan yet. " + _unreviewed(task))
    lacks = step_notes.missing(task, "plan")
    if lacks:
        raise ValueError(lacks)
    scope = decisions.current(task)
    sha = scope.digest if scope else digest(record(task, PLAN))
    if not sha:
        raise ValueError("the plan is missing")
    if task.approval.get("plan_sha") == sha:
        return task, f"The current plan is covered by the existing approval. Do not ask again. next: {next_step(task)}"
    session = approval.session(root)
    if _seen(task, sha, session):
        return task, f"The person has already seen this version. Keep their reply. next: {next_step(task)}"
    changed = bool(task.approval)
    task.approval, task.status = {}, "preview"
    evidence.forget(task)
    task.stats["shown_decisions"] = bool(scope)
    task.preview_sha, task.shown_at, task.shown_in = sha, time.time(), session
    task.heard = {}
    told.shown(root, task)
    save(root, task)
    from akasha import questions
    questions.presented(root, task)
    usage.note_event(root, task, "shown", digest=sha)
    if board.available(root) and task.number:
        work.commit(Path(task.workcopy), f"akasha: plan of {task.title} [skip ci]")
        try:
            work.push(Path(task.workcopy), task.branch)
        except RuntimeError:
            pass                                      # the next push sends it
        pr.update(root, task)
    if scope:
        files = ", ".join(scope.protected) or "none"
        prompt = ("Show only the changed decisions or risks and ask once for approval of that change."
                  if changed else "Show the decisions, risks and protected files in plain chat. Ask once for approval.")
        return task, (f"Reviewed plan: {record(task, PLAN)}. {prompt} After a clear reply run "
                      f"`akasha approve {task.id}`. For multiple pending tasks, bind the intended question first "
                      f"with `akasha ask <task> ...`.\n{scope.text}\nProtected files: {files}")
    again = " The plan changed after the approval, so the person approves it again." if changed else ""
    return task, (f"The plan {record(task, PLAN)} passed the review.{again} Show it to the person in the chat: the "
                  "approach, each step with its files and its tests, the risks, and how to undo it when a revert "
                  "is not enough, with the path of plan.md. If several tasks wait, bind the question with "
                  "`akasha ask <task> ...` first. Then ask in plain chat whether to build it like this, or "
                  "what to change. "
                  f"When their own message approves it, run `akasha approve {task.id}`. Do not ask with "
                  "AskUserQuestion or another choice tool: only a message that the person types counts.")


def _subject(task: Task) -> tuple[str, Path, str]:
    """What the person approves now: its kind, its file, and its digest."""
    if quick.is_quick(task):
        return "the change", record(task, PREVIEW), quick.digest(task)
    if agent.is_agent(task):
        return "the result", record(task, SUMMARY), agent.digest(task)
    if screen.is_no_screen(task):
        if scope := decisions.current(task):
            return "the decisions, risks and protected files in the plan", record(task, PLAN), scope.digest
        return "the plan", record(task, PLAN), review.plan_digest(task)
    return "the preview", record(task, PREVIEW), digest(record(task, PREVIEW))


def confirm_here(task: Task, ask=input, shown=print, terminal=None) -> None:
    """The approval of a person in their own terminal, where the agent engine has no hook for their message:
    show what they approve, and take the name of the task that they type. ValueError when this is no terminal,
    the name is another one, the input ends, or the subject changed while the person read: then nothing is
    written. It sees only that a terminal is there. It does not prove that a person typed."""
    is_terminal = sys.stdin.isatty() if terminal is None else terminal
    if not is_terminal:
        raise ValueError("`akasha approve <task> --here` is for the person, in their own terminal. The shell of an "
                         "agent engine is no terminal: ask the person to run it")
    what, path, before = _subject(task)
    if not before:
        raise ValueError(f"{what} of task {task.id} is not there yet")
    shown(f"Task: {task.title} ({task.id})\nWork copy: {Path(task.workcopy).resolve()}\nBranch: {task.branch}\n"
          f"You approve {what}: {path.resolve()}\nDigest: {before}\n"
          f"To approve it as it is, type the name of the task ({task.id}) and press Enter. Anything else "
          "approves nothing.")
    try:
        typed = ask("> ").strip()
    except (EOFError, KeyboardInterrupt):
        raise ValueError("nothing was typed: no approval") from None
    if typed != task.id:
        raise ValueError(f"the name of the task is {task.id}: no approval")
    if _subject(task)[2] != before:
        raise ValueError(f"{what} changed while you read it: no approval. Look at it again")


def _approval_subject(task: Task) -> tuple[str, str]:
    """Check what is eligible now. A quick task also approves the change behind the preview."""
    change = quick.digest(task) if quick.is_quick(task) else ""
    if quick.is_quick(task) and (not change or quick.shown_change(task) != change):
        raise ValueError(f"the change moved after the person saw it. Show it again with `akasha preview {task.id}` "
                         "and ask again")
    if change and not quick.reviewed(task, change):
        raise ValueError(f"the change of {task.id} needs its review before approval")
    outcome = agent.digest(task) if agent.is_agent(task) else ""
    if screen.is_no_screen(task):
        if not review.passed(task):
            raise ValueError("the plan changed after its review. " + _unreviewed(task))
        outcome = review.plan_digest(task)
    return change, outcome


def _publish_approval(root: Path, task: Task) -> None:
    """Finish an existing local approval. A grouped retry can repeat these writes without a second decision."""
    evidence.keep(task)
    if task.kind == "full":
        forms.put(record(task, PLAN), forms.PLAN)
    if board.available(root) and task.number:
        if not pr.update(root, task) and task.approval.get("group_reply"):
            raise RuntimeError(f"could not update pull request #{task.number}")
    usage.note_event(root, task, "approved", stage(task))


def approve(root: Path, task_id: str, here: bool = False, *, session_id: str | None = None,
            group: dict | None = None, **terminal) -> tuple[Task, str]:
    """Record the approval of the person from their last message after the preview, in this session. `here`: the
    person approves in their own terminal (confirm_here), for an agent engine without a hook for their words."""
    task = load(root, task_id)
    if here:
        confirm_here(task, **terminal)
    change, outcome = _approval_subject(task)
    session = approval.session(root, sure=True) if session_id is None else session_id
    problem = approval.approve(root, task, session, outcome, typed=here, group=group, change=change)
    if problem:
        raise ValueError(problem)
    _publish_approval(root, task)
    if screen.is_no_screen(task):
        renewal = ("Review implementation changes again without asking the person. Only changes to decisions, "
                   "risks, other approved sections or protected files need their approval."
                   if task.approval.get("basis") == "decisions" else
                   "A change of the plan after now needs a new review and a new approval.")
        return task, (f"Recorded the approval of the plan by {task.approval['by']}: \"{task.approval['words']}\". "
                      "Next, without stopping: build each step of the plan, run `akasha check`, ask the "
                      f"akasha-reviewer agent to review the result, write summary.md, and run `akasha land`. {renewal}")
    if outcome:
        return task, (f"Recorded the approval of {task.approval['by']}: \"{task.approval['words']}\". Next, without "
                      f"stopping: run `akasha land {task.id} --wait 540` (shell timeout 600000 ms). A change of the "
                      "code or of summary.md after now needs a new approval.")
    if change:
        if task.stats.get("auto"):
            return task, f"Recorded the change approval. {next_step(task)}"
        return task, (f"Recorded the approval of {task.approval['by']}: \"{task.approval['words']}\". Next, without "
                      f"stopping: run `akasha check {task.id}`, write summary.md, check again, and run `akasha land`. "
                      "A change of the code after now needs a new review and a new approval.")
    return task, (f"Recorded the approval of {task.approval['by']}: \"{task.approval['words']}\". Do not ask the person "
                  "anything more unless the plan must change what they approved. Next, without stopping: write "
                  "plan.md in the records folder of the task (the work as steps), ask the akasha-reviewer agent to "
                  "review the plan until it passes, build each step, run `akasha check`, ask the akasha-reviewer "
                  "agent to review the result, write summary.md, and run `akasha land`."
                  + (f" The plan and the build each start in a new context, from {records(task)}/{step_notes.NOTES}, "
                     f"and each ends with its part of it (`akasha notes {task.id}`)." if task.notes else ""))


def result(root: Path, task_id: str) -> str:
    """The text of the result of an agent task for the person, when the landing asked for it (ASK): the checks of
    GitHub passed on this work. Only a message of this session, after now, approves it."""
    task = load(root, task_id)
    if not agent.is_agent(task):
        raise ValueError(f"task {task.id} is not an agent task: its person approves a preview (`akasha preview "
                         f"{task.id}`)")
    tree = Path(task.workcopy)
    if task.status != "landing" or task.checks.get("asked") != work.head(tree) or work.dirty(tree):
        raise ValueError(f"the landing did not ask for this work yet. Run `akasha land {task.id} --wait 540`: it asks "
                         "when the checks of GitHub passed")
    text = agent.show(root, task, approval.session(root))
    told.shown(root, task)
    save(root, task)
    usage.note_event(root, task, "shown")
    if board.available(root) and task.number:
        pr.update(root, task)
    return text


def self_review(root: Path, task_id: str, verdict: str) -> Task:
    """Record a review that the agent engine did itself, where the agent engine has no reviewer agent. The pull
    request tells that it was not the reviewer agent."""
    if os.environ.get("CLAUDECODE") == "1":
        raise ValueError("Claude Code has the akasha-reviewer agent: ask it to review the plan")
    if rules(root).review_command:
        raise ValueError("the team has a reviewer command ([review] command): run `akasha review <task>` without "
                         "--verdict. A review of the agent engine itself does not count here")
    task = load(root, task_id)
    if verdict.upper() == "PASS" and review.knowledge_plan(task):
        raise ValueError("team knowledge needs independent review with R3 and V4 evidence")
    if review.result_needed(task) and review.passed(task) and task.checks.get("commit") == work.head(
            Path(task.workcopy)) and not work.dirty(Path(task.workcopy)) and not refuted(task):
        # The plan passed and the checks passed on this work: the review is of the result
        sha = review.result_digest(task)
        if task.result.get("source") == "reviewer" and task.result.get("sha") == sha:
            raise ValueError("the reviewer agent already judged this result: repair it")
        review.note_result(root, task, verdict, sha, "self")
        review.keep_result(task, "The agent engine reviewed the result itself: it has no reviewer agent.")
        return task
    if review.result_needed(task) and review.passed(task):
        # The plan passed, and the checks did not pass on the work as it is: a verdict now would be one of the
        # result, written over the review of the plan
        raise ValueError(f"the plan of task {task.id} passed its review already. The review of the result comes "
                         f"after the checks pass on the work as it is: run `akasha check {task.id}`")
    sha = review.subject_digest(task)
    if not sha:
        raise ValueError(f"write {record(task, quick.IMPACT)} first" if quick.is_quick(task) else
                         f"write {', '.join(review.INPUTS.get(task.kind, review.INPUTS['full']))} in "
                         f"{records(task)}/ first: the review reads each of them")
    if task.review.get("source") == "reviewer" and task.review.get("plan_sha") == sha:
        raise ValueError("the reviewer agent already judged this version: repair it")
    review.note(root, task, verdict, sha, "self", read=None if quick.is_quick(task) else review.inputs(task))
    review.keep(task, task.review["verdict"], sha, "The agent engine reviewed it itself: it has no reviewer agent.")
    return task


def check(root: Path, task_id: str, only: tuple[str, ...] = ()) -> tuple[checks.Result, list[str]]:
    """Run the checks of the team in the work copy. When each check passes, save the work as a commit and push it.
    A task that is not ready to build gets no commit: where no hook stops an edit, this is the first place that asks
    for the approval of the person and the review of the plan. One check alone (`only`) makes no commit, and runs."""
    team, task = rules(root), load(root, task_id)
    # Before the commit: a task of another session stops here too, where no hook stops an edit
    taken_by = "" if only else guard.other_session(task, approval.session(root)) if task.session else ""
    missing = archive.sync(root, team, task) or taken_by or ("" if only else gate(task))
    if missing:
        return checks.Result({GATE: "FAIL"}, {GATE: missing}), []
    tree = Path(task.workcopy)
    work.add_all(tree)                   # some checks list the files with git ls-files: new files must be in the index
    if not only and records_only(task, team):
        try:
            notes = save_records(root, team, task)
        except RuntimeError as error:
            return checks.Result({UNCHANGED: "FAIL"}, {UNCHANGED: str(error)}), []
        return checks.Result(dict(task.checks.get("status") or {}), {}), notes
    # The changes of the task only: after a merge of the default branch, its newer files are not changes of the task
    base = repo.git(tree, "merge-base", "HEAD", f"origin/{repo.default_branch(root)}").stdout.strip() or task.base
    assessment = None
    if not only and quick.is_quick(task) and task.stats.get("auto"):
        assessment = impact.assess(team, tree, base, own_records(task))
        if assessment.problems:
            upgrade(root, task.id)
            why = " · ".join(assessment.problems[:4])
            return checks.Result({QUICK: "FAIL"}, {QUICK: f"Upgraded to full and kept the edits. {why}. "
                                 f"Run akasha status {task.id} --brief."}), []
        if not assessment.files:
            return checks.Result({QUICK: "FAIL"}, {QUICK: "No product change to check."}), []
        impact.write(task, assessment)
        if task.approval and task.approval.get("change_sha") != quick.digest(task, base):
            task.approval, task.heard, task.status = {}, {}, "preview"
            task.shown_at, task.shown_in, task.preview_sha = 0.0, "", ""
            evidence.forget(task)
        work.add_all(tree)
    # The passing commit must contain precisely the files the checks read, including generated records.
    started, checked = ("", "") if only else (work.head(tree), work.tree_id(tree))
    before = set(work.untracked(tree))
    changed = checks.changed_files(tree, base)
    result = checks.run(checks.ruled_anew(team, task.checks), tree, changed, only, brought=_brought(task, tree),
                        base=base)
    advice: list[str] = []
    maps = codemap.Pair(tree, team, root, base)       # the code now and before: each check of the product reads them
    author = repo.me(root, kept=True)
    admin = core.exempt(team, author)
    plan = None if quick.is_quick(task) else _text(record(task, PLAN))
    page = record(task, PREVIEW)
    shown = _text(page) if task.kind == "full" and forms.written(page) else None
    if not only or consistency.CHECK in only:         # before the commit: new code that the repository has already
        held = consistency.Found([], [])
        try:
            found = consistency.examine(team, tree, base, root, plan, admin=admin, found_out=held, maps=maps,
                                        preview=shown)
            if not only:                              # the board tells the other tasks which definitions it holds
                task.defs = {key: value for key, value in (("adds", held.added), ("changes", held.changed)) if value}
                task.stats["duplicates"] = max(held.duplicates, task.stats.get("duplicates", 0))
                task.stats["wraps"] = held.wraps
        except (RuntimeError, OSError) as error:
            found = ("FAIL", f"Akasha could not compare the code: {error}", [])
        result.status[consistency.CHECK], result.details[consistency.CHECK], advice = found
    status, details, found_notes = product.run(product.Change(team, tree, base, changed, maps, admin, plan, shown,
                                                              own_records(task), result.runs,
                                                              knowledge_admin=author in team.admins), only)
    result.status.update(status)
    result.details.update(details)
    advice += found_notes
    if not only:
        real, why = product.integration(team, changed, result.status)
        if real != "NOT_NEEDED":
            result.status[product.INTEGRATION], result.details[product.INTEGRATION] = real, why
    me = repo.me(root, kept=True)
    locked = checks.locked_files(team, me, changed, own_records(task))
    moved = "" if only else checks.folders_problem(team, tree, f"origin/{repo.default_branch(root)}")
    if moved:
        result.status[checks.FOLDERS], result.details[checks.FOLDERS] = "FAIL", moved
    if quick.is_quick(task) and not only:
        found = assessment.problems if assessment else quick.problems(team, tree, base, own=own_records(task))
        result.status[QUICK] = "FAIL" if found else "PASS"
        result.details[QUICK] = ("this is not a quick change: " + "; ".join(found[:5]) + f". Run `akasha upgrade "
                                 f"{task.id}` for a full task with a preview and a plan") if found else ""
    if screen.is_no_screen(task) and not only:
        found = screen.problems(team, changed, own_records(task))
        result.status[screen.CHECK] = "FAIL" if found else "PASS"
        result.details[screen.CHECK] = ("a task without a screen changes no file that makes a screen: "
                                        + "; ".join(found[:5]) + f". Undo these changes, or cancel task {task.id} and "
                                        "start it again with a preview") if found else ""
        if task.approval.get("basis") == "decisions":
            scope = decisions.current(task, team)
            if not scope or scope.digest != task.approval.get("plan_sha"):
                result.status[GATE], result.details[GATE] = "FAIL", "The approved decisions changed during the checks."
            elif extra := scope.unexpected(team, [p for p in changed if task_outside(p, own_records(task))]):
                result.status[GATE] = "FAIL"
                result.details[GATE] = (f"Protected files outside the approved plan: {', '.join(extra[:5])}. "
                                        "Name each file in the plan and show the new risk for approval.")
    # The plan of a task without a screen defines its values, and the reviewer judges them (screen.py)
    touched = [] if only or quick.is_quick(task) or agent.is_agent(task) or screen.is_no_screen(task) else \
        checks.touches(changed, team.data_paths)
    if touched:
        page = record(task, PREVIEW)
        found = spec.value_problems(page.read_text(encoding="utf-8", errors="replace") if page.is_file() else "", True)
        result.status[DATA] = "FAIL" if found else "PASS"
        result.details[DATA] = (f"the change touches {', '.join(touched[:5])}, which make data: "
                                + "; ".join(found[:5]) + f". Repair the preview, show it again with `akasha preview "
                                f"{task.id}`, and ask the person again") if found else ""
    if locked:
        result.status[checks.ADMIN_ONLY] = "FAIL"
        result.details[checks.ADMIN_ONLY] = (
            f"only an administrator changes {', '.join(locked[:5])}. Undo these changes in the task, or ask an "
            f"administrator: `akasha help {task.id} \"<what the task needs there>\"`")
    notes = list(advice)
    first = "" if only else _first_area(team, tree, base)
    if first:
        notes.append(first)
    # A record of the task that appeared while the checks ran is the work of a session, not of a check: a worker
    # writes summary.md while a long check runs. It stays for the commit
    made = sorted(path for path in set(work.untracked(tree)) - before if task_outside(path, own_records(task)))
    if made:                                          # for example __pycache__ of the tests: never into a commit
        work.exclude_files(root, made)
        notes.append(f"note — the checks made files that git does not ignore: {', '.join(made[:5])}. Akasha keeps "
                     "them out of the commits on this computer. Add their pattern to .gitignore in this task")
    gone = "" if only else moved_on(root, task)
    if gone:
        # The checks ran for minutes, and the task is not what this command read: nothing of this run goes into it
        return checks.Result({GATE: "FAIL"}, {GATE: f"{gone} while the checks ran. Akasha made no commit, and kept "
                                                    "nothing of this run. `akasha status` tells where the task is"}), []
    commit = ""
    if checks.passed(result.status) and not only:
        commit, stops = _keep(root, team, task, tree, started, checked)
        result.status.update({name: "FAIL" for name in stops})
        result.details.update(stops)
    failed = [name for name, status in result.status.items() if status == "FAIL"]
    if failed:
        task.failures += 1
        record_failures(root, task, result, failed, partial=bool(only))
        if not only and _refutes(task, tree, checked, failed):
            task.checks = {**task.checks, REFUTED: failed}
        if task.failures >= STUCK:
            notes.append(f"{task.failures} failed checks in a row. Read the first failure again: its message tells "
                         "what to change. When you cannot repair it, tell the person in simple words what blocks the "
                         "task. An administrator takes only what is theirs: when the check itself is broken for each "
                         f"task, `akasha help {task.id} \"<which check, and how it fails>\"`")
    elif commit:
        task.failures = 0
        task.stats.pop(LAST, None)
        task.check_output = ""
        task.stats["files"] = sum(task_outside(path, own_records(task)) for path in changed)
        if assessment:
            task.stats.pop("routine", None)
            if assessment.routine and assessment.current(record(task, quick.IMPACT)):
                task.stats["routine"] = quick.digest(task)
            notes.append(f"workflow — {assessment.mode} · {len(assessment.files)} files · "
                         f"{assessment.lines} changed lines")
        found = {} if core.exempt(team, me) else {**core.changed(team, tree, base), **sheets.changed(team, tree, base)}
        ruled = checks.computer_rules(team)
        task.checks = {"status": result.status, "commit": commit, "at": time.strftime("%Y-%m-%d %H:%M"),
                       **({"core": found} if found else {}), **({"first_area": first} if first else {}),
                       **({"computer": ruled} if ruled else {})}
        # Before the push: the save takes what the other commands wrote while the checks ran (the notes of a step,
        # a verdict), and it stops for a task that took the name. The pull request gets the state of now
        save(root, task)
        if found:
            notes.append(f"core — the task changes {', '.join(found)}: existing lines of code that other areas use, "
                         "or the map of the product. The landing waits for an approval of an administrator, and "
                         "Akasha asks for it. Do not copy the code into a new function to go around the approval")
        holder = taken(root, task)
        if holder:
            notes.append(f"note — @{holder} holds task {task.id} now, so Akasha did not push. Run `akasha tidy`")
        elif board.available(root) and task.number:
            try:
                # After checks that only this computer runs, the push adopts no commit of the server: no check
                # ran on such a merge. The landing merges it, and runs these checks on the result
                work.push(tree, task.branch, adopt=not team.computer_checks)
            except RuntimeError as error:
                notes.append(f"note — {error}. The landing pushes again")
            pr.update(root, task)
    save(root, task)
    if not only:                                      # the record of the usage: a failure starts a repair
        usage.note_event(root, task, "check", verdict="FAIL" if failed else "PASS" if checks.passed(result.status)
                         else "NONE")
    return result, notes


def refuted(task: Task) -> bool:
    """True when the checks ran again on the files of their last pass, and failed: that pass does not count any more,
    for the landing, for a save of the records alone, and for the review of the result. Only a full run that passes
    takes the mark away: a later run that fails on other files does not, and one check alone (--only) does not."""
    return bool(task.checks.get(REFUTED))


def _refutes(task: Task, tree: Path, checked: str, failed: list[str]) -> bool:
    """True when a full run that failed read the files of the last pass, the free records apart. A run in which only
    a file changed meanwhile (the check `unchanged`) tells nothing of the code. When git cannot compare the two, the
    pass does not count."""
    passed = str(task.checks.get("commit") or "")
    if not passed or not checks.passed(task.checks.get("status") or {}) or all(name == UNCHANGED for name in failed):
        return False
    moved = repo.git(tree, "-c", "core.quotePath=false", "diff", "--name-only", "--no-renames", "-z", passed, checked)
    if moved.returncode:
        return True
    free = _free(task)
    return all(path in free for path in moved.stdout.split("\0") if path)


def record_failures(root: Path, task: Task, result: checks.Result, failed: list[str], *, partial: bool = False,
                    landing: bool = False) -> None:
    """Keep a bounded excerpt on this computer. A diagnostic --only run leaves the handoff intact."""
    counts = task.stats.setdefault("check_failures", {})
    for name in failed:
        counts[name] = counts.get(name, 0) + 1
        trace.note(root, "check_failed", task=task.id, check=name,
                   detail=diagnostics.compact(result.details[name], 300))
    if partial:
        return
    task.stats[LAST] = {"at": time.strftime("%m-%d %H:%M"), "failed": failed,
                        **({"landing": True} if landing else {})}
    share = diagnostics.LIMIT // len(failed)
    task.check_output = "\n".join(
        f"[{name}] {diagnostics.compact(result.details[name], share - len(name) - 4)}"
        for name in failed if result.details[name])


def failed_line(task: Task) -> str:
    """The last failed run and its available evidence, including for a fresh worker."""
    last = task.stats.get(LAST) or {}
    if not last.get("failed") or task.status in ("merged", "closed"):
        return ""
    passed = str(task.checks.get("commit") or "")
    pass_now = (f"it ran on the code of the pass of the commit {passed[:7]}, so that pass does not count any more"
                if refuted(task) else f"the last pass is of the commit {passed[:7]}" if passed else
                "no run passed yet")
    run = "before push" if last.get("landing") else "the last run"
    header = f"failed checks: {', '.join(last['failed'])} ({run}, {last.get('at', '?')}; {pass_now})."
    return "\n".join([header, *(f"  | {line}" for line in task.check_output.splitlines())])


def _free(task: Task) -> set[str]:
    """The paths of the records of the task that no check reads (FREE_RECORDS)."""
    names = FREE_RECORDS
    if quick.is_quick(task):
        names += (PREVIEW,) if task.stats.get("auto") else (quick.IMPACT, PREVIEW)
    return {f"{folder}/{name}" for folder in own_records(task) for name in names}


def _late(team: Team, task: Task, tree: Path, moved: list[str],
          when: str = "while the checks ran") -> dict[str, str]:
    """What stops a commit with the free records `moved`, which no check of this run read: check -> why. A session
    wrote them while the checks ran, or after they passed (`when`). A secret in them fails as in each changed file:
    Akasha reads them as the index holds them, which is what the commit takes. A check that only the computers run
    and that names such a record in its only_when did not read it, and the server does not run it for Akasha."""
    stops = {}
    if "secrets" in team.required_checks:
        status, detail = checks.secrets_status(tree, moved, index=True)
        if status == "FAIL":
            stops["secrets"] = detail
    reads = [name for name in team.computer_checks if name in team.checks and team.checks[name].only_when
             and checks.needed(team.checks[name], moved, team.run_all_when)]
    if reads:
        stops[UNCHANGED] = (f"{', '.join(moved[:5])} changed {when}, and the check {', '.join(reads)} reads such a "
                            f"file. Akasha made no commit. Run `akasha check {task.id}` again")
    return stops


def _keep(root: Path, team: Team, task: Task, tree: Path, started: str, checked: str) -> tuple[str, dict[str, str]]:
    """After each check passed: commit the files that the checks read, and return the commit, or "" and what stops
    it (check -> why). The checks read the head `started` and the files `checked` (work.tree_id). A file that
    changed while they ran passed no check: then Akasha makes no commit, and the checks run again. A free record
    is the work of a session, for example summary.md that a worker writes while a long check runs: it goes into the
    commit. A file that changes back to what it was leaves no trace here: a session changes no file while the
    checks run."""
    message = f"{task.title} [skip ci]"
    try:
        work.add_all(tree)
        now = work.tree_id(tree)
        moved = repo.names(tree, "diff", "--name-only", "--no-renames", checked, now)
        other = [path for path in moved if path not in _free(task)]
        if other:
            return "", {UNCHANGED: (
                f"{', '.join(other[:5])} changed while the checks ran: no check read these files as they are now. "
                f"Akasha made no commit. Run `akasha check {task.id}` again, and change no file while it runs. A "
                "check that writes a file that git tracks, for example a formatter that repairs, fails here each "
                "time: make it only report")}
        stops = _late(team, task, tree, moved) if moved else {}
        if stops:
            return "", stops
        # No run of the CI for this push: the server asks for the review of the result, which comes after it, and
        # the merge reads only the run of the landing. The push of the landing starts that run (land._hand_over)
        commit = work.commit_index(tree, message, now, started)
        if commit == started and not work.skips_ci(tree) \
                and not work.published(tree, task.branch, default=repo.default_branch(root)):
            # Nothing to commit, and the head carries no skip mark and is new for the branch of the task on the
            # server: a merge of the default branch, by the landing or by a person after a conflict. Its push would
            # start a run of the CI before the landing. (The first commit of a task is on the default branch.)
            commit = work.commit_index(tree, message, now, started, allow_empty=True)
    except RuntimeError as error:
        return "", {UNCHANGED: f"{error}. Akasha recorded no pass and pushed nothing. Run `akasha check {task.id}` "
                               "again"}
    return commit, {}


def _brought(task: Task, tree: Path) -> list[str]:
    """The files that commits brought into the work copy since the checks passed last: a merge of the default
    branch, by the landing or by a person after a conflict. `akasha check` makes the commits of the task itself, so
    these files are no change of the task, and the checks never ran on them."""
    passed = str(task.checks.get("commit") or "")
    if not passed or repo.git(tree, "cat-file", "-e", f"{passed}^{{commit}}").returncode:
        return []
    return repo.names(tree, "diff", "--name-only", "--no-renames", passed, "HEAD")


def _records_checked_here(team: Team, task: Task, tree: Path) -> bool:
    """True when a change of the records alone still needs the checks: the team has a check that only the
    computers run, so the CI of the landing does not run it for Akasha, and a commit brought the records (a pull
    at the landing), or that check names these files in its only_when."""
    if not team.computer_checks:
        return False
    if _brought(task, tree) or checks.ruled_anew(team, task.checks) is not team:
        return True
    moved = checks.changed_files(tree, str(task.checks.get("commit") or ""))
    return any(team.checks[name].only_when and checks.needed(team.checks[name], moved, team.run_all_when)
               for name in team.computer_checks)


def records_only(task: Task, team: Team | None = None) -> bool:
    """True when the checks passed on the code of the task, and only its records changed since (summary.md, the
    answer of a review), and no check of the computers reads them: no check of the team runs again for them, here
    or on the server. The checks still count, and the landing saves the records itself (save_records)."""
    tree = Path(task.workcopy)
    if not tree.is_dir() or not _only_records(task, tree):
        return False
    if team is None:
        try:
            team = rules(repo.main_root(tree) or tree)
        except config.ConfigError:
            return False
    return not _records_checked_here(team, task, tree)


def save_records(root: Path, team: Team, task: Task, push: bool = True) -> list[str]:
    """Commit the records of the task that changed since the checks passed (records_only), and keep the commit as
    the one that the checks passed on. The commit starts no run of the CI: the push of the landing runs it. The
    landing pushes itself (`push` False). Return the notes for the one who ran the command."""
    tree, passed = Path(task.workcopy), str(task.checks.get("commit") or "")
    work.add_all(tree)
    now, started = work.tree_id(tree), work.head(tree)
    # Once more on the files that the commit takes: a file of the product can have changed since records_only read
    # the work copy, and a commit with it would carry the pass of the checks
    moved = repo.names(tree, "diff", "--name-only", "--no-renames", passed, now)
    other = [path for path in moved if path not in _free(task)]
    if other:
        raise RuntimeError(f"{', '.join(other[:5])} changed after the checks passed, so Akasha did not save the "
                           f"records alone. Run `akasha check {task.id}` again")
    # A record can have come since records_only read the work copy: the same questions as for a record that came
    # while the checks ran
    stops = _late(team, task, tree, moved, "after the checks passed")
    if "secrets" in stops:
        raise RuntimeError(f"a record of the task holds a secret ({stops['secrets']}). Remove it, then run `akasha "
                           f"check {task.id}` again")
    if stops:
        raise RuntimeError(stops[UNCHANGED])
    commit = work.commit_index(tree, f"akasha: records of {task.title} [skip ci]", now, started)
    task.checks = {**task.checks, "commit": commit, "at": time.strftime("%Y-%m-%d %H:%M")}
    save(root, task)                                  # before the push: see `check`
    notes = ["note — only the records of the task changed since the checks passed: Akasha saved them, and ran "
             "no check again"]
    if push and board.available(root) and task.number and not taken(root, task):
        try:
            work.push(tree, task.branch, adopt=not team.computer_checks)
        except RuntimeError as error:
            notes.append(f"note — {error}. The landing pushes again")
        pr.update(root, task)
    save(root, task)
    return notes


def _only_records(task: Task, tree: Path) -> bool:
    """True when the checks passed on a commit of the task, and the work copy differs from that commit only in the
    records of the task that no check reads (FREE_RECORDS). A plan or a preview that changed is an input of the
    checks: they run again."""
    passed = str(task.checks.get("commit") or "")
    if not passed or not checks.passed(task.checks.get("status") or {}) or \
            repo.git(tree, "cat-file", "-e", f"{passed}^{{commit}}").returncode or refuted(task):
        return False
    try:
        moved = checks.changed_files(tree, passed)
    except RuntimeError:
        return False
    free = _free(task)
    return bool(moved) and all(path in free for path in moved)


def touch(root: Path, tasks: list[Task], session: str, paths: Iterable[Path] = (), line: str = "") -> None:
    """The session of a task was active: it edited the work copy, or named the task in a command of Akasha. Only
    the session that holds the task counts: another one never becomes its session this way. A subagent has the
    session of the main agent (measured with Claude Code 2.1.322: the same session_id, with an agent_id), so its
    work counts as the work of the session."""
    words = line.split()
    for task in tasks:
        if task.session != session or not task.workcopy:
            continue
        if task.id in words or any(repo.inside(path, Path(task.workcopy)) for path in paths):
            task.active_at = time.time()
            try:
                save(root, task)
            except (RuntimeError, OSError):
                pass


def take(root: Path, task_id: str, here: bool = False, terminal: bool | None = None) -> tuple[Task, str]:
    """`akasha status <task> --resume`: this session works on the task from now on. The session that held it
    before is stopped at its next edit. `here`: the person runs it in their own terminal, for an agent engine
    without hooks: the terminal is the session.

    A preview (or a result) that another session showed waits for the words of the person in that session: this
    one shows it again, else the approval of the person here would not be recorded."""
    task = load(root, task_id)
    if here:
        if not (sys.stdin.isatty() if terminal is None else terminal):
            raise ValueError("`akasha status <task> --resume --here` is for the person, in their own terminal")
        mine = f"terminal-{os.getpid()}-{int(time.time())}"
    else:
        mine = approval.session(root, sure=True)
        if not mine:
            raise ValueError("Akasha cannot tell which session this is (the agent engine named none, or two sessions "
                             "ran this command at the same moment). Run it again; without hooks, the person runs "
                             f"`akasha status {task.id} --resume --here` in their own terminal")
    return _link(root, task, mine)


def _link(root: Path, task: Task, session: str) -> tuple[Task, str]:
    """Tie the task to a session. The resume from another computer uses it too."""
    was = task.session
    task.session, task.active_at = session, time.time()
    again = ""
    if task.status == approval._wanted(task) and task.shown_at and task.shown_in != session:
        task.shown_at, task.shown_in, task.heard = 0.0, "", {}
        what, command = approval.shown(task)
        again = (f" The {what} was shown in another session: show it here with `{command}`, then ask the person. "
                 "Only then their words approve it.")
    save(root, task)
    usage.note_event(root, task, "taken", stage(task), **({"was": was} if was and was != session else {}))
    moved = " The session that held it before is stopped at its next edit." if was and was != session else ""
    return task, f"Task {task.id} continues in this session.{moved}{again} next: {next_step(task)}"


def _forms(team: Team, task: Task) -> None:
    """Write the frames of the first records of a new task, by its kind (forms.py)."""
    if quick.is_quick(task):
        if not task.stats.get("auto"):
            forms.put(record(task, quick.IMPACT), forms.IMPACT)
    elif task.kind == "full":
        words = []
        if team.definitions_on:
            try:
                listed = definitions.parse(_text(definitions.place(Path(task.workcopy))))
            except ValueError:
                listed = []
            words = [(item.label, item.aliases) for item in
                     definitions.touching(listed, task.scope, task.title, checks.matches)]
        forms.put(record(task, PREVIEW), forms.preview(task.title, task.id, team.definitions_on, words,
                                                       proposals=_proposals(team)))
    else:                                             # a task without a screen, an agent task: no preview
        forms.put(record(task, PLAN), forms.NO_SCREEN_PLAN if task.stats.get("separate_decisions") else forms.PLAN)
    step_notes.put(task)


def _first_area(team: Team, tree: Path, base: str) -> str:
    """The notice of the task that makes the first area of the repository: its code is what the next tasks read,
    and it is no example of the team until an administrator names it."""
    try:
        areas, _folders, first = consistency.structure(team, tree, base)
    except RuntimeError:
        return ""
    if not first:
        return ""
    guide = next(iter(team.guides.get("plan", ())), "the structure guide of the team")
    return (f"note — first area ({', '.join(areas)}): the next tasks will read it. It is not an example of the team "
            f"yet. An administrator names it in {guide} after a check of its code")


def _definition_keys(tree: Path) -> list[str]:
    """The keys of the definitions in a work copy, with the ones that the task adds. [] for a file that Akasha
    cannot read: `akasha check` tells why."""
    try:
        return [item.key for item in definitions.parse(_text(definitions.place(tree)))]
    except ValueError:
        return []


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _assignees(found: dict | None) -> list[str]:
    return [str(person.get("login") or "").lower() for person in (found or {}).get("assignees") or []]


def _pull(root: Path, task: Task, fields: str) -> dict:
    """Fields of the pull request of the task, or {} without one or without an answer of GitHub."""
    if not (task.number and board.available(root)):
        return {}
    found = repo.gh_json(root, "pr", "view", str(task.number), "--json", fields, timeout=20)
    return found if isinstance(found, dict) else {}


def _holder(root: Path, found: dict, ask: bool = True) -> str:
    """The other person who holds the pull request, or "": also when nobody holds it, and when the name of this
    person is not known. Without `ask`, only the name that Akasha kept tells who this person is."""
    names = _assignees(found)
    if not names:
        return ""
    me = repo.me(root, kept=True, ask=ask)
    return names[0] if me and me not in names else ""


def taken(root: Path, task: Task) -> str:
    """The GitHub name of another person who holds the task now, or "". Then this computer changes nothing of the
    task on GitHub: that person continues it."""
    return _holder(root, _pull(root, task, "assignees"))


def drop(root: Path, task: Task, force: bool = False, server: str = "") -> str:
    """Remove the work copy and the local branch of the task, then forget the task. Return a problem, or "".

    `server` is the head of the pull request on GitHub: the work copy stays when it has work that this head lacks,
    so that nothing that did not reach GitHub is lost. The copy and the task also stay when the session works in the
    copy, or when git cannot remove it: `akasha tidy` at the next session start, or `akasha cancel <task> --force`,
    ends them."""
    if replaced(root, task):
        return ""                              # a new task took the name: its work copy and its branch stay
    tree = Path(task.workcopy)
    if any(repo.inside(Path.cwd(), Path(part["workcopy"])) for part in task.parts):
        return f"the session works in a part of the task: {work.leave(root)}, then run `akasha tidy`"
    problem = _drop_parts(root, task, force and not server)
    if problem:
        return problem
    if task.workcopy and tree.is_dir():
        if repo.inside(Path.cwd(), tree):
            return f"the session works in {tree}: {work.leave(root)}, then run `akasha tidy`"
        only_here = _only_here(root, tree, server, task.number) if server else ""
        if only_here:
            return (f"the work copy {tree} has changes that are not on GitHub. They stay there: start a new task for "
                    f"them, or drop them with `akasha cancel {task.id} --force`. What GitHub lacks: {only_here}")
    problem = work.remove(root, tree, task.branch, force=force or bool(server)) if task.workcopy else ""
    if not problem:
        forget(root, task.id, task.number)
        released(task)                                # a landing that follows the deployment saves the task again
        pr.forget(root, task)
        told.forget(root, task.id)
        review.forget(root, task.id)
    board.forget(root)
    return problem


def _only_here(root: Path, tree: Path, server: str, number: int) -> str:
    """What the work copy holds that GitHub lacks, for the person who decides about it, or "" when GitHub has each
    part of it. `server` is the head of the pull request. A commit that the default branch holds is on GitHub too:
    a work copy can be at such a commit after the merge, and the head of the pull request does not hold it."""
    files = work.unsaved(tree)
    if files:
        more = f" and {len(files) - 3} more" if len(files) > 3 else ""
        return f"files without a commit ({', '.join(files[:3])}{more})"
    if work.contains(tree, server, number) or work.in_default(tree, repo.default_branch(root)):
        return ""
    at = f"the commit {work.head(tree)[:7]} of the work copy ({work.branch_of(tree)})"
    if not work.known(tree, server):
        return f"git could not get the head {server[:7]} of the pull request, so nothing tells that it holds {at}"
    return f"{at}, which the head {server[:7]} of the pull request does not hold"


def resume(root: Path, ref: str, force: bool = False) -> tuple[Task, list[str]]:
    """Continue a task of the board on this computer: the person who held it handed it off, or `force` when that
    person agrees or is gone. The work copy starts from the branch on the server."""
    entries = board.read(root)
    if entries is None:
        raise RuntimeError("gh cannot read the board. Log in to GitHub: gh auth login")
    wanted = ref.lstrip("#")
    entry = next((item for item in entries if wanted in (item.task.id, str(item.number))), None)
    if entry is None:
        raise LookupError(f"no open task {ref} on the board. `akasha board` shows the open tasks")
    me = repo.me(root)
    if not me:                                        # before a change of who holds the task: each name is another person
        raise RuntimeError("Akasha could not get the GitHub name of this person, so nothing changed. Run `gh auth "
                           f"status`, then `akasha resume {ref}` again")
    if entry.assignees and me not in entry.assignees and not force:
        raise ValueError(f"@{entry.holder} holds task {entry.task.id}. Ask them to run `akasha handoff "
                         f"{entry.task.id}`. If they agree or are gone, run `akasha resume {ref} --force`")
    if any(task.id == entry.task.id and task.workcopy for task in all_local(root)):
        raise ValueError(f"task {entry.task.id} is already on this computer")
    repo.fetch(root, repo.default_branch(root))
    old = version.mismatch(rules(root).version, root=root)    # taking over a task is starting it on this computer
    if old:
        raise ValueError(old)
    others = [name for name in entry.assignees if name != me]
    took = repo.gh(root, "pr", "edit", str(entry.number), "--add-assignee", "@me",
                   *(item for name in others for item in ("--remove-assignee", name)))
    read = repo.gh_json(root, "pr", "view", str(entry.number), "--json", "assignees")
    now = _assignees(read)
    if any(name != me for name in now) and not force:
        repo.gh(root, "pr", "edit", str(entry.number), "--remove-assignee", "@me")
        raise ValueError(f"@{next(name for name in now if name != me)} took task {entry.task.id} at the same moment")
    if now != [me]:
        # Also with --force: a task that GitHub gives to another person, or to nobody, is not the task of this
        # person for each later command of this computer
        why = ("GitHub did not tell who holds it now, so Akasha cannot be sure" if not isinstance(read, dict) else
               f"gh said: {repo.said(took, 200) or 'nothing'}" if took.returncode else
               f"it names {', '.join(f'@{name}' for name in now) or 'nobody'}")
        raise RuntimeError(f"@{me} is not the only holder of pull request #{entry.number} after the change ({why}), so "
                           f"task {entry.task.id} did not come to this computer. Run `akasha resume {ref}` again")
    team, task = rules(root), entry.task
    task.number, task.pr, task.owner = entry.number, entry.url, me
    # The mark of the handoff is for the computer that handed the task off: there, tidy removes the work copy by it.
    # It came here in the pull request, and the tidy of the next session start removed the copy of the new holder
    task.checks.pop("handoff", None)
    task.branch = entry.branch or task.branch
    if task.status == "preview":
        task.shown_at, task.preview_sha = 0.0, ""             # the new holder sees the preview before an approval
    if repo.fetch(root, task.branch).returncode:
        raise RuntimeError(f"git cannot fetch the branch {task.branch} of the task")
    path = root / team.work_dir / task.id
    work.exclude(root, team.work_dir)
    # The landing of another computer can have moved the records into the archive: the work copy takes in that one
    # folder of the archive, which the branch itself names, and the task keeps it
    own = archive.of_branch(root, team, task.id, task.branch)
    work.create(root, path, task.branch, f"origin/{task.branch}", new=False, archive=team.archive_dir, own=own)
    if own:
        task.records_dir, task.records_name = team.archive_dir, own[0][len(team.archive_dir.rstrip("/")) + 1:]
    task.workcopy = str(path)
    # The session that brought the task to this computer works on it: else its first edit would stop. A session
    # that Akasha cannot tell gets no task
    mine = approval.session(root, sure=True)
    if mine:
        task.session, task.active_at = mine, time.time()
    save(root, task)
    usage.note_event(root, task, "resumed", stage(task))
    notes = _prepare(team, path)
    notes += context(root, task)
    if not mine:
        notes.append(f"note — Akasha cannot tell which session this is. Before the first edit: `akasha status "
                     f"{task.id} --resume`")
    notes += [behind] if (behind := _behind(task)) else []
    pr.update(root, task)
    board.forget(root)
    return task, notes


def _behind(task: Task) -> str:
    """A note for the one who resumes a task whose pull request tells less than its records, or "". The records of
    the branch hold a review of the plan, or of the result, as the work copy has it now, and the state that came
    from the pull request does not know that review: GitHub did not take an update of the computer that held the
    task. A task of an agent account came back before its plan this way, with the passed review of its plan and of
    its result in the branch (2.1.0). The note only tells: a verdict counts when a reviewer gave it on this
    computer, or when the pull request carries it."""
    found = []
    for name, state, sha, now in ((review.REVIEW, task.review, "plan_sha", review.subject_digest),
                                  (review.RESULT, task.result, "sha", review.result_digest)):
        try:
            told = review.parse(record(task, name).read_text(encoding="utf-8", errors="replace"))
            current = now(task)
        except (OSError, RuntimeError, ValueError):
            continue
        # The round and the verdict too: a second round can give another verdict on the same digest
        known = (str(state.get(sha) or ""), int(state.get("rounds") or 0), str(state.get("verdict") or ""))
        if told and told["digest"] == current and (told["digest"], told["round"], told["verdict"]) != known:
            found.append(f"{name} (round {told['round']}, {told['verdict']})")
    if not found:
        return ""
    return (f"note — the records of the branch hold {' and '.join(found)} of what the work copy has now, and the pull "
            "request does not know it: GitHub did not take an update of the computer that held the task (`akasha "
            f"doctor` tells why there). The task continues at the stage that the pull request tells, {stage(task)}. "
            "Akasha takes no verdict from the records, so the review runs again: its answer in the records tells "
            "what it examined")


def upgrade(root: Path, task_id: str) -> Task:
    """Make a quick task a full task: the person approves a preview of the result, and the reviewer passes a plan.
    The change so far stays in the work copy."""
    task = load(root, task_id)
    if not quick.is_quick(task):
        raise ValueError(f"task {task.id} is a full task already")
    if task.status not in ("preview", "approved"):
        raise ValueError(f"task {task.id} is {task.status}: it cannot change now")
    task.kind, task.status = "full", "preview"
    task.approval, task.review, task.checks = {}, {}, {}
    task.stats.pop("routine", None)
    automatic = task.stats.pop("auto", False)
    task.notes = step_notes.parts(task.kind)
    task.preview_sha, task.shown_at, task.shown_in, task.heard = "", 0.0, "", {}
    record(task, PREVIEW).unlink(missing_ok=True)               # Akasha made it from the change: not a preview
    if automatic:
        _forms(rules(root), task)
        if digest(record(task, SUMMARY)) == task.stats.get("generated", {}).get(SUMMARY):
            record(task, SUMMARY).unlink()
    else:
        step_notes.put(task)
    evidence.forget(task)
    save(root, task)
    trace.note(root, "upgraded", task=task.id)
    usage.note_event(root, task, "upgraded", stage(task), task_kind=kind_of(task))
    if board.available(root) and task.number:
        pr.update(root, task)
    return task


def _overlap(one: list[str], other: list[str], files: list[str]) -> bool:
    """True when two scopes can hold the same file: a file of the work copy matches both, or a pattern matches the
    other pattern (web/** and web/new/**)."""
    if any(checks.matches(a, b) or checks.matches(b, a) for a in one for b in other):
        return True
    return any(any(checks.matches(path, a) for a in one) and any(checks.matches(path, b) for b in other)
               for path in files)


def split(root: Path, task_id: str, name: str, scope: tuple[str, ...]) -> tuple[dict, list[str]]:
    """Make a part of the task for a worker that builds at the same time as others: a work copy on this computer, on a
    local branch from the branch of the task. The part changes only the files of its scope, and no two parts have the
    same file. The person approved one preview and the reviewer passed one plan for the whole task."""
    team, task = rules(root), load(root, task_id)
    if quick.is_quick(task):
        raise ValueError("a quick task is small: build it in its work copy, without parts")
    if task.status != "approved":
        raise ValueError(f"task {task.id} is {task.status}: only a task that is ready to build has parts")
    missing = gate(task)
    if missing:
        raise ValueError(missing)
    name = name.strip().lower()
    if not TASK_ID.fullmatch(name):
        raise ValueError(f"the part name {name!r} can have only a to z, 0 to 9, and -, up to 60 characters")
    if any(part["name"] == name for part in task.parts):
        raise ValueError(f"task {task.id} already has a part {name}")
    patterns = [config.pattern(item) for item in scope if item.strip()]
    if not patterns:
        raise ValueError("give the files of the part with --scope, for example --scope \"server/**\": the parts must "
                         "not change the same files")
    tree = Path(task.workcopy)
    files = repo.paths(tree, team.record_roots)
    for part in task.parts:
        if _overlap(patterns, part["scope"], files):
            raise ValueError(f"the scope {', '.join(patterns)} has files of the part {part['name']} "
                             f"({', '.join(part['scope'])}). Give each part other files")
    branch, path = f"{task.branch}--{name}", root / team.work_dir / f"{task.id}--{name}"
    if path.exists() or repo.git(root, "rev-parse", "-q", "--verify", f"refs/heads/{branch}").returncode == 0:
        raise ValueError(f"{path} or the branch {branch} is in use. Give another name")
    work.commit(tree, f"{task.title} (before the parts)")       # the parts start from each change of the task so far
    work.create(root, path, branch, work.head(tree), archive=team.archive_dir)
    part = {"name": name, "branch": branch, "scope": patterns, "workcopy": str(path)}
    task.parts.append(part)
    save(root, task)
    trace.note(root, "split", task=task.id, part=name)
    return part, _prepare(team, path)


def _part_head(task: Task, part: dict) -> str:
    """The newest commit of the branch of a part, or "" when the branch is gone."""
    return repo.git(Path(task.workcopy), "rev-parse", "-q", "--verify", part["branch"]).stdout.strip()


def pending(task: Task) -> list[dict]:
    """The parts whose work did not join the task yet. A part that joined with `--keep` stays in `parts` with the
    commit that joined; a newer commit on its branch makes it pending again."""
    if not task.parts or not task.workcopy:
        return []
    return [part for part in task.parts if (head := _part_head(task, part)) and part.get("joined") != head]


def join(root: Path, task_id: str, keep: bool = False) -> list[str]:
    """Merge each part with new work into the work copy of the task, then remove the part (`keep` leaves it). It
    gives the parts that it merged. A conflict stops the join with the files, and the work copy stays as it was before
    that part. A part that joined earlier and stayed has no new work: it is only removed, unless `keep`."""
    task = load(root, task_id)
    if not task.parts:
        raise ValueError(f"task {task.id} has no parts")
    tree, told = Path(task.workcopy), []
    work.commit(tree, task.title)
    for part in list(task.parts):
        copy = Path(part["workcopy"])
        if copy.is_dir():
            work.commit(copy, f"{task.title} — {part['name']}")
        new = part in pending(task)
        if new:
            merged = repo.git(tree, "merge", "--no-ff", "--no-edit", "-m", f"akasha: join {part['name']}",
                              part["branch"])
            if merged.returncode:
                files = repo.names(tree, "diff", "--name-only", "--diff-filter=U")
                repo.git(tree, "merge", "--abort")
                work.restore(tree)
                save(root, task)
                trace.note(root, "join_conflict", task=task.id, part=part["name"], files=files[:10])
                raise ValueError(f"the part {part['name']} conflicts with the work copy of the task in "
                                 f"{', '.join(files) or 'some files'}. Repair it in {copy} (merge the branch "
                                 f"{task.branch} there), then run `akasha join {task.id}` again"
                                 + (f". Joined before it: {', '.join(told)}" if told else ""))
            told.append(part["name"])
        task.parts = [item for item in task.parts if item["name"] != part["name"]]
        if keep:
            part["joined"] = _part_head(task, part)       # a newer commit of the part makes it pending again
            task.parts.append(part)
        else:
            problem = work.remove(root, copy, part["branch"])
            if problem and new:
                told[-1] += f" ({problem})"
        save(root, task)
        if new:
            trace.note(root, "joined", task=task.id, part=part["name"])
    return told


def _drop_parts(root: Path, task: Task, force: bool) -> str:
    """Remove the parts of the task. A part with work that did not join stays, unless `force`."""
    for part in list(task.parts):
        copy = Path(part["workcopy"])
        joined = copy.is_dir() and not work.dirty(copy) and work.contains(copy, work.head(Path(task.workcopy)))
        if not force and copy.is_dir() and not joined:
            return (f"the part {part['name']} has work that did not join the task: run `akasha join {task.id}`, or "
                    f"drop it with `akasha cancel {task.id} --force`")
        problem = work.remove(root, copy, part["branch"], force=True)
        if problem:
            return problem
        task.parts = [item for item in task.parts if item["name"] != part["name"]]
        save(root, task)
    return ""


def _outside(task: Task) -> None:
    if task.workcopy and repo.inside(Path.cwd(), Path(task.workcopy)):
        raise ValueError(f"the session works in {task.workcopy}: leave that folder first (ExitWorktree, or cd to the "
                         "main checkout), then run the command again")


def handoff(root: Path, task_id: str) -> str:
    """Save the work on the server and free the task, so that another person or computer continues it."""
    task = load(root, task_id)
    _outside(task)
    if task.parts:
        raise ValueError(f"task {task.id} has parts on this computer: run `akasha join {task.id}` first")
    holder = taken(root, task)
    if holder:
        raise ValueError(f"@{holder} holds task {task.id} now. Run `akasha tidy` to remove the copy on this computer")
    tree = Path(task.workcopy)
    work.commit(tree, f"akasha: handoff of {task.title}")
    work.push(tree, task.branch)
    owner = task.owner
    task.owner, task.checks["handoff"] = "", work.head(tree)
    task.stats["handoff"] = {"commit": task.checks["handoff"], "state": "checks current" if
                             task.checks.get("commit") == task.checks["handoff"] and not refuted(task)
                             else "check the current version"}
    usage.freeze(root, task, usage.HANDOFF)           # the next computer adds its own sums to these
    save(root, task)                                  # tidy ends what is left of a task that this computer handed off
    if not pr.update(root, task) and task.number and board.available(root):
        # The pull request carries the state of the task to the next computer, with the usage so far and each
        # CHANGES that is open: without it the handoff does not go on, and the task stays here
        task.owner = owner
        task.checks.pop("handoff")
        task.stats.pop("handoff", None)
        save(root, task)
        raise RuntimeError(f"GitHub did not take the update of the pull request, so task {task.id} stays on this "
                           f"computer.{pr.refused(root, task)} Run `akasha handoff {task.id}` again")
    if task.number and board.available(root):
        freed = repo.gh(root, "pr", "edit", str(task.number), "--remove-assignee", "@me")
        if freed.returncode:
            # The pull request still names this person: nobody resumes such a task without --force. The pull
            # request tells of the handoff already, so the same command again only writes it once more
            task.owner = owner
            task.checks.pop("handoff")
            task.stats.pop("handoff", None)
            save(root, task)
            raise RuntimeError(f"GitHub did not take @me off pull request #{task.number} "
                               f"({repo.said(freed, 200) or 'gh told no reason'}), so task {task.id} stays on this "
                               f"computer. Run `akasha handoff {task.id}` again")
    usage.note_event(root, task, "handoff", "")
    problem = drop(root, task, server=task.checks["handoff"])
    return problem or f"handed off task {task.id}: `akasha resume {task.id}` continues it on any computer"


def cancel(root: Path, task_id: str, force: bool = False) -> str:
    """Stop a task for good: close its pull request, delete its branch, and remove the work copy. When another person
    holds the task now, only remove the copy on this computer.

    Akasha deletes the branch on the server itself. `gh pr close --delete-branch` deletes the local branch first
    and stops when git refuses that, and git refuses each time: the work copy of the task has the branch checked
    out. The pull request was closed then, the task left this computer, and the branch stayed on the server."""
    task = load(root, task_id)
    _outside(task)
    tree = Path(task.workcopy)
    if tree.is_dir() and work.unsaved(tree) and not force:
        raise ValueError(f"the work copy {tree} has changes that are not saved. Run with --force to drop them")
    if not task.number:                               # nothing of the task is on the server, so GitHub is not asked
        problem = drop(root, task, force=True)
        if not problem:
            usage.note_event(root, task, "cancelled", "")
        return problem or f"cancelled task {task.id}"
    # Each step on GitHub ends before the task leaves this computer: after that, nothing here names the pull request
    # or its branch, and no later command can do the step again
    again = f"so task {task.id} stays. Run `akasha cancel {task.id}` again"
    found = _pull(root, task, "state,assignees,headRefOid")
    head = str(found.get("headRefOid") or "")
    if not head:
        raise RuntimeError(f"GitHub did not tell who holds pull request #{task.number} and where its branch is, "
                           f"{again}")
    if _assignees(found) and not repo.me(root, kept=True):
        # Without the name, each holder looks like this person: the cancel then closed the task of another person
        raise RuntimeError(f"Akasha could not get the GitHub name of this person (run `gh auth status`), and pull "
                           f"request #{task.number} has a holder, {again}")
    holder = _holder(root, found)
    if not holder:
        if str(found.get("state") or "OPEN") == "OPEN":     # gh refuses to close a pull request that merged
            closed = repo.gh(root, "pr", "close", str(task.number), "--comment", "Akasha: the task is cancelled.")
            if closed.returncode:
                raise RuntimeError(f"GitHub did not close pull request #{task.number} "
                                   f"({repo.said(closed, 200) or 'gh gave no reason'}), {again}")
        kept = work.delete_remote(root, task.branch, head)
        if kept:
            raise RuntimeError(f"pull request #{task.number} is closed, but "
                               f"{kept.replace('the merged task', 'the cancelled task').split(', so ')[0]}, {again}")
        problem = drop(root, task, force=True)
    else:
        problem = drop(root, task, force=True) if force else \
            drop(root, task, server=str(found.get("headRefOid") or "?"))
    if not problem:                                   # no status is saved: the task left this computer now
        usage.note_event(root, task, "cancelled", "")
    if not holder:
        return problem or f"cancelled task {task.id}"
    return problem or f"@{holder} holds task {task.id}: removed only the copy on this computer"


def ask_help(root: Path, task_id: str, text: str) -> str:
    """Ask the administrators on the pull request of the task. GitHub tells them. An administrator keeps the rules
    and is no reviewer and no answerer: the call is for a file that only they change, for a check or a deployment
    that is broken for each task, and for a step on the server. A question about the business goes to the person
    who asked for the change."""
    team, task = rules(root), load(root, task_id)
    if not task.number:
        raise ValueError("the task has no pull request: tell an administrator yourself")
    people = " ".join(f"@{name}" for name in team.admins)
    repo.gh(root, "label", "create", config.HELP_LABEL, "--color", "d93f0b", "--description", "Waits for an admin")
    repo.gh(root, "pr", "edit", str(task.number), "--add-label", config.HELP_LABEL)
    done = repo.gh(root, "pr", "comment", str(task.number), "--body",
                   f"{people} Akasha: task `{task.id}` needs help. {text.strip()}".strip())
    if done.returncode:
        raise RuntimeError(f"gh pr comment failed: {done.stderr.strip()[:200]}")
    trace.note(root, "help", task=task.id, text=text[:300])
    return f"asked {people or 'the team'} on {task.pr}"


BRANCH_GONE = "gone"            # checks["branch"] of an ended task: its branch is not on the server


def _deploying(task: Task) -> bool:
    return task.status == "merged" and bool(task.checks.get("merge"))     # the landing still follows its deployment


def _ended(root: Path, task: Task) -> bool:
    """True when GitHub has nothing more to tell of the task: this computer recorded that its pull request merged
    or closed, with the head of the pull request, and that its branch left the server. Only the work copy is left,
    because the session worked in it at that time. This computer must have the head: getting it is a fetch."""
    return (task.status in ("merged", "closed") and not _deploying(task) and not task.checks.get("handoff")
            and task.checks.get("branch") == BRANCH_GONE and work.known(root, str(task.checks.get("head") or "")))


def tidy(root: Path, timeout: float = 20) -> list[str]:
    """Remove the work copies of the tasks of this computer whose pull request merged or closed, or that another
    person holds now."""
    return tidy_local(root) + tidy_server(root, timeout)


def tidy_local(root: Path, until: float | None = None, late: str = "") -> list[str]:
    """The part of tidy that asks GitHub nothing: the tasks that this computer handed off, and the tasks whose end
    it recorded (`_ended`). A session start does it first, so that a slow GitHub keeps no work copy of an ended
    task. A session start also names the moment `until` (time.monotonic): from then on no further task starts, the
    line `late` tells it, and the cleanup ends by itself, so that nothing reads a work copy while it leaves."""
    lines = []
    for task in all_local(root):
        if until is not None and time.monotonic() >= until:
            return lines + ([late] if late else [])
        if _deploying(task):
            continue
        if task.checks.get("handoff"):                # handed off: the work is on the server
            lines += [problem] if (problem := drop(root, task, server=task.checks["handoff"])) else []
        elif _ended(root, task):
            problem = drop(root, task, server=str(task.checks["head"]))
            lines.append(problem or f"task {task.id} {task.status}: its work copy is removed")
    return lines


def tidy_server(root: Path, timeout: float = 20, until: float | None = None, late: str = "") -> list[str]:
    """The part of tidy that asks GitHub about each other task with a pull request. With the moment `until`
    (time.monotonic), as `tidy_local`: no question waits longer than the time that is left, and none starts with
    less than a second of it. An answer that comes after the moment changes nothing: the removal of a branch on the
    server and of a work copy can take minutes, so they wait for the next tidy. Who this person is comes from the
    name that Akasha kept, and a name that it does not know keeps the work copy. Each task had the whole `timeout`,
    so ten tasks and a slow GitHub ran long after the session start had gone on (2.4.0)."""
    lines = []
    wait = timeout
    for task in all_local(root):
        if until is not None and time.monotonic() >= until:                 # first: `_ended` can start git
            return lines + ([late] if late else [])
        if _deploying(task) or task.checks.get("handoff") or not task.number or _ended(root, task):
            continue
        if until is not None:
            wait = min(timeout, until - time.monotonic())
            if wait < 1:
                return lines + ([late] if late else [])
        found = repo.gh_json(root, "pr", "view", str(task.number), "--json", "state,assignees,headRefOid",
                             timeout=wait)
        if until is not None and time.monotonic() >= until:
            return lines + ([late] if late else [])
        found = found if isinstance(found, dict) else {}
        state, head = found.get("state"), str(found.get("headRefOid") or "?")
        if state in ("MERGED", "CLOSED"):
            # The branch of a merged or closed task leaves the server, so that a new task can take the name and
            # no branch piles up. GitHub does it where the repository deletes branches on a merge; an auto-merge
            # of gh does not, and a closed pull request never. GitHub keeps the commits of a closed pull request
            # with the pull request, and can restore its branch
            kept = work.delete_remote(root, task.branch, head)
            # An earlier tidy, or the landing, recorded the end. Not by the head: a first answer of GitHub without
            # the head, and a later one with it, tell of the same end
            again = task.status == state.lower()
            # The record of the end: when the work copy stays now, the next tidy ends the task without GitHub
            task.status, task.checks["head"] = state.lower(), head
            if not kept:
                task.checks["branch"] = BRANCH_GONE
            save(root, task)
            if not again:
                usage.note_event(root, task, state.lower(), "")
            if kept:
                # The task stays with its work copy: it is what makes the next tidy delete the branch again. Without
                # it nothing on this computer names the branch, and it stayed on the server for good
                lines.append(kept)
                continue
            problem = drop(root, task, server=head)
            lines.append(problem or f"task {task.id} {state.lower()}: its work copy is removed")
        elif state == "OPEN" and (holder := _holder(root, found, ask=until is None)):
            problem = drop(root, task, server=head)
            if not problem:                           # the session works on it no more
                usage.note_event(root, task, "dropped", "")
            lines.append(problem or f"@{holder} holds task {task.id} now: the copy on this computer is removed")
    return lines


def review_names(root: Path, task: Task) -> str:
    """For the reviewer (R10): the rules for names of this task, what the names of nearby code tell, and the commands
    that show what the repository has."""
    from akasha import naming
    lines = []
    try:
        team = rules(root)
        found = codemap.Map(Path(task.workcopy), team, root)
        files = [path for path in found.files if any(checks.matches(path, item) for item in task.scope)]
        lines += naming.lines(files + list(task.scope))
        for area in codemap._areas_of(found, task.scope):
            lines += [f"names — {line}" for line in codemap.usual_words(found, area)]
        tree = Path(task.workcopy)
        start = repo.git(tree, "merge-base", "HEAD", f"origin/{repo.default_branch(root)}").stdout.strip() or task.base
        areas, folders, _first = consistency.structure(team, tree, start)
        if areas or folders:                              # a fact for R7: the machine judges nothing of it
            made = " · ".join([*(f"area {area}" for area in areas), *(f"folder {name}/" for name in folders)])
            lines.append(f"new structure: {made} (the first in the repository): judge it with the structure guide "
                         "(R7)")
    except (RuntimeError, OSError, config.ConfigError):
        lines += naming.lines(list(task.scope))
    lines.append("existing code — `akasha map <folder>` shows each public name of a folder, and `akasha find <words>` "
                 "searches names and descriptions: use them for R10 before you accept new code")
    return "\n".join(lines)
