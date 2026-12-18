"""Bind one chat question to exactly the versions that the session showed.

The session file contains references only. The prompt hook keeps the person's words in each local task as
usual. A reply ID connects them, so an interrupted hook cannot mix two answers. Showing another task never
adds it to the question. A grouped approval checks all members before recording the first approval.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from pathlib import Path

from akasha import approval, told, usage
from akasha.config import STATE_DIR
from akasha.repo import write_whole
from akasha.task import PREVIEW, TASK_ID, Task, digest, load, record, save


def _place(root: Path, session: str) -> Path:
    return root / STATE_DIR / "questions" / (hashlib.sha256(session.encode()).hexdigest() + ".json")


def _read(root: Path, session: str) -> dict:
    if not session:
        return {}
    try:
        question = json.loads(_place(root, session).read_text(encoding="utf-8"))
        if isinstance(question, dict) and isinstance(question.get("tasks"), dict) and \
                isinstance(question.get("asked"), (int, float)):
            return question
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        pass
    return {"tasks": {}}     # a damaged question must never redirect a reply to another task


def _version(task: Task) -> list:
    return [usage.key(task), task.number, task.kind, task.owner, task.session, task.shown_at, task.preview_sha]


def _members(root: Path, session: str, question: dict) -> list[Task]:
    names = question.get("tasks")
    if not names or not session:
        return []
    waiting = {task.id: task for task in approval.waiting(root)
               if task.shown_in == session and task.session in ("", session) and task.kind != "agent"}
    tasks = [waiting[name] for name in names if name in waiting]
    return tasks if {t.id: _version(t) for t in tasks} == names else []


def selected(root: Path, session: str) -> list[Task]:
    """Which tasks the question concerns, or none when a member left, expired or was shown again."""
    return _members(root, session, _read(root, session))


def presented(root: Path, task: Task) -> None:
    """A revised presentation supersedes a question about an earlier version, before the next reply."""
    versions = _read(root, task.shown_in).get("tasks", {})
    if task.id in versions and versions[task.id] != _version(task):
        _place(root, task.shown_in).unlink(missing_ok=True)


def _check(task: Task, session: str, *, resuming: bool = False) -> None:
    from akasha import flow
    if task.kind == "agent":
        raise ValueError("an agent account asks about a single result with `akasha result`")
    status = "approved" if resuming else "preview"
    if task.status != status or not task.workcopy or not task.preview_sha or not task.shown_at or \
            task.session not in ("", session) or task.shown_in != session or \
            not 0 <= time.time() - task.shown_at < approval.MAX_AGE:
        raise ValueError(f"{task.id} needs a current preview or reviewed plan in this session")
    change, outcome = flow._approval_subject(task)
    if (outcome or digest(record(task, PREVIEW))) != task.preview_sha:
        raise ValueError(f"{task.id} changed since it was shown. Run `akasha preview {task.id}`")
    if resuming and (task.approval.get("plan_sha" if outcome else "preview_sha") != task.preview_sha or
                     (change and task.approval.get("change_sha") != change)):
        raise ValueError(f"the local approval of {task.id} no longer matches the question")


def _session(root: Path, names: list[str]) -> str:
    if not names or len(set(names)) != len(names) or any(not TASK_ID.fullmatch(name) for name in names):
        raise ValueError("name each task once with its task ID")
    session = approval.session(root, sure=True)
    if not session:
        raise ValueError("a targeted question needs a known session. Show and approve one task at a time here")
    return session


def ask(root: Path, names: list[str]) -> str:
    """Select the exact already-shown tasks before the agent asks the person in chat."""
    session = _session(root, names)
    tasks = [load(root, name) for name in names]
    for task in tasks:
        _check(task, session)
    versions = {t.id: _version(t) for t in tasks}
    repeated = _read(root, session).get("tasks") == versions
    if not repeated:
        path = _place(root, session)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_whole(path, json.dumps({"tasks": versions, "asked": time.time()}))
        for task in tasks:
            if task.heard:
                task.heard = {}
                save(root, task)
    told.ask(root, tasks, repeated=repeated)
    if repeated:
        return "This question is already pending. Keep the existing reply, if any. Do not repeat the question."
    lines = [f"- {t.id} · {t.title} · {approval.shown(t)[0]} {t.preview_sha}" for t in tasks]
    return "\n".join(["Ask once in chat about exactly these versions:", *lines,
                      ("Only after the person's own message approves the whole list as shown, run "
                       f"`akasha approve {' '.join(names)}`. A progress update needs no question.")])


def receive(root: Path, session: str, prompt: str) -> str:
    """Route a human message to the bound question, leaving unrelated waiting tasks alone."""
    if not prompt.strip() or prompt.lstrip().startswith(approval.AUTOMATIC):
        return ""
    question = _read(root, session)
    if not question:
        return ""
    tasks = _members(root, session, question)
    if not tasks:
        _place(root, session).unlink(missing_ok=True)
        return ("[AKASHA] The question is stale. This message applies to no task. Check each task's status "
                "and bind the current versions with `akasha ask <task> ...` before asking in chat.")
    token = secrets.token_hex(16)
    answer = {"words": prompt.strip()[:approval.WORDS_KEPT], "session": session, "at": time.time(), "reply": token}
    for task in tasks:
        task.heard = answer.copy()
        save(root, task)
    question["reply"] = token
    write_whole(_place(root, session), json.dumps(question))
    names = " ".join(t.id for t in tasks)
    return (f"[AKASHA] This question covers {names}. Only if the person's message clearly approves all of them "
            f"as shown, run `akasha approve {names}`. A question alone requires an answer, not a new approval. "
            "Never approve an unclear or partial reply as consent to the whole list.")


def problem(root: Path, session: str, task: Task, group: dict | None) -> str:
    """A single command must never consume just part of an answer to a grouped question."""
    question = _read(root, session)
    heard = task.heard
    if not (question or group or heard.get("reply")):
        return ""
    members = question.get("tasks", {})
    if group is not None and question != group:
        return "the question or reply changed during approval. Read the latest reply first"
    if (group is None and len(members) != 1) or members.get(task.id) != _version(task):
        return "the approval must match the exact tasks and versions of the question in this session"
    if not heard.get("reply") or heard["reply"] != question.get("reply") or heard.get("session") != session or \
            float(heard.get("at") or 0) < question["asked"]:
        return "the person wrote nothing in this session after this question"
    return ""


def finish(root: Path, session: str, reply: str) -> None:
    if reply and _read(root, session).get("reply") == reply:
        _place(root, session).unlink(missing_ok=True)


def _recorded(task: Task, question: dict) -> bool:
    """Only the exact original reply can resume a decision already saved on this computer."""
    return bool(task.status == "approved" and question.get("reply") and
                task.approval.get("group_reply", {}).get("token") == question["reply"])


def _validate(root: Path, session: str, task: Task, question: dict) -> None:
    resuming = _recorded(task, question)
    _check(task, session, resuming=resuming)
    if resuming:
        if _read(root, session) != question or question["tasks"].get(task.id) != _version(task):
            raise ValueError("the question or reply changed during approval. Read the latest reply first")
    elif reason := problem(root, session, task, question):
        raise ValueError(reason)


def approve_many(root: Path, names: list[str]) -> str:
    """Consume one reply. Each task still writes its own evidence and passes its own gates."""
    from akasha import flow
    session = _session(root, names)
    question = _read(root, session)
    if len(names) < 2 or set(names) != set(question.get("tasks", {})):
        raise ValueError("the group must match the exact versions bound by `akasha ask <task> ...` in this session")
    for name in names:
        _validate(root, session, load(root, name), question)
    results = []
    try:
        for name in names:
            task = load(root, name)
            if _recorded(task, question):
                _validate(root, session, task, question)
                message = "Kept the existing approval."
                if not task.approval["group_reply"].get("published"):
                    flow._publish_approval(root, task)
            else:
                task, message = flow.approve(root, name, session_id=session, group=question)
            if not task.approval["group_reply"].get("published"):
                task.approval["group_reply"]["published"] = True
                save(root, task)
            results.append(f"{name}: {message}")
    except (OSError, LookupError, ValueError, RuntimeError) as error:
        saved = ", ".join(n for n in names if _recorded(load(root, n), question)) or "none"
        raise RuntimeError(f"Approvals recorded locally for {saved}. Stopped at {name}: {error}. "
                           f"With the same reply and versions, resume with `akasha approve {' '.join(names)}`.") from error
    finish(root, session, question["reply"])
    return "\n".join(results)
