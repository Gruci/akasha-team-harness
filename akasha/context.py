"""Assemble one bounded context. A line is an indivisible fact, including numbers and negations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

LIMIT = 2_000


@dataclass(frozen=True)
class ContextItem:
    kind: str
    text: str
    priority: int = 4
    source_ref: str = ""
    required: bool = False
    group: str = ""


def render(items: Iterable[ContextItem | str], *, limit: int = LIMIT) -> list[str]:
    ordered = [v if isinstance(v, ContextItem) else ContextItem("guide", v) for v in items]
    lines, seen, missing = [], set(), []
    used = 0
    # Reserve a short omission notice. Unused space is shared by all the other kinds.
    for item in sorted(ordered, key=lambda v: (not v.required, v.priority)):
        line = " ".join(item.text.splitlines())
        if not line or line in seen:
            continue
        seen.add(line)
        if item.required and used + len(line) + 1 > 440:
            line = f"Required policy · read {item.source_ref or 'akasha.toml'} before proceeding"
            if line in lines:
                continue
        if used + len(line) + 1 > limit - 86:
            missing.append(item)
            continue
        lines.append(line)
        used += len(line) + 1
    if missing:
        notice = f"{len(missing)} omitted · use akasha find <words> or akasha map <folder>"
        if any(v.required for v in missing):
            notice = "Required policy omitted · inspect akasha.toml and its guides before proceeding"
        if used + len(notice) <= limit:
            lines.append(notice)
    return lines


def handoff(notes: list[str]) -> list[ContextItem]:
    # notes.handoff already bounds the checked fields to 600 characters. Reserve them
    # after mandatory policy and before optional matches, even in a large catalog.
    return [ContextItem("handoff", note, 0) for note in notes]
