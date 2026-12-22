"""Observe requests and approvals without initiating a conversation or granting permission.

The commands own the task and save its aggregate approval counts. A Stop hook can run at the
same time as another command, so it only appends a fingerprint to the local trace. It never
writes a task, stores message text, or asks the agent to continue a turn.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from akasha import trace, usage
from akasha.config import STATE_DIR
from akasha.task import Task

REASONS = {
    "preview": "preview changed",
    "decisions": "decisions or risks changed",
    "plan": "legacy plan changed",
    "quick": "quick change or impact changed",
    "agent": "agent result changed",
    "workflow": "approval subject changed",
    "same": "same version",
    "unknown": "older approval without a version",
}


def _metrics(task: Task) -> dict:
    """Bad optional telemetry in a restored task must never prevent a real decision."""
    data = task.stats.get("approval_metrics")
    if not isinstance(data, dict):
        data = task.stats["approval_metrics"] = {}
    for key in ("shown", "approved"):
        if not isinstance(data.get(key), int):
            data[key] = 0
    return data


def shown(root: Path, task: Task) -> None:
    """A presentation can be revised or handed off before any answer. Count it apart from approvals."""
    metrics = _metrics(task)
    metrics["shown"] += 1
    if task.stats.get("approved_first") and not metrics.get("last"):
        metrics["last"] = "unknown"        # an earlier release recorded only the first approval's time
    trace.note(root, "approval_shown", task=task.id)


def approved(root: Path, task: Task) -> None:
    """Count an actual approval once and explain why a second approval was taken."""
    metrics = _metrics(task)
    subject = {"full": "preview", "no-screen": "decisions" if task.stats.get("shown_decisions") else "plan"}.get(
        task.kind, task.kind)
    reason = ""
    last = metrics.get("last")
    if last:
        if last == "unknown":
            reason = "unknown"
        elif last != subject:
            reason = "workflow"
        elif metrics.get("digest") == task.preview_sha:
            reason = "same"
        else:
            reason = subject
        counts = metrics.get("reasons")
        if not isinstance(counts, dict):
            counts = metrics["reasons"] = {}
        counts[reason] = counts[reason] + 1 if isinstance(counts.get(reason), int) else 1
    metrics.update(approved=metrics["approved"] + 1, last=subject, digest=task.preview_sha)
    trace.note(root, "approval_recorded", task=task.id, reason=reason)


def ask(root: Path, tasks: list[Task], repeated: bool) -> None:
    """An explicit selection is one request, even when several tasks share it."""
    trace.note(root, "approval_ask", tasks=len(tasks), repeated=repeated)


def question(message: str) -> str:
    """The closing question of a message: the last sentence of its last line when that asks something, else "".
    The Stop hook asks this before it starts git: most turns end without a question."""
    if not message.strip():
        return ""
    line = message.strip().splitlines()[-1]
    last = re.split(r"(?<=[.!。！])\s+", line)[-1].strip(" *_`>#\t")
    return last if re.search(r"[?？؟]", last) else ""


def observe(root: Path, session: str, message: str) -> None:
    """Match a repeated closing question only within a single pending decision in this session.

    This measures observable repeats, without guessing the intent of a paraphrase. The status lines
    preceding the question may vary. Ambiguous parallel requests cannot be attributed to a task.
    """
    asked = question(message)
    if not session or not asked:
        return
    from akasha import approval, questions

    tasks = questions.selected(root, session)
    if not tasks:
        tasks = [task for task in approval.waiting(root) if task.shown_in == session]
        if len(tasks) != 1:
            return
    if any(task.kind == "agent" or task.session not in ("", session) for task in tasks):
        return
    versions = sorted((usage.key(task), task.kind, task.preview_sha, task.shown_at) for task in tasks)
    data = (session, versions, " ".join(asked.split()))
    trace.note(root, "approval_question", fingerprint=hashlib.sha256(repr(data).encode()).hexdigest()[:32])


def forget(root: Path, task_id: str) -> None:
    """Clean up progress markers kept by versions through 2.4.0."""
    (root / STATE_DIR / "told" / f"{task_id}.txt").unlink(missing_ok=True)
