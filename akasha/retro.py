"""The retro: what stops the work again and again. A repeated failure of the same kind is a rule that the team can
turn into a check, so that the AI meets it before the merge and not after it."""

from __future__ import annotations

import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path

from akasha import config, repo, told, trace, usage
from akasha.config import LABEL
from akasha.task import Task, parse_block

MERGED_SHOWN = 50

LESSONS = {
    "timeout": "Use the existing client with a timeout and test a slow response.",
    "silent": "Handle the error explicitly and test what the caller sees when it fails.",
    "function": "Separate responsibilities at the next edit and test each public outcome.",
    "migration": "Test the migration against existing data and document recovery.",
    "env": "Keep the setting in the environment template and test missing configuration.",
    "file": "Identify the owning area and move a separate responsibility behind its entry.",
}


def suggestions(team: config.Team, items: list[dict]) -> list[str]:
    """Propose a narrow lesson from repeated observations. Never edit a team policy here."""
    counts = Counter((rule, event["path"]) for event in items if event.get("kind") == "edit_failed"
                     and event.get("path") for rule in set(event.get("rules") or []))
    advice = {**LESSONS, **{rule.name: rule.say for rule in team.rules}}
    result = []
    for (rule, path), count in counts.most_common(5):
        if count < 2:
            break
        action = advice.get(rule, f"Add a regression case for {rule} and record the approved fix in the area guide.")
        result.append(f"Proposal for team review · {path} · {rule} ({count} edits) · {action}")
    return result


def workflow(merged: list[tuple[Task, str]]) -> list[str]:
    """Compare tasks from start to merge, including tasks with no personal approval."""
    groups: dict[str, list[tuple[dict, float]]] = {}
    for task, at in merged:
        data = task.stats
        try:
            minutes = (datetime.fromisoformat(at).timestamp() - float(data["started_at"])) / 60
        except (KeyError, TypeError, ValueError):
            continue
        if minutes >= 0:
            mode = "routine" if task.kind == "quick" and data.get("routine") else task.kind
            groups.setdefault(mode, []).append((data, minutes))
    result = []
    for mode, group in sorted(groups.items()):
        stats = [data for data, _ in group]

        totals: Counter[str] = Counter()
        for data in stats:
            totals.update({key: value for key, value in data.items() if isinstance(value, int)})
        times = [minutes for _, minutes in group]
        context = [data["context"] for data in stats if isinstance(data.get("context"), dict)]
        chars = [c["chars"] for c in context if isinstance(c.get("chars"), int)]
        candidates = sum(c["candidates"] for c in context if isinstance(c.get("candidates"), int))
        result.append(f"{mode} · {len(group)} tasks" +
                      (f" · median start to merge {statistics.median(times):.0f} min" if len(times) >= FEW else "") +
                      (f" · median context {statistics.median(chars):.0f} chars" if chars else "") +
                      (f" · {candidates} reuse candidates shown" if candidates else "") +
                      f" · {totals['files']} files · {totals['review_rounds'] + totals['result_rounds']} review rounds"
                      f" · {totals['duplicates']} duplicate candidates (peak per task)"
                      f" · {totals['wraps']} declared wrappers")
    return result


def _approval_line(where: str, shown: int, approved: int, reasons: Counter[str]) -> str:
    parts = ", ".join(f"{told.REASONS[key]} {count}" for key, count in reasons.most_common()
                      if key in told.REASONS)
    return (f"Approvals {where} · presentations {shown} · approvals {approved} · reapprovals {reasons.total()}"
            + (f" ({parts})" if parts else ""))


def local_approvals(items: list[dict]) -> list[str]:
    """A presentation, an explicit selection, a question in chat and a recorded approval are distinct events."""
    shown = sum(row.get("kind") == "approval_shown" for row in items)
    approvals = [row for row in items if row.get("kind") == "approval_recorded"]
    asks = [row for row in items if row.get("kind") == "approval_ask"]
    questions = Counter(row["fingerprint"] for row in items if row.get("kind") == "approval_question"
                        and isinstance(row.get("fingerprint"), str))
    lines = []
    if shown or approvals:
        reasons = Counter(row["reason"] for row in approvals
                          if isinstance(row.get("reason"), str) and row["reason"] in told.REASONS)
        lines.append(_approval_line("on this computer", shown, len(approvals), reasons))
    if questions:
        lines.append(f"While awaiting approval on this computer · closing questions {questions.total()} "
                     f"· repeated questions {questions.total() - len(questions)}")
    if asks:
        suppressed = sum(row.get("repeated") is True for row in asks)
        lines.append(f"Explicit approval requests on this computer · attempts {len(asks)} "
                     f"· duplicate requests suppressed {suppressed}")
    return lines


def team_approvals(tasks: list[Task]) -> list[str]:
    """Only compare tasks carrying approval metrics. Older tasks have unknown counts."""
    reasons: Counter[str] = Counter()
    shown = approved = measured = 0
    for task in tasks:
        data = task.stats.get("approval_metrics")
        if not isinstance(data, dict):
            continue
        measured += 1
        shown += data["shown"] if isinstance(data.get("shown"), int) else 0
        approved += data["approved"] if isinstance(data.get("approved"), int) else 0
        if isinstance(data.get("reasons"), dict):
            reasons.update({key: n for key, n in data["reasons"].items()
                            if key in told.REASONS and isinstance(n, int) and n > 0})
    return [_approval_line(f"on merged tasks with metrics ({measured})", shown, approved, reasons)] if measured else []


def report(root: Path) -> list[str]:
    items = trace.read(root)
    lines = local_approvals(items)
    checks = Counter(item.get("check", "") for item in items if item.get("kind") == "check_failed")
    blocks = Counter((item.get("reason") or "")[:90] for item in items if item.get("kind") == "blocked")
    server = Counter(name for item in items if item.get("kind") == "server_check_failed"
                     for name in item.get("checks") or [])
    if checks:
        lines.append("Failed checks on this computer: " + ", ".join(f"{name} {count}" for name, count in
                                                                     checks.most_common(5)))
    if server:
        lines.append("On this computer, failed on GitHub after they passed here: " + ", ".join(
            f"{name} {count}" for name, count in server.most_common(5)))
    edits = Counter(rule for item in items if item.get("kind") == "edit_failed" for rule in item.get("rules") or [])
    if edits:
        # A rule that many edits break is a rule that the AI did not know before it wrote: a line for the guides
        lines.append("Rules that an edit broke on this computer, repaired at once: " + ", ".join(
            f"{name} {count}" for name, count in edits.most_common(5)))
        lines += suggestions(config.load(root), items)
    if blocks:
        lines.append("Stopped actions on this computer: " + "; ".join(f"{count}× {reason}" for reason, count in
                                                                      blocks.most_common(5)))
    merged = repo.gh_json(root, "pr", "list", "--label", LABEL, "--state", "merged", "--limit", str(MERGED_SHOWN),
                          "--json", "body,mergedAt") if repo.origin(root) else None
    found = [(task, str(item.get("mergedAt") or "")) for item in merged or []
             if (task := parse_block(item.get("body") or "")) is not None]
    tasks = [task for task, _at in found]
    if tasks:
        failures: Counter[str] = Counter()
        on_server: Counter[str] = Counter()
        for task in tasks:
            failures.update(task.stats.get("check_failures") or {})
            on_server.update(task.stats.get("server_check_failures") or {})
        rounds = [int(task.stats.get("review_rounds", 0)) for task in tasks if task.stats.get("review_rounds")]
        lines.append(f"The last {len(tasks)} merged tasks of the team: " + (", ".join(
            f"{name} failed {count}×" for name, count in failures.most_common(5)) or "no failed checks"))
        if on_server:
            lines.append("Of the team, failed on GitHub after they passed on a computer: " + ", ".join(
                f"{name} {count}×" for name, count in on_server.most_common(5)))
        if rounds:
            lines.append(f"Plan reviews: {sum(rounds) / len(rounds):.1f} rounds on average")
        lines += team_approvals(tasks)
        lines += workflow(found)
        by_version = versions(found)
        if by_version:
            lines.append(by_version)
        lines += usage.retro(tasks)                   # which step costs most, and what a CHANGES of a review costs
    return lines or ["Nothing repeats yet."]


FEW = 3                        # tasks of one kind and one version before their median means something


def _minutes(task: Task, merged_at: str) -> float | None:
    """The minutes from the first approval of the person to the merge, or None when one of the two is not known."""
    try:
        merged = datetime.fromisoformat(merged_at.replace("Z", "+00:00")).timestamp()
        return (merged - float(task.stats["approved_first"])) / 60
    except (KeyError, TypeError, ValueError):
        return None


def versions(found: list[tuple[Task, str]]) -> str:
    """One line: from the first approval to the merge, for each kind of task and each Akasha that landed it, so that
    a version that made the tasks slower shows. `found`: the merged tasks, each with the time of its merge as GitHub
    tells it. A task counts in a group only when one Akasha started and landed it as the kind that it has now, and
    its first approval is known: the others are counted apart, so that no group mixes two rules. "" when no task
    names a version."""
    groups: dict[tuple[str, str], list[float]] = {}
    apart: Counter[str] = Counter()
    for task, merged_at in found:
        ran = task.stats.get("akasha") if isinstance(task.stats.get("akasha"), dict) else {}
        took = _minutes(task, merged_at)
        if not ran.get("landed"):
            apart["without a version"] += 1
        elif ran.get("started") != ran["landed"]:
            apart["that changed the version"] += 1
        elif ran.get("as") != task.kind:
            apart[f"that started as {ran.get('as') or 'another kind'}"] += 1
        elif took is None or took < 0:
            apart["without the time of the first approval"] += 1
        else:
            groups.setdefault((task.kind, str(ran["landed"])), []).append(took)
    if not groups and not any(name != "without a version" for name in apart):
        return ""
    parts = [f"{kind} {version} " + (f"{statistics.median(times):.0f} min ({len(times)})" if len(times) >= FEW
                                     else f"({len(times)}, too few for a median)")
             for (kind, version), times in sorted(groups.items())]
    rest = ", ".join(f"{count} {name}" for name, count in sorted(apart.items()))
    return ("From the first approval to the merge, by the Akasha that landed the task: "
            + " · ".join(parts + ([f"not counted: {rest}"] if rest else [])))
