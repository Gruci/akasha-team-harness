"""The pull request of a task: its body, and the calls of gh that change it."""

from __future__ import annotations

import json
import re
from pathlib import Path

from akasha.config import LABEL, STATE_DIR
from akasha.repo import gh, gh_json, said, write_whole
from akasha.task import SUMMARY, Task, block, record, records, with_stat

DRAFT_TEXT = ("This task is in progress with Akasha. The person who holds it approves its preview first; the AI then "
              "plans, builds, checks, and lands it.")


def meta(task: Task) -> list[str]:
    """The lines that tell how the task was approved, reviewed, and checked."""
    lines = []
    routine = task.kind == "quick" and task.stats.get("routine")
    if routine:
        lines.append("- Routine change under the team's [quick] routine policy. CI verifies the diff and impact.md.")
    elif task.kind == "quick":
        lines.append("- Kind: quick change · see impact.md")
        if task.approval:
            lines.append(f"- Change approved by @{task.approval.get('by', '?')}")
            if not task.review:
                lines.append("- A text-only change needs no review.")
        else:
            lines.append("- Change approval pending")
    elif task.kind == "agent":
        lines.append("- Kind: agent task — an agent account worked from the request of a person (request.md), "
                     "without a preview. The person approves the result before the merge")
        lines.append(_result_line(task))
    elif task.kind == "no-screen":
        subject = "Decisions" if task.approval.get("basis") == "decisions" else "Plan"
        lines.append("- Kind: task without a screen — an administrator's change that touches no screen file "
                     "(`[preview] screens`). The reviewer checks the entire plan.")
        lines.append(f"- {subject} approved by @{task.approval.get('by', '?')} at {task.approval.get('at', '?')} "
                     f"({subject.lower()} `{task.approval.get('plan_sha', '')}`)"
                     if task.approval else "- Plan: not approved yet")
    elif task.approval:
        lines.append(f"- Preview approved by @{task.approval.get('by', '?')} at {task.approval.get('at', '?')} "
                     f"(preview `{task.approval.get('preview_sha', '')}`)")
    else:
        lines.append("- Preview: not approved yet")
    if task.review:
        who = {"reviewer": "the akasha-reviewer agent", "command": "the reviewer command of the team"}.get(
            task.review.get("source"), "the agent engine itself")
        what = "Change review" if task.kind == "quick" else "Plan review"
        lines.append(f"- {what}: {task.review.get('verdict')} by {who} (round {task.review.get('rounds', 1)})"
                     + _items(task.review))
    if task.result:
        who = {"reviewer": "the akasha-reviewer agent", "command": "the reviewer command of the team"}.get(
            task.result.get("source"), "the agent engine itself")
        lines.append(f"- Result review: {task.result.get('verdict')} by {who} (round {task.result.get('rounds', 1)}, "
                     f"change `{task.result.get('sha', '')}`), see result.md")
    if task.checks:
        status = ", ".join(f"{name} {value}" for name, value in task.checks.get("status", {}).items())
        again = task.checks.get("refuted")            # flow.REFUTED: the same code failed in a later run
        lines.append(f"- Checks on this computer: {status}" + (
            f". A later run on the same code failed ({', '.join(again)}): this pass does not count" if again else ""))
    found = task.checks.get("core") or {}
    if found:
        state = f"approved by @{task.checks['core_approved_by']}" if task.checks.get("core_approved_by") else \
            "waits for an approval of an administrator"
        lines.append(f"- Core changes: {', '.join(f'`{name}`' for name in found)} — {state}")
    if task.scope:
        lines.append(f"- Planned files: {', '.join(f'`{item}`' for item in task.scope)}")
    for what, word in (("adds", "Adds"), ("changes", "Changes")):
        if task.defs.get(what):
            lines.append(f"- {word} the definitions: {', '.join(f'`{key}`' for key in task.defs[what])}")
    kept = {"quick": "impact, preview, review, summary", "agent": "request, plan, review, result, summary",
            "no-screen": "plan, review, result, summary"}.get(task.kind, "preview, plan, review, result, summary")
    lines.append(f"- Records: `{records(task)}/` ({'impact, summary' if routine else kept})")
    return lines


def _order(name: str) -> tuple[str, int]:
    """The place of an item in a list: its letter, then its number, so that R2 comes before R10."""
    return name[:1], int(name[1:]) if name[1:].isdigit() else 0


def _items(review: dict) -> str:
    """The verdict of each item of the review, in short: 'R1–R10 PASS (N/A R9)', or why a PASS mark did not count."""
    found = review.get("items") or {}
    if review.get("problem"):
        return f" — the PASS mark did not count: {review['problem']}"
    if not found:
        return ""
    names = sorted(found, key=_order)
    if review.get("verdict") != "PASS":
        failed = [name for name in names if found[name] == "FAIL"]
        return f" — failed: {', '.join(failed)}, see review.md" if failed else ""
    span = f"{names[0]}–{names[-1]}" if len(names) > 1 else names[0]
    unused = [name for name in names if found[name] == "N/A"]
    return f" — {span} PASS" + (f" (N/A {', '.join(unused)})" if unused else "") + ", see review.md"


def _result_line(task: Task) -> str:
    """Who approved the result of an agent task. The relay names the person; else it is the agent account."""
    found = task.approval
    if found.get("source") != "result":
        return "- Result: not approved yet"
    through = str(found.get("through") or "?")
    who = f"@{through}" if found.get("by") == through else f"{found.get('by')} through @{through}"
    return f"- Result approved by {who} at {found.get('at', '?')} (change `{found.get('change_sha', '')}`)"


def summary(task: Task) -> str:
    path = record(task, SUMMARY)
    return path.read_text(encoding="utf-8").strip() if path.is_file() else DRAFT_TEXT


def body(task: Task) -> str:
    from akasha import progress
    shown = progress.markdown(task.stats)
    return ((f"{shown}\n\n" if shown else "") + f"{summary(task)}\n\n---\n<details><summary>Akasha</summary>\n\n"
            + "\n".join(meta(task)) + f"\n\n</details>\n\n{block(task)}\n")


def _progress(root: Path, task: Task) -> None:
    """Put how far the task is into its stats, for the top of the pull request and the board of the team."""
    from akasha import flow                           # flow writes the pull request through this module
    flow.progress_lines(root, task)


def commit_body(task: Task) -> str:
    """The body of the squash commit: the summary and the record lines, without the hidden block."""
    return summary(task) + "\n\n" + "\n".join(meta(task)) + "\n"


def number(address: str) -> int:
    found = re.search(r"/pull/(\d+)", address or "")
    return int(found.group(1)) if found else 0


def ensure_label(root: Path) -> None:
    """Make the label of the board when nobody made it yet. A failure is no problem: gh pr create tells it."""
    gh(root, "label", "create", LABEL, "--color", "6d28d9", "--description", "A task of Akasha")


def create(root: Path, task: Task, base: str) -> str:
    ensure_label(root)
    _progress(root, task)
    done = gh(root, "pr", "create", "--draft", "--base", base, "--head", task.branch, "--title", task.title,
              "--body", body(task), "--label", LABEL, "--assignee", "@me")
    if done.returncode:
        raise RuntimeError(f"gh pr create failed: {done.stderr.strip()[:300]}")
    return done.stdout.strip().splitlines()[-1]


REFUSED = STATE_DIR / "pr_refused"            # why GitHub did not take the last update of a pull request: <number>.txt
# `gh pr edit` of a gh before 2.73 asks GitHub for the classic projects of the pull request each time. GitHub.com
# removed them and answers the whole query with this error, so each update of that computer fails, from
# `akasha start` on
OLD_GH = "Projects (classic)"


def _kept(root: Path, number: int) -> str:
    try:
        return (root / REFUSED / f"{number}.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _keep(root: Path, task: Task, why: str) -> bool:
    """Keep why the last update of the pull request of the task failed, or with "" that it worked. The file stays
    for the next command (`refused`, `akasha doctor`), and the trace gets one line for each new reason: a landing
    asks again every few seconds. Each pull request has its own file, so two tasks that fail at the same moment
    both keep their reason. False with a reason, True without one: what the update returns."""
    if _kept(root, task.number) != why:
        path = root / REFUSED / f"{task.number}.txt"
        try:
            if why:
                from akasha import trace
                trace.note(root, "pr_update_failed", task=task.id, number=task.number, detail=why)
                path.parent.mkdir(parents=True, exist_ok=True)
                write_whole(path, why + "\n")
            else:
                path.unlink(missing_ok=True)
        except OSError:
            pass                                      # the reason is a help for the person: it stops no step
    return not why


def _edit(root: Path, task: Task, *args: str) -> bool:
    """Run `gh pr edit` on the pull request of the task, and keep what gh told when it failed."""
    done = gh(root, "pr", "edit", str(task.number), *args)
    return _keep(root, task, f"gh said: {said(done) or f'nothing, and ended with the code {done.returncode}'}"
                 if done.returncode else "")


def refused(root: Path, task: Task) -> str:
    """Why GitHub did not take the last update of the pull request of the task, or "". A task of an agent account
    waited at its landing without an end, and nobody could see why: the update dropped the words of gh (2.1.0)."""
    why = _kept(root, task.number)
    if OLD_GH in why:
        why += ". The gh of this computer is too old for GitHub: update gh to 2.73 or newer"
    return f" The reason: {why}." if why else ""


def forget(root: Path, task: Task) -> None:
    """The task leaves this computer: its pull request is no more a thing that this computer updates."""
    if task.number:
        _keep(root, task, "")


def update(root: Path, task: Task) -> bool:
    """Write the state of the task into its pull request. False when gh fails: the next step writes it again, and
    `refused` tells why."""
    if not task.number:
        return False
    _progress(root, task)
    return _edit(root, task, "--title", task.title, "--body", body(task))


def put_stat(root: Path, task: Task, name: str) -> bool:
    """Write one entry of the stats of the task into the block of its pull request, and nothing else: the title
    and the text stay as GitHub has them now, also what a person changed there. False when GitHub did not give
    the pull request, it has no block, or the write failed: `refused` tells which."""
    if not task.number:
        return False
    asked = gh(root, "pr", "view", str(task.number), "--json", "body")
    if asked.returncode:
        return _keep(root, task, "gh did not give the text of the pull request: "
                                 f"{said(asked) or f'it ended with the code {asked.returncode}'}")
    try:
        found = json.loads(asked.stdout or "null")
    except ValueError:
        found = None
    if not isinstance(found, dict):
        return _keep(root, task, "gh gave the text of the pull request in a form that Akasha cannot read")
    body = with_stat(str(found.get("body") or ""), name, task.stats.get(name))
    if not body:
        return _keep(root, task, "the text of the pull request has no block of Akasha any more")
    return _edit(root, task, "--body", body)


def view(root: Path, task: Task) -> dict | None:
    args = ("pr", "view", str(task.number), "--json")
    found = gh_json(root, *args,
                    "state,isDraft,mergeStateStatus,statusCheckRollup,reviewDecision,headRefOid,baseRefName,url,author,"
                    "autoMergeRequest,mergeCommit,body,comments")
    if not isinstance(found, dict):
        return None
    if found.get("state") == "OPEN" and found.get("reviewDecision") == "REVIEW_REQUIRED":
        # Some clients and accounts cannot read team reviewers. They still need the PR's review decision.
        reviewers = gh_json(root, *args, "reviewRequests", timeout=5)
        if isinstance(reviewers, dict) and isinstance(reviewers.get("reviewRequests"), list):
            found["reviewRequests"] = reviewers["reviewRequests"]
    return found
