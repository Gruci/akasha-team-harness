"""The two reviews of a task by another AI, in place of a person: of its plan before the build, and of its result
after the build.

The plan: the agent engine writes plan.md, then asks the akasha-reviewer agent to review it. The reviewer ends its
answer with a mark: `AKASHA-REVIEW: <task> <digest> PASS` or `... CHANGES`. When the reviewer stops, the hook
(SubagentStop) reads the mark and records the verdict for that version of the plan. An answer that records nothing
(no mark, or a mark for another version) while a task waits for its review does not end the reviewer: the hook asks
it once for the whole answer with its mark (unrecorded). A change of the plan after a
pass needs a new review. The review of the plan asks what is cheap to repair before any code is there: is what the
plan names real, what else does the change reach, does it use the code that exists, and can it be undone.

The result: after the checks passed, the same agent in a new context reads the preview, the plan, and the change
itself, and judges what a machine cannot see: is each rule built as the person approved it, with a test that proves
it; is the new code in the area that keeps that work; is no second code there for the same work. Its mark holds the
digest of the change and of what the review of the plan read. A change to either needs a new review of the result.
The server and the watch compare it with the records of the task (evidence.py).

A quick task has no plan: the reviewer reviews its change with impact.md, and the mark holds the digest of the change
(quick.py). That is its only review.

The reviewer judges each item of a fixed list (the akasha-reviewer agent names them, ITEMS here), one row each:
`| R1 | PASS | <evidence> |`. Each PASS or allowed N/A in a new answer needs evidence. Without it, or without a row,
Akasha records CHANGES with the reason, so that a mark alone never passes. The answer of the reviewer goes into
review.md (the plan) or result.md (the result) in the records: each change keeps why it passed.

A review after a repair of the plan need not judge each item again. Akasha keeps the rows of the last review of the
reviewer and the plan that it read; `akasha status <task> --review` gives the reviewer the items that did not pass
and the change of plan.md since then. The reviewer judges those again, and each item whose part of the plan changed,
and may answer `| R2 | KEPT | <why> |` for an item that passed and whose part did not change. Akasha replaces a KEPT
row with the row of the last review only when that row was PASS or N/A; else the PASS mark does not count. So
review.md still holds a row for each item, and the verdict still holds the digest of the current plan."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import time
from pathlib import Path

from akasha import config, forms, quick, usage, version
from collections.abc import Callable, Iterable

from akasha.task import PLAN, PREVIEW, Task, digest, digest_of, load, own_records, record, save

MARK = re.compile(r"AKASHA-REVIEW:\s*([a-z0-9][a-z0-9-]*)\s+([0-9a-f]{12})\s+(PASS|CHANGES)\b", re.I)
REVIEWER = "akasha-reviewer"
REVIEW = "review.md"
RESULT = "result.md"
# The items of each review. A plan has R1 to R4: Real, Reach, Reuse, Undo. The result of a task has V1 to V5: Rules,
# Decisions, Place, One, Team. A quick task has a change and no plan, and has Q1 to Q3.
# agents/akasha-reviewer.md tells what each item asks
ITEMS = {"plan": ("R1", "R2", "R3", "R4"), "quick": ("Q1", "Q2", "Q3"), "result": ("V1", "V2", "V3", "V4", "V5")}
# A plan that makes no new code has nothing to reuse; a revert undoes most changes; a result without a new function
# has no second code for the same work
MAY_BE_NA = ("R3", "R4", "V4")
ROW = re.compile(r"^\s*\|\s*([RQV][0-9]+)\b[^|\n]*\|\s*(PASS|FAIL|N/A|KEPT)\s*\|([^\n]*)$", re.I | re.M)
_BARE = re.compile(r"[\s\-–—.·/]*|n/?a", re.I)
KEEPS = ("PASS", "N/A")       # the verdicts of the last review that a KEPT row may keep
# What the review of the plan reads, by the kind of the task. One digest holds all of it: a preview that the person
# approved again needs a new review, as a plan that changed does. A quick task has its change
INPUTS = {"full": (PLAN, PREVIEW), "no-screen": (PLAN,), "agent": (PLAN, "request.md")}
# The kinds of task whose result is reviewed after the build. A quick task has the review of its change
RESULT_KINDS = ("full", "no-screen", "agent")
BOUND_FROM = (2, 3)              # the first version that binds the result to the inputs of its review
# The first line of review.md: the round, the verdict, the digest of what the review read, and who reviewed
FIRST = re.compile(r"^Round (\d+) · (PASS|CHANGES) · digest `([0-9a-f]{12})`(?: · ([\w-]+))?[ \t\r]*$", re.M)
ANSWER = "## The answer of the reviewer"
TABLE_FORMAT = "<!-- akasha-review-table: 2 -->"  # the first tables that require evidence for each PASS and N/A


def items(task: Task) -> tuple[str, ...]:
    return ITEMS["quick" if quick.is_quick(task) else "plan"]


def answer_rows(text: str) -> dict[str, tuple[str, str]]:
    """The row of each item in the answer of the reviewer: item -> (verdict, evidence). A later row wins."""
    return {item.upper(): (verdict.upper(), evidence.strip().rstrip("|").strip())
            for item, verdict, evidence in ROW.findall(text or "")}


def verdicts(text: str) -> dict[str, str]:
    """The verdict of each item in the answer of the reviewer: item -> PASS, FAIL, N/A, or KEPT. A later row wins."""
    return {item: verdict for item, (verdict, _evidence) in answer_rows(text).items()}


def _plan_text(task: Task) -> str:
    try:
        return record(task, PLAN).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    except OSError:
        return ""


def _last(task: Task) -> dict:
    """The rows of the last review that a KEPT row may keep: only of the reviewer agent, of a plan, with the plan
    that it read. Else {}."""
    if quick.is_quick(task) or task.review.get("source") != "reviewer" or "plan" not in task.review:
        return {}
    return task.review.get("rows") or {}


def _bare(row: dict) -> bool:
    """A placeholder or an empty cell gives no evidence for a PASS or N/A."""
    evidence = re.sub(r"\s*\(kept from round \d+\)$", "", str(row.get("evidence") or "").strip())
    return bool(_BARE.fullmatch(evidence.strip()))


def carry(task: Task, found: dict[str, tuple[str, str]], *, keep: bool = True) -> dict[str, dict]:
    """The rows of this answer, each KEPT row replaced by the row of the last review when that row was PASS or N/A.
    A KEPT row without such a row stays KEPT, and problem() refuses it."""
    last = _last(task) if keep else {}
    rounds = int(task.review.get("rounds", 0)) + 1
    rows = {}
    for item, (verdict, evidence) in found.items():
        if item not in items(task):
            continue
        before = last.get(item) or {}
        rows[item] = (dict(before) if verdict == "KEPT" and before.get("verdict") in KEEPS else
                      {"verdict": verdict, "evidence": evidence, "round": rounds})
    return rows


def check_again(task: Task) -> str:
    """Why a result review must wait after a failed rerun of the checks, or ""."""
    from akasha import flow
    if flow.refuted(task):
        return (f"The checks ran again on the same work and failed. Run `akasha check {task.id}` and wait for "
                "the checks to pass before reviewing the result.")
    return ""


def brief(task: Task) -> str:
    """What the reviewer judges again, for `akasha status <task> --review`: the items that did not pass the last
    review, the items that it may keep, and the change of plan.md since that review."""
    wanted = items(task)
    if quick.is_quick(task):
        return f"A quick task: judge each item, {', '.join(wanted)}."
    if result_needed(task) and passed(task) and task.checks.get("commit"):
        if why := check_again(task):
            return why
        if now := result_digest(task):
            if result_passed(task):
                return f"Round {task.result.get('rounds', 1)} passed this result (digest {now}): it needs no new review."
            return (f"The review of the result: the plan passed, and the checks passed on the build. Read the change "
                    f"itself, and judge each item, {', '.join(ITEMS['result'])}. Result digest {now}."
                    + (f" The last review of the result gave {task.result.get('verdict')}"
                       + (f" ({task.result['problem']})" if task.result.get("problem") else "")
                       + ": judge each item again." if task.result else ""))
    last = _last(task)
    if not last:
        return f"No earlier review of the akasha-reviewer agent to build on: judge each item, {', '.join(wanted)}."
    rounds, before = task.review.get("rounds", 1), task.review["plan"]
    if passed(task):
        return f"Round {rounds} passed this version of the plan: it needs no new review."
    read, now = task.review.get("inputs") or {}, inputs(task)
    moved = [name for name in now if name != PLAN and read.get(name) != now[name]]
    keep = [item for item in wanted if (last.get(item) or {}).get("verdict") in KEEPS and not _bare(last[item])]
    again = [item for item in wanted if item not in keep]
    change = "".join(difflib.unified_diff(before.splitlines(True), _plan_text(task).splitlines(True),
                                          f"plan.md (round {rounds})", "plan.md (now)"))
    return "\n".join([
        f"Last review: round {rounds} · {task.review.get('verdict')} · digest {task.review.get('plan_sha')}",
        f"Judge again: {', '.join(again) or 'none'}.",
        f"May keep, only when the change below does not touch its part of the plan and you have no doubt: "
        f"{', '.join(keep) or 'none'}. Write `| <item> | KEPT | <why> |` for each item that you keep.",
        *([f"Changed since round {rounds}, beside the plan: {', '.join(moved)}. Read them again: an item that "
           "they touch cannot be kept."] if moved else []),
        f"The change of plan.md since round {rounds}:", change.rstrip("\n") or "(none)"])


def problem(task: Task, found: dict[str, str]) -> str:
    """Why a PASS mark does not count, or "" when each item of the task passed."""
    return problem_of(items(task), found)


def problem_of(wanted: Iterable[str], found: dict[str, str]) -> str:
    """Why the verdicts `found` do not pass each item of `wanted`, or ""."""
    wanted = tuple(wanted)
    missing = [item for item in wanted if item not in found]
    failed = [item for item in wanted if found.get(item) == "FAIL"]
    absent = [item for item in wanted if found.get(item) == "N/A" and item not in MAY_BE_NA]
    kept = [item for item in wanted if found.get(item) == "KEPT"]
    reasons = ([f"no verdict for {', '.join(missing)}"] if missing else []) + \
        ([f"{', '.join(failed)} failed"] if failed else []) + \
        ([f"{', '.join(absent)} cannot be N/A"] if absent else []) + \
        ([f"{', '.join(kept)} cannot be kept: not PASS in the last review of the reviewer"] if kept else [])
    return "; ".join(reasons)


def knowledge_plan(task: Task) -> bool:
    if quick.is_quick(task) or not task.workcopy:
        return False
    from akasha import steps
    from akasha.knowledge_format import is_path
    return any(is_path(path) for step in steps.parse(_plan_text(task)) for path in step.files)


def task_problem(task: Task, rows: dict[str, dict], *, result: bool = False) -> str:
    why = answer_problem(ITEMS["result"] if result else items(task), rows)
    required = "V4" if result else "R3"
    if not why and rows.get(required, {}).get("verdict") != "PASS" and knowledge_plan(task):
        return f"{required} must verify the meaning, scope and examples of team knowledge, even for JSON alone"
    return why


def answer_problem(wanted: tuple[str, ...], rows: dict[str, dict]) -> str:
    """Check a new PASS after resolving KEPT rows. The server still reads verdicts from older records as they are."""
    why = problem_of(wanted, {item: row["verdict"] for item, row in rows.items()})
    bare = [item for item in wanted if rows.get(item, {}).get("verdict") in KEEPS and _bare(rows[item])]
    if bare:
        return (why + "; " if why else "") + f"{', '.join(bare)} passed without evidence"
    return why


def told(task: Task) -> str:
    """The reason that the last PASS mark did not count, for the next step, or ""."""
    found = task.review.get("problem")
    return (f" The last PASS mark did not count ({found}): ask the reviewer again, with one row for each item."
            if found else "")


def plan_digest(task: Task) -> str:
    """The human approval. subject_digest and result_digest still bind the complete plan."""
    from akasha import decisions
    scope = decisions.current(task)
    return scope.digest if scope else digest(record(task, PLAN))


def input_digests(kind: str, read: Callable[[str], bytes | None]) -> dict[str, str]:
    """The digest of each file that the review of a task of this kind reads, in a fixed order: name -> digest, or
    "" for a file that is not there. `read` gives the bytes of a record. No path of a computer goes in."""
    found = {}
    for name in INPUTS.get(kind, INPUTS["full"]):
        data = read(name)
        # A form that nobody filled is a file that is not there (forms.py)
        found[name] = digest_of(data) if data is not None and not forms.is_form(data) else ""
    return found


def combined(found: dict[str, str]) -> str:
    """One digest of the input of a review, or "" when a file is missing."""
    if not found or not all(found.values()):
        return ""
    return hashlib.sha256("\n".join(f"{name} {sha}" for name, sha in found.items()).encode()).hexdigest()[:12]


def inputs(task: Task) -> dict[str, str]:
    """The digest of each file that the review of the task reads, from the work copy."""
    def read(name: str) -> bytes | None:
        try:
            return record(task, name).read_bytes()
        except OSError:
            return None
    return input_digests(task.kind, read) if task.workcopy else {}


def subject_digest(task: Task) -> str:
    """The digest that a review mark names: of the input of the review (the plan, and what the plan answers), or
    of the change of a quick task. Each place uses this one: the request and the mark of a review, passed(), the
    gate, the review of the agent engine itself, and the evidence of the server."""
    return quick.digest(task) if quick.is_quick(task) else combined(inputs(task))


def change_text(tree: Path, start: str, own: Iterable[str], end: str = "") -> str:
    """The lines that a change adds and removes and the new content of each binary file, outside the task records.
    A merge of the default branch that moves a line or changes its surroundings keeps the same result."""
    from akasha.repo import git
    from akasha.task import each
    shown = git(tree, "-c", "core.quotePath=false", "-c", "diff.algorithm=myers", "diff", "--no-renames",
                "--no-color", "--no-ext-diff", "--no-textconv", "--full-index", "-U0", "--src-prefix=a/",
                "--dst-prefix=b/", start, *([end] if end else []), "--", ".",
                *(f":(exclude){folder.rstrip('/')}/**" for folder in each(own)), env={"LC_ALL": "C"})
    if shown.returncode:
        raise RuntimeError(f"git diff failed in {tree}: {shown.stderr.strip()[:300]}")
    # --full-index gives the blob id even for an unstaged change. Read it from the very same diff as the paths.
    kept = []
    blob = ""
    deleted = False
    for line in shown.stdout.replace("\r\n", "\n").split("\n"):
        if line.startswith("diff --git "):
            blob, deleted = "", False
        elif line.startswith("deleted file mode "):
            deleted = True
        elif line.startswith("index "):
            found = re.fullmatch(r"index [0-9a-f]+\.\.([0-9a-f]{40}|[0-9a-f]{64})(?: [0-7]+)?", line)
            blob = found[1] if found else ""
        elif line.startswith("Binary files "):
            if not blob or (not blob.strip("0")) != deleted:
                raise RuntimeError(f"git diff did not give the content of a binary file in {tree}: {line}")
            kept.extend((line, "binary gone" if deleted else f"binary {blob}"))
        elif line.startswith(("+", "-")):
            kept.append(line)
    return "\n".join(kept)


def _transition(tree: Path, start: str, end: str) -> bool:
    """Only a task that actually moves the team across 2.3, up or down, needs the format the older side knows.
    Compare the two ends of this change. A task that merely started on an older default branch is no transition."""
    try:
        before = config.parse(config.shown(tree, start) or "").version
        after = (config.parse(config.shown(tree, end) or "") if end else config.load(tree)).version
    except (config.ConfigError, OSError, UnicodeError):
        return False
    if not before or not after:
        return False
    return (version.number(before)[:2] < BOUND_FROM) != (version.number(after)[:2] < BOUND_FROM)


def bound(change: str, read: dict[str, str]) -> str:
    """Hold the result to the plan and what it answers. A change alone or incomplete records give no verdict."""
    subject = combined(read)
    return hashlib.sha256(f"{change}\n{subject}".encode()).hexdigest()[:12] if change and subject else ""


def change_digest(tree: Path, start: str, own: Iterable[str], end: str = "", *,
                  read: dict[str, str] | None = None) -> str:
    """The digest of a change, bound to the review inputs when computing a result. "" for no change."""
    if read is not None and (not read or not all(read.values())):
        return ""
    text = change_text(tree, start, own, end)
    if not text:
        return ""
    if read is not None and any(f"+++ b/{name}\n" in text for name in config.PLACES) and _transition(tree, start, end):
        # A 2.2 computer writes the upgrade. A 2.2 server reads the downgrade. Both know only the original lines.
        text = "\n".join(line for line in text.splitlines() if not line.startswith("binary "))
        read = None
    change = hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:12]
    return bound(change, read) if read is not None else change


def result_needed(task: Task) -> bool:
    """True for a task whose result the reviewer judges after the build."""
    return task.kind in RESULT_KINDS


def result_digest(task: Task) -> str:
    """The digest of the result of the task as the work copy has it now, or "" before any change."""
    if not task.workcopy or not result_needed(task):
        return ""
    tree = Path(task.workcopy)
    return change_digest(tree, quick.base(tree), own_records(task), read=inputs(task))


def result_passed(task: Task) -> bool:
    """True when the reviewer passed the result as it is now."""
    current = result_digest(task)
    return bool(current) and task.result.get("verdict") == "PASS" and task.result.get("sha") == current


def result_told(task: Task) -> str:
    found = task.result.get("problem")
    return (f" The last PASS mark did not count ({found}): ask the reviewer again, with one row for each item."
            if found else "")


def note_result(root: Path, task: Task, verdict: str, sha: str, source: str, rows: dict[str, dict] | None = None,
                why: str = "") -> None:
    """Record the verdict of a review of the result."""
    rounds = int(task.result.get("rounds", 0)) + 1
    task.result = {"verdict": verdict.upper(), "sha": sha, "at": time.strftime("%Y-%m-%d %H:%M"), "source": source,
                   "rounds": rounds, **({"problem": why} if why else {}), **({"rows": rows} if rows else {})}
    task.stats["result_rounds"] = rounds
    save(root, task)
    usage.note_event(root, task, "verdict", subject="result", verdict=task.result["verdict"], round=rounds,
                     digest=sha, source=source)


def keep_result(task: Task, text: str) -> None:
    """Write the answer of the review of the result into result.md in the records: it merges with the change, and
    the server reads the verdict from it (evidence.py)."""
    if not task.workcopy:
        return
    path = record(task, RESULT)
    path.parent.mkdir(parents=True, exist_ok=True)
    said, rows = task.result, task.result.get("rows") or {}
    table = ["| Item | Verdict | Evidence |", "|:--|:--|:--|"]
    for item in ITEMS["result"]:
        row = rows.get(item) or {"verdict": "—", "evidence": "no row"}
        table.append(f"| {item} | {row['verdict']} | {row['evidence']} |")
    source = str(said.get("source") or "reviewer")
    path.write_text(f"# Review of the result of {task.id}\n\nRound {said.get('rounds', 1)} · {said.get('verdict')} · "
                    f"digest `{said.get('sha')}` · {source}\n\n"
                    + (f"## The items\n\n{TABLE_FORMAT}\n\n" + "\n".join(table) + "\n\n" if rows or source != "self" else "")
                    + f"{ANSWER}\n\n{text.strip()}\n", encoding="utf-8")


def take_result(root: Path, task: Task, verdict: str, sha: str, source: str, text: str) -> str:
    """Record the answer of a reviewer about the result, and give the line that tells it. A PASS mark without a
    passed row for each item counts as CHANGES."""
    answered = answer_rows(text)
    rows = {item: {"verdict": said, "evidence": evidence} for item, (said, evidence) in answered.items()
            if item in ITEMS["result"]}
    why = task_problem(task, rows, result=True) if verdict == "PASS" else ""
    note_result(root, task, "CHANGES" if why else verdict, sha, source, rows, why)
    keep_result(task, text)
    return (f"the reviewer gave {task.result['verdict']} to the result of {task.id}"
            + (f" (the PASS mark did not count: {why})" if why else ""))


def parse(text: str) -> dict:
    """What review.md tells: the round, the verdict, the digest, who reviewed, and the verdict of each item. {}
    when the file has no first line of a review. The answer of the reviewer below the table does not count: its
    KEPT rows are in the table as the rows that they keep."""
    found = FIRST.search(text or "")
    if not found:
        return {}
    table = text.split(ANSWER, 1)[0]
    rows = answer_rows(table)
    parsed = {"round": int(found.group(1)), "verdict": found.group(2), "digest": found.group(3),
              "source": found.group(4) or "reviewer", "rows": {item: pair[0] for item, pair in rows.items()}}
    if TABLE_FORMAT in table.splitlines():
        parsed["evidence"] = {item: pair[1] for item, pair in rows.items()}
    return parsed


def record_problem(wanted: tuple[str, ...], said: dict) -> str:
    """A new table must still have its evidence. Older plans and quick changes keep their recorded verdicts."""
    rows = said.get("rows") or {}
    if "evidence" not in said:
        return problem_of(wanted, rows)
    return answer_problem(wanted, {item: {"verdict": verdict, "evidence": said["evidence"].get(item)}
                                   for item, verdict in rows.items()})


def passed(task: Task) -> bool:
    """True when the review passed its input as it is now: the plan, and the files that the plan answers."""
    current = combined(inputs(task))
    return bool(current) and task.review.get("verdict") == "PASS" and task.review.get("plan_sha") == current


def awaits(task: Task) -> str:
    """The review that the task waits for now, or "": "plan" when no review judged this version of its input (for a
    quick task, of its change), "result" when the plan passed, the checks ran on the build, and no review judged the
    result as it is now."""
    if task.status in ("merged", "closed", "landing") or not task.workcopy:
        return ""
    if not quick.is_quick(task) and not forms.written(record(task, PLAN)):
        return ""
    current = subject_digest(task)
    if current and task.review.get("plan_sha") != current:
        return "plan"
    if result_needed(task) and passed(task) and task.checks.get("commit") and not check_again(task):
        now = result_digest(task)
        if now and task.result.get("sha") != now:
            return "result"
    return ""


def _missed(root: Path, task_id: str) -> Path:
    from akasha.config import STATE_DIR
    return root / STATE_DIR / "missed" / f"{task_id}.json"


def miss(root: Path, task: Task, why: str, others: list[str] | None = None) -> None:
    """Keep that an answer of the reviewer recorded nothing for the review that the task waits for now, with the
    digest of that version. `why`: "none" (no mark) or "stale" (a mark for another version). `others`: the other
    tasks of the session that waited for a review then, when the answer named no task. On this computer only, in a
    file of its own: the hook writes no record of a task for it. A failure stops nothing."""
    which = awaits(task)
    sha = result_digest(task) if which == "result" else subject_digest(task)
    try:
        place = _missed(root, task.id)
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(json.dumps({"subject": which, "sha": sha, "why": why, "others": others or []}),
                         encoding="utf-8")
    except OSError:
        pass


def missed(root: Path, task: Task) -> str:
    """One line for `akasha status <task> --brief` when the last answer of the reviewer recorded nothing for the
    version that still waits for its review, or "". A verdict of that version, or a new version, ends it: the main
    session then reads here why no review is recorded, and does not search for it. The line names no digest: the
    reviewer marks the version that it read, and after a mark for another version it reads what changed first.
    An answer without a mark while several tasks waited names no task either: the line says so."""
    try:
        kept = json.loads(_missed(root, task.id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    which = awaits(task)
    now = (result_digest(task) if which == "result" else subject_digest(task)) if which else ""
    if not isinstance(kept, dict) or not which or kept.get("subject") != which or kept.get("sha") != now:
        return ""
    what = "result" if which == "result" else "plan or change"
    whole = ("its whole answer: the table with one row for each item, and as the last line the mark with the task "
             "and the digest of the version that it read")
    if kept.get("why") == "stale":
        return (f"reviewer: the last answer of the akasha-reviewer agent recorded no verdict for this version of the "
                f"{what}: its mark named another version. Ask the same agent again (SendMessage) to run `akasha "
                f"status {task.id}` (the digest of the plan or of the change now) and `akasha status {task.id} "
                "--review` (which review the task needs, what changed, and the digest of a result), to read and "
                f"judge what changed since the version that it read, and then to give {whole}")
    others = [str(name) for name in kept.get("others") or []]
    if others:
        return (f"reviewer: an answer of the akasha-reviewer agent had no review mark while this task and "
                f"{', '.join(others)} waited for a review, so Akasha recorded no verdict and does not know which "
                f"task it read. When it read this task, ask the same agent again (SendMessage) for {whole}")
    return (f"reviewer: the last answer of the akasha-reviewer agent recorded no verdict for this version of the "
            f"{what}: it had no review mark. Ask the same agent again (SendMessage) for {whole}")


def forget(root: Path, task_id: str) -> None:
    _missed(root, task_id).unlink(missing_ok=True)


def unrecorded(root: Path, payload: dict, recorded: list[tuple[str, str]], stale: list[str]) -> str:
    """What to tell the akasha-reviewer agent of Claude Code whose answer recorded no verdict, or "". The hook then
    keeps the agent running with this text (SubagentStop, `decision: block`), and the agent adds what is missing in
    its own context: nothing reaches the main session from this hook, which would else search why no review is
    recorded.

    It asks once: a stop that this hook continued ends (`stop_hook_active`). Each time, also that second time, it
    keeps for the task that no verdict came (miss), and `akasha status <task> --brief` tells it until a verdict of
    that version comes: the main session has a place to read it when the reviewer does not repair it, or never
    stops again. It asks only while a task of the session waits for a review: an answer to a question, after the verdict of this version, is no review. It names
    no digest: the reviewer has the digest of the version that it read, and a digest from here would let it mark a
    version that it did not read. It asks for the whole answer again, not for the mark alone: the hook reads the
    last round of the transcript, and the table of the round before may not be in it."""
    reviewer = usage.kind_of(payload).split(":")[-1] == REVIEWER
    if recorded or not reviewer:
        return ""
    again = not payload.get("stop_hook_active")
    from akasha.task import all_local
    session = str(payload.get("session_id") or "")
    waiting = [task for task in all_local(root)
               if (not session or not task.session or task.session == session) and awaits(task)]
    moved = [task.id for task in waiting if task.id in stale]
    whole = ("the table with one row for each item, and as the last line the mark `AKASHA-REVIEW: <task> <digest> "
             "PASS` or `CHANGES`")
    for task in waiting if not stale else [task for task in waiting if task.id in stale]:
        miss(root, task, "stale" if stale else "none",
             [] if stale else [other.id for other in waiting if other.id != task.id])
    if not again:
        return ""
    if moved:
        return (f"[AKASHA] The review mark of {', '.join(moved)} names another version than the task has now, so "
                f"Akasha recorded no verdict. Run `akasha status {moved[0]}` again: it shows the digest of the plan "
                f"or of the change as it is now. Run `akasha status {moved[0]} --review` again: it tells which "
                "review the task needs, what changed since the last one, and the digest of a result. Read what "
                f"changed and judge it, then give your whole answer once more: {whole}.")
    if waiting and not stale:
        return ("[AKASHA] Akasha found no review mark of a task in your answer, so it recorded no verdict. Give your "
                f"whole answer once more: {whole}, with the task and the digest of the version that you read. Judge "
                "nothing again for this. When this answer was no review, say that in one line.")
    return ""


def _subject(task: Task) -> str:
    """What the first review of a task judges, for the record of the usage: the plan, or the change of a quick
    task, which counts with the reviews of a result."""
    return "result" if quick.is_quick(task) else "plan"


def note(root: Path, task: Task, verdict: str, sha: str, source: str, found: dict[str, str] | None = None,
         why: str = "", rows: dict[str, dict] | None = None, plan: str | None = None,
         read: dict[str, str] | None = None) -> None:
    """Record a verdict. `rows` and `plan` (the rows of the reviewer and the plan that it read) let the next review
    keep the rows that passed."""
    rounds = int(task.review.get("rounds", 0)) + 1
    task.review = {"verdict": verdict.upper(), "plan_sha": sha, "at": time.strftime("%Y-%m-%d %H:%M"),
                   "source": source, "rounds": rounds, **({"items": found} if found else {}),
                   **({"problem": why} if why else {}), **({"rows": rows} if rows else {}),
                   **({"plan": plan} if plan is not None else {}), **({"inputs": read} if read else {})}
    task.stats["review_rounds"] = rounds
    save(root, task)
    usage.note_event(root, task, "verdict", subject=_subject(task), verdict=task.review["verdict"], round=rounds,
                     digest=sha, source=source)


def keep(task: Task, verdict: str, sha: str, text: str) -> None:
    """Write the answer of the review into review.md in the records: it merges with the change, and the server
    reads the verdict from it (evidence.py). The first line tells who reviewed; the next one, the digest of each
    file that the review read. review.md itself is no input of a review."""
    if not task.workcopy:
        return
    path = record(task, REVIEW)
    path.parent.mkdir(parents=True, exist_ok=True)
    rounds, rows = task.review.get("rounds", 1), task.review.get("rows") or {}
    table = ["| Item | Verdict | Evidence |", "|:--|:--|:--|"]
    for item in items(task):
        row = rows.get(item) or {"verdict": "—", "evidence": "no row", "round": rounds}
        kept = f" (kept from round {row['round']})" if row.get("round", rounds) != rounds else ""
        table.append(f"| {item} | {row['verdict']} | {row['evidence']}{kept} |")
    source = str(task.review.get("source") or "reviewer")
    read = "".join(f"- `{name}` `{digest}`\n" for name, digest in (task.review.get("inputs") or {}).items())
    path.write_text(f"# Review of {task.id}\n\nRound {rounds} · {verdict} · digest `{sha}` · {source}\n\n"
                    + (f"What the review read:\n\n{read}\n" if read else "")
                    + (f"## The items\n\n{TABLE_FORMAT}\n\n" + "\n".join(table) + "\n\n" if rows or source != "self" else "")
                    + f"{ANSWER}\n\n{text.strip()}\n", encoding="utf-8")


def _answers(path: str) -> tuple[str, str]:
    """Each text of the agent in the last round of a transcript file (JSON lines), in its order, and the last
    report that it handed back with the SubagentHandback tool (in auto mode the report goes there). The reviewer
    can write its table before its last tool call and end with a short report: the table is in an earlier text of
    the same round. Both come from the last round only: an agent that was asked again keeps its earlier rounds
    in the file, and an earlier report is not this answer."""
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines() if path else []
    except OSError:
        lines = []
    texts: list[str] = []
    handback = ""
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") if isinstance(entry, dict) else None
        if isinstance(message, dict) and message.get("role") == "user" and not entry.get("isMeta"):
            content = message.get("content")
            if isinstance(content, str) or any(isinstance(block, dict) and block.get("type") == "text"
                                               for block in content or []):
                break                      # the request of this round: an earlier round is not this answer
            continue                       # a tool result inside this round
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        content = message.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
        said = []
        for block in (item for item in blocks if isinstance(item, dict)):
            if block.get("type") == "text":
                said.append(str(block.get("text") or ""))
            if not handback and block.get("type") == "tool_use" and block.get("name") == "SubagentHandback":
                handback = str((block.get("input") or {}).get("message") or "")
        texts[:0] = said                              # the lines come last first: keep the order of the round
    return "\n".join(text for text in texts if text), handback


def on_subagent_stop(root: Path, payload: dict, agent: str = "claude",
                     recorded: list[tuple[str, str]] | None = None, stale: list[str] | None = None) -> str:
    """Record each review mark of the reviewer agent. The mark counts only for the plan as it is now. In Claude Code
    only the akasha-reviewer agent reviews: a mark of another subagent does not count. Codex has no such agent, and
    its rules ask for a separate reviewer. A PASS mark without a passed row for each item counts as CHANGES. A KEPT row
    counts as the row of the last review only when that row passed. `stale` takes each task whose mark named another
    version or a result whose checks have since failed, and so recorded nothing (unrecorded)."""
    if agent == "claude" and usage.kind_of(payload).split(":")[-1] != REVIEWER:
        return ""
    said, handback = _answers(str(payload.get("agent_transcript_path") or ""))
    # Each text of the round counts, also when the last message is only a short report: the table of the items can
    # be in an earlier text. Without the table, a PASS mark does not count (problem)
    last = str(payload.get("last_assistant_message") or "")
    text = "\n".join(part for part in (said, handback, last if last not in said else "") if part)
    answered = answer_rows(text)
    lines = []
    told = recorded if recorded is not None else []     # for the record of the usage: what this stop judged
    marks = dict.fromkeys((name.lower(), sha.lower(), verdict.upper()) for name, sha, verdict in MARK.findall(text))
    for task_id, sha, verdict in marks:
        try:
            task = load(root, task_id)
        except LookupError:
            continue
        what = "change" if quick.is_quick(task) else "plan"
        if sha != subject_digest(task) and sha == result_digest(task):
            if why := check_again(task):
                lines.append(why)
                if stale is not None:
                    stale.append(task.id)                 # the answer is for this task, not for another one that waits
                continue
            lines.append(take_result(root, task, verdict, sha, "reviewer", text))
            told.append((usage.key(task), "result"))
            continue
        if sha != subject_digest(task):
            lines.append(f"the review mark of {task_id} is for another version of the {what}")
            if stale is not None:
                stale.append(task.id)
            continue
        rows = carry(task, answered)
        found = {item: row["verdict"] for item, row in rows.items()}
        why = task_problem(task, rows) if verdict == "PASS" else ""
        note(root, task, "CHANGES" if why else verdict, sha, "reviewer", found, why, rows,
             None if quick.is_quick(task) else _plan_text(task), None if quick.is_quick(task) else inputs(task))
        keep(task, task.review["verdict"], sha, text)
        told.append((usage.key(task), _subject(task)))
        lines.append(f"the reviewer gave {task.review['verdict']} to the {what} of {task_id}"
                     + (f" (the PASS mark did not count: {why})" if why else ""))
    return "; ".join(lines)
