"""Small, read-only views of the same map, boundaries, rules and definitions used by checks."""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterable

from akasha import boundaries, codemap, core, definitions, lines
from akasha.checks import matches

BUDGET = 2000
START_CANDIDATES = 2
MORE = "… more in akasha map <folder>, akasha map --definitions and akasha find <words>"
TEST_NAME = re.compile(r"^(?:test_(.+)\.py|(.+)_test\.(?:py|go)|(.+)\.(?:test|spec)\.[cm]?[jt]sx?|(.+)Test\.(?:kt|java))$")


def test_subject(path: str) -> str:
    hit = TEST_NAME.fullmatch(posixpath.basename(path))
    return next((name for name in hit.groups() if name), "") if hit else ""


def limited(items: Iterable[str], limit: int = BUDGET) -> list[str]:
    result, used = [], 0
    for item in items:
        item = " ".join(item.splitlines())
        if used + len(item) + 1 + len(MORE) > limit:
            room = limit - used - len(MORE) - 2
            if room >= 80:
                result.append(item[:room] + "…")
            return [*result, MORE]
        result.append(item)
        used += len(item) + 1
    return result


def guidance(found: codemap.Map, files: list[str]) -> list[str]:
    team = found.team
    rules = dict.fromkeys(rule for path in files for rule in lines.held(team, path))
    result = [f"rule — {rule.name} · {rule.say}" for rule in rules]
    for rule in team.boundaries:
        if rule.public and any(matches(path, pattern) for pattern in rule.private for path in files):
            result.append("public entry — " + ", ".join(rule.public))
        if rule.forbidden and any(matches(path, pattern) for pattern in rule.sources for path in files):
            result.append("avoid imports — " + ", ".join(rule.forbidden))
    return result


def definition_matches(found: codemap.Map, scope: list[str], title: str, search: bool = False
                       ) -> tuple[list[definitions.Definition], list[definitions.Definition]]:
    """Keep direct matches separate so a shared noun never sets the scope or takes a code suggestion at start."""
    if not found.team.definitions_on:
        return [], []
    try:
        items = definitions.parse(definitions.place(found.tree).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], []
    selected = definitions.touching(items, scope, title, matches)
    if search:
        words = title.casefold().split()
        for item in items:
            linked = " ".join((item.key, *item.words, item.meaning, *item.entry, *item.implementation, *item.tests))
            if item not in selected and any(word in linked.casefold() for word in words):
                selected.append(item)
    # A mixed-language request can contain only a fragment of a label, with a Korean particle.
    # Suggest matches without changing which definitions the checks consider touched.
    terms = set(re.findall(r"[가-힣]{2,}", title)) | codemap.korean_stems(title)
    candidates = []
    if terms and (search or not selected):
        for item in items:
            if item not in selected and any(terms.intersection(re.findall(r"[가-힣]{2,}", word))
                                            for word in item.words):
                candidates.append(item)
                if not search and len(candidates) == START_CANDIDATES:
                    break
    return selected, candidates


def related(found: codemap.Map, scope: list[str], title: str, search: bool = False) -> list[definitions.Definition]:
    selected, candidates = definition_matches(found, scope, title, search)
    return selected + candidates


def definition_lines(items: list[definitions.Definition], *, tentative: bool = False) -> list[str]:
    result = []
    if tentative or len(items) > 1:
        result.append("Possible meanings — compare the source screen, period and tests before choosing. "
                      "Search order does not decide which rule applies." +
                      (" Use akasha find <words> for more." if tentative else ""))
    return result + [f"definition — {definitions.line_of(item)}" for item in items]


def _choices(found: codemap.Map, title: str, scope: list[str], items: list[definitions.Definition]):
    """Exact links outrank text matches. Prefer the declared entry over the implementation."""
    seen = set()
    for item in items:
        for ref in item.entry + item.implementation:
            path, name = definitions.split(ref)
            if path in found.files:
                for symbol in found.files[path].symbols:
                    if (not name or symbol.name == name) and (path, symbol.line) not in seen:
                        seen.add((path, symbol.line))
                        yield "registered", path, symbol
    hits = found.find(title.split(), tuple(scope)) if title else []
    local = [path for path in found.files if any(matches(path, pattern) for pattern in scope)]
    for path, symbol in sorted(hits, key=lambda hit: hit[0] not in local):
        if (path, symbol.line) not in seen:
            seen.add((path, symbol.line))
            yield "match", path, symbol
    for path in local:
        for symbol in found.files[path].symbols:
            if (path, symbol.line) not in seen:
                yield "nearby", path, symbol


def _usage(found: codemap.Map, path: str, symbol: codemap.Symbol, sources: list[str], tests: dict) -> list[str]:
    users = sorted(found.graph.users.get(path, ()))
    team = found.team
    out = []
    public = [pattern for rule in team.boundaries for pattern in rule.public]
    entries = [user for user in users if user in found.files and any(matches(user, pat) for pat in public)
               and symbol.name in found.files[user].exports]
    if entries:
        out.append("  public export · " + ", ".join(entries[:2]))
    for source in sources:
        blocked = next((reason for rule in team.boundaries
                        if (reason := boundaries.crossing(team, rule, source, path))), "")
        if blocked:
            out.append("  import rule · " + blocked)
            break
    if users:
        areas = {found.area(user) for user in users} - {found.area(path)}
        reach = f"{len(users)} file{'s' if len(users) != 1 else ''}, {len(areas)} other area{'s' if len(areas) != 1 else ''}"
        out.append(f"  file imports · {reach} · " + ", ".join(users[:3]))
        reference = re.compile(rf"(?<![\w$]){re.escape(symbol.name)}\s*\(")
        for user in users[:10]:
            source = found.tree / user
            try:
                if source.is_symlink() or source.stat().st_size > core.BIGGEST:
                    continue
                text = source.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if hit := reference.search(text):
                out.append(f"  possible call · {user}:{text.count(chr(10), 0, hit.start()) + 1}")
                break
    if candidates := tests.get(posixpath.splitext(posixpath.basename(path))[0]):
        out.append("  possible tests by filename · " + ", ".join(candidates[:3]))
    if found.files[path].unread:
        out.append("  partial map · " + found.files[path].unread)
    return out


def suggestions(found: codemap.Map, title: str, scope: list[str], items: list[definitions.Definition],
                count: int = 3) -> list[str]:
    tests: dict[str, list[str]] = {}
    registered = {definitions.split(test)[0] for item in items for test in item.tests}
    for path in found.listed:
        if path not in registered and (subject := test_subject(path)):
            tests.setdefault(subject, []).append(path)
    sources = [path for path in scope if "*" not in path]
    out, shown = [], set()
    for index, (label, path, symbol) in enumerate(_choices(found, title, scope, items)):
        if index >= count:
            break
        out.append(f"{label} — {codemap.line_of(path, symbol)}")
        if path not in shown:
            out.extend(_usage(found, path, symbol, sources, tests))
            shown.add(path)
    return out


def search(found: codemap.Map, words: list[str]) -> list[str]:
    title = " ".join(words)
    items = related(found, [], title, search=True)
    result = definition_lines(items)
    result += suggestions(found, title, [], items, codemap.FOUND)
    return result or [f"no public name fits {title}"]
