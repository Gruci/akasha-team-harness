"""Rank literal clues in reviewed rules. Search order never establishes applicability."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from akasha import codemap
from akasha.checks import matches

if TYPE_CHECKING:
    from akasha.knowledge import ConceptRecord


def normalized(text: str) -> str:
    return "".join(text.casefold().split())


class Query:
    def __init__(self, title, scope=(), hints=()):
        self.title = title.casefold()
        self.offsets = [i for i, ch in enumerate(self.title) if not ch.isspace()]
        self.compact = normalized(title)
        self.scope = scope
        self.hints = set(hints)
        self.words = set(codemap.query_words(title)) | codemap.korean_stems(title)

    def contains(self, text):
        word = normalized(text)
        if not word or word not in self.compact:
            return False
        # A short Latin selector like "paid" must not match "unpaid". Korean nouns
        # can be followed directly by a particle. Preserve punctuation in identifiers.
        if word[-1].isascii() and word[-1].isalnum():
            start = self.compact.find(word)
            while start >= 0:
                left = self.offsets[start]
                right = self.offsets[start + len(word) - 1] + 1
                prefix = left and word[0].isascii() and word[0].isalnum() and re.match("[a-z0-9_]", self.title[left - 1])
                suffix = self.title[right:right + 2]
                # A non-Latin field name must not allow a partial number or a decimal prefix.
                if not prefix and not re.match("[a-z0-9_]", suffix) and not (
                        word[-1].isdigit() and re.match(r"[.,]\d", suffix)):
                    return True
                start = self.compact.find(word, start + 1)
            return False
        return True

    def link_score(self, link):
        score = 0
        for field in ("use", "implementation", "test"):
            ref = link[field]
            path = ref.partition("::")[0]
            if self.contains(ref):
                return 3
            if self.contains(path) or any(matches(path, p) for p in self.scope):
                score = 2
            elif path in self.hints:
                score = max(score, 1)
        return score

    def clues(self, selector):
        if isinstance(selector, str):
            return int(self.contains(selector)), {selector}
        literal, values = 0, set()
        for key, value in selector.items():
            if isinstance(value, str) and len(normalized(value)) > 1 and not value.isdecimal():
                values.add(value)
                literal += self.contains(value)
            elif type(value) in (bool, int, str):
                # A date, unrelated amount or boolean elsewhere in the request is not a selector.
                literal += any(self.contains(f"{key}{sep}{value}") for sep in ("=", ":"))
        return literal, values


@dataclass
class Candidate:
    record: ConceptRecord
    rule: dict
    link: dict
    score: tuple

    @property
    def dated(self):
        return "valid_from" in self.rule or "valid_to" in self.rule

    def line(self, label="candidate", *, brief=False):
        rec, rule, link = self.record, self.rule, self.link
        key = rule["id"]
        when = rule["when"]
        condition = json.dumps(when, ensure_ascii=False, sort_keys=True) if isinstance(when, dict) else when
        if self.dated:
            # The date of a request does not establish the date of the business event.
            dates = (f"check {rule['basis']} in {rule['timezone']} "
                     f"({rule.get('valid_from', '?')} to {rule.get('valid_to', '?')})")
            line = f"knowledge date required — {key} · {rec.data['scope']} · {condition} · {dates} · {rec.path}"
            return line if len(line) <= 680 else f"knowledge date required — check the period for {key} · {rec.path}"
        excluded = " · excludes " + ", ".join(rule["excludes"]) if rule["excludes"] else ""
        result = f"{condition} → {rule['then']}{excluded}"
        if brief:
            line = f"knowledge {label} — {key} · {result} · {link['test']}"
        else:
            identity = rec.data["id"]
            name = key if key == identity else f"{identity} / {key}"
            unit = " · " + rec.data["unit"] if rec.data.get("unit") else ""
            line = (f"knowledge {label} — {name} · {rec.data['scope']} · {rec.meaning}{unit} · {result} · "
                    f"{link['use']} · {link['implementation']} · {link['test']} · {rec.path}")
        if len(line) > 680 and not brief:
            line = (f"knowledge {label} — {key} · {rec.data['scope']}{unit} · {result} · "
                    f"{link['implementation']} · {link['test']} · {rec.path}")
        if len(line) > 680:
            return f"knowledge {label} — read the full condition and exceptions for {key} · {rec.path}"
        return line


def ranked(record, query):
    """Group links once, then score each eligible rule independently of JSON order."""
    data = record.data
    direct = any(query.contains(word) for word in record.words)
    scoped = query.contains(data["scope"])
    links = defaultdict(list)
    for link in data["evidence"]:
        links[link["rule"]].append(link)
    superseded = {rule.get("replaces") for rule in data["rules"]}
    found = []
    related = direct
    for rule in data["rules"]:
        key = rule["id"]
        if key in superseded or any(query.contains(x) for x in rule["excludes"]):
            continue
        link = min(links[key], key=lambda v: (-query.link_score(v), v["use"], v["implementation"], v["test"]))
        path = query.link_score(link)
        literal, values = query.clues(rule["when"])
        identifier = 2 if query.title.strip() == key else int(key != data["id"] and query.contains(key))
        words = {w for v in values for w in codemap.query_words(v) if len(w) > 1}
        partial = len(query.words & words)
        example = max(query.clues(case["input"])[0] for case in rule["examples"])
        related = related or path or literal or identifier or example
        specificity = max((len(normalized(v)) for v in values if query.contains(v)), default=0)
        score = (identifier, literal, specificity, path, direct, scoped, partial, example, query.contains(rule["then"]))
        found.append(Candidate(record, rule, link, score))
    return found if related else []


def _different(first, other):
    if other.record.path != first.record.path or other.dated or first.dated:
        return False
    a, b = first.rule, other.rule
    if normalized(a["then"]) != normalized(b["then"]):
        return True
    return ({json.dumps(v["expected"], sort_keys=True) for v in a["examples"]} !=
            {json.dumps(v["expected"], sort_keys=True) for v in b["examples"]})


def summary(items):
    """Keep one best lead and one meaningful comparison. Refer back to the remaining records."""
    if not items:
        return []
    items.sort(key=lambda c: (c.rule["id"], c.record.path))
    items.sort(key=lambda c: c.score, reverse=True)
    first = items[0]
    lines = []
    condition = first.rule["when"]
    required = len(condition) if isinstance(condition, dict) else 1
    if first.score[1] < required or (len(items) > 1 and first.score[:3] == items[1].score[:3]):
        lines.append("Condition unclear · check the actual data, screen and tests. Never choose by search order.")
    elif len(items) > 1:
        lines.append("Compare conditions, dates and counterexamples before applying a rule.")
    lines.append(first.line())
    others = items[1:]
    if others:
        # Do not hide a competing scope or period behind minor variations of the leading case.
        other = next((c for c in others if c.score == first.score and
                      (c.record.path != first.record.path or c.dated)), None)
        if other is None:
            other = next((c for c in others if _different(first, c)), None)
        if other is not None:
            label = "counterexample" if _different(first, other) else "alternative"
            lines.append(other.line(label, brief=first.record.path == other.record.path))
            others.remove(other)
    if others:
        paths = {c.record.path for c in others}
        locations = ", ".join(sorted(paths)[:2])
        more = f" and {len(paths) - 2} more files" if len(paths) > 2 else ""
        noun = "condition" if len(others) == 1 else "conditions"
        lines.append(f"{len(others)} other {noun} · {locations}{more} · use akasha find <condition or rule ID>")
    return lines
