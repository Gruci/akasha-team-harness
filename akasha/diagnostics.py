"""Select failure evidence from a command's combined stdout and stderr for a short handoff."""

from __future__ import annotations

import re

from akasha import secrets

LIMIT = 3000
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_PASS = re.compile(r"^(?:[✓✔√]|\[?pass(?:ed)?\b|ok\b|[.FsEx]+$)|\.\.\. ok$|\bPASSED\s+\[.*\]$",
                   re.IGNORECASE)
_TOTAL = re.compile(r"^(?:(?:test(?: files| suites)?s?|errors?|ran)\s*:?\s*\d+\b|FAILED \()"
                    r"|\b\d+ (?:failed|errors?|failures?|problems?)\b", re.IGNORECASE)
_PROBLEM = re.compile(
    r"\b(?:fail(?:ed|ures?)?|errors?|\w+(?:Error|Exception)|exception|unhandled|uncaught|panic|fatal|"
    r"timeout|timed out|traceback|expected|received|caused by)\b"
    r"|^(?:[×✗✕●]|E\s+|_{2,} .+ _{2,})|오류|실패|예외", re.IGNORECASE)
_LOCATION = re.compile(r'\S:\d+\b|File "[^"]+", line \d+|\.\w+\(\d+,\d+\)')
_CREDENTIAL = re.compile(r'''(\b(?:password|token|api[_-]?key|secret)\s*[=:]\s*)(?:"[^"]*"|'[^']*'|\S+)''',
                         re.IGNORECASE)


def _clean(line: str) -> str:
    for pattern in secrets.PATTERNS.values():
        line = pattern.sub("[redacted]", line)
    return _CREDENTIAL.sub(r"\1[redacted]", line)


def compact(detail: str, size: int) -> str:
    """Preserve a check's own explanation or an already selected excerpt when it fits."""
    cleaned = _clean(detail)
    return cleaned if len(cleaned) <= size else excerpt(cleaned, size)


def excerpt(text: str, size: int = LIMIT) -> str:
    """Prefer failure names, exceptions, locations and totals over passing tests or repeated frames.

    Select by priority but print in the original order so each message stays with its test.
    Unrecognized tools still get to explain their exit in plain text.
    """
    rows = []
    identified = False
    context = frames = 0
    for raw in _ANSI.sub("", text).splitlines():
        line = raw.strip()
        if not line:
            continue
        if _PASS.search(line):
            context = 0
            continue
        if _TOTAL.search(line):
            priority = 0
        elif _PROBLEM.search(line):
            priority = 0
            identified = True
            context, frames = 2, 0
        elif _LOCATION.search(line):
            identified = True
            priority = 1
            if line.startswith(("at ", 'File "', "❯ ")):
                # A long stack can hide the next error. Keep the first two frames and the innermost
                # Python frame or last JS caller. Independent file diagnostics stay separate.
                frames += 1
                if frames > 2:
                    priority = 3
                    if rows and rows[-1][0] == 3:
                        rows.pop()
        elif context or line.startswith(("- ", "+ ", "> ")):
            priority = 2
            context = max(0, context - 1)
        else:
            priority = 4
        rows.append((priority, line))

    if identified:
        evidence = [row for row in rows if row[0] < 4]
    else:
        # A tool with no recognizable markers often reports the reason for its exit last.
        unique = dict.fromkeys(rows)
        evidence = [(0 if p == 0 else len(unique) - i, line) for i, (p, line) in enumerate(unique)]
    return _fit(evidence, size)


def _fit(evidence: list[tuple[int, str]], size: int) -> str:
    if size <= 0:
        return ""
    if sum(len(line) + 1 for _, line in evidence) <= size + 1:
        cleaned = "\n".join(_clean(line) for _, line in evidence)
        if len(cleaned) <= size:
            return cleaned

    remaining = size - 1
    selected = {}
    for index, (_, line) in sorted(enumerate(evidence), key=lambda item: item[1][0]):
        if remaining < 2:
            break
        line = _clean(line)
        if len(line) > size // 3:
            # A reporter may write progress and an error on the same long line.
            problem = _PROBLEM.search(line)
            start = max(0, problem.start() - 40) if problem else 0
            line = line[start:start + max(0, size // 3 - 1)] + "…"
        if len(line) + 1 <= remaining:
            selected[index] = line
            remaining -= len(line) + 1
    return "\n".join([*(selected[i] for i in sorted(selected)), "…"])
