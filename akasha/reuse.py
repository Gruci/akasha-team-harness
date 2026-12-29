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


def _definitions(found: codemap.Map, *, working=False) -> list[definitions.Definition]:
    if not found.team.definitions_on:
        return []
    from akasha import knowledge
    from akasha.knowledge_format import regular
    try:
        base = found.commit or ("" if working else knowledge._default(found.tree))
        if base:
            return definitions.parse(definitions.at(found.tree, base) or "")
        path = definitions.place(found.tree)
        if regular(found.tree, path.relative_to(found.tree).as_posix()):
            return definitions.parse(path.read_text(encoding="utf-8"))
    except (OSError, RuntimeError, ValueError):
        pass
    return []


def definition_matches(found: codemap.Map, scope: list[str], title: str, search: bool = False,
                       *, working: bool = False) -> tuple[list[definitions.Definition], list[definitions.Definition]]:
    """Keep direct matches separate so a shared noun never sets the scope or takes a code suggestion at start."""
    items = _definitions(found, working=working)
    selected = definitions.touching(items, scope, title, matches)
    # Normalize only the search view. The recorded spelling and the checks' scope stay intact.
    from akasha.knowledge_search import Query
    query = Query(title)
    selected += [item for item in items if item not in selected and any(query.contains(w) for w in item.words)]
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


def _test_hits(found: codemap.Map, title: str):
    """Test wording can identify the requested output even when a different feature matches the noun."""
    wanted = {w for w in codemap.query_words(title) if len(w) > 1} | codemap.korean_stems(title)
    hits = []
    for path, (cases, imports) in found.cases.items():
        if not cases:
            continue
        for case in cases:
            words = set(codemap.query_words(" ".join([path, case.name, case.summary, *case.rules])))
            words |= codemap.korean_stems(case.summary)
            score = len(wanted & words)
            if score:
                hits.append((-score, path, case.line, case.name, sorted(imports)))
    return sorted(hits)


def _fallback(found: codemap.Map, title: str) -> str:
    """Short structural hints. Never infer a business translation or policy from an endpoint."""
    terms = {w for w in codemap.query_words(title) if len(w) > 1} | codemap.korean_stems(title)
    options = []
    for path, file in found.files.items():
        if file.routes or file.addresses or file.symbols or file.unread:
            labels = [r[1] for r in file.routes] + file.addresses
            tag = path + (" " + labels[0] if labels else "")
            score = sum(1 for t in terms if t in tag.lower())
            options.append((-score, not labels, not any(path.endswith(p) for p in ("api.py", "index.ts")), tag))
    line = "map — Source not confirmed · try akasha find <screen or test name>"
    for *_, option in sorted(options):
        if len(line) + len(option) + 3 <= 300:
            line += " · " + option
    return line


def collect_evidence(found: codemap.Map, title: str, scope: list[str], items: list[definitions.Definition]):
    from akasha.context import ContextItem
    result = []
    choices = list(_choices(found, title, scope, items))
    tests = _test_hits(found, title)
    if tests:
        _, path, line, case, imports = tests[0]
        result.append(ContextItem("test", f"test wording · {path}:{line} · {case}", 1, path))
        for target in imports[:2]:
            if target in found.files and not any(p == target for _, p, _ in choices[:2]):
                result.append(ContextItem("candidate", f"test imports · {target} · verify the call", 1, target))
    registered = {definitions.split(t)[0] for item in items for t in item.tests}
    reverse = {}
    filenames = {}
    for test, (_, imports) in found.cases.items():
        for subject in imports:
            reverse.setdefault(subject, []).append(test)
        if name := test_subject(test):
            filenames.setdefault(name, []).append(test)
    seen = set()
    linked = False
    for label, path, symbol in choices:
        if path in seen:
            continue
        seen.add(path)
        text = f"{label} — {codemap.line_of(path, symbol)}"
        if len(text) > 260:
            text = f"{label} — {path}:{symbol.line} {symbol.name} · inspect source"
        result.append(ContextItem("candidate", text, 1, path, group=path))
        evidence = sorted(registered) if label == "registered" else []
        kind = "definition"
        if not evidence:
            evidence, kind = reverse.get(path, []), "import"
        if not evidence:
            evidence, kind = filenames.get(posixpath.splitext(posixpath.basename(path))[0], []), "filename only"
        if evidence:
            linked = True
            result.append(ContextItem("test", f"  tests ({kind}) · " + ", ".join(evidence[:2]), 2, path, group=path))
        if found.files[path].unread:
            result.append(ContextItem("partial", f"partial map · {path} · {found.files[path].unread}", 1))
        edges = found.graph.dependencies
        targets = sorted(edges.get(path, ()))
        if targets:
            refs = targets[:3]
            for target in targets[:2]:
                entry = found.files.get(target)
                if entry and (entry.exports or posixpath.basename(target) in ('api.py', '__init__.py')):
                    refs += sorted(edges.get(target, ()))[:2]
            result.append(ContextItem("entry", f"  imports · {path} → " + ", ".join(dict.fromkeys(refs)), 2,
                                      path, group=path))
        if len(seen) == 3:
            break
    if len(seen) > 1:
        result.append(ContextItem("ambiguity", "Compare the callers and counterexamples before choosing a match.", 2))
    if not seen or not linked or len(seen) > 1 or tests and not set(tests[0][-1]).intersection(seen):
        result.append(ContextItem("fallback", _fallback(found, title), 4))
    return result


def search(found: codemap.Map, words: list[str]) -> list[str]:
    title = " ".join(words)
    items = related(found, [], title, search=True)
    result = definition_lines(items)
    from akasha import knowledge
    test_hits = _test_hits(found, title)
    if any(knowledge.is_path(p) for p in found.listed):
        hints = [p for p, _ in found.find(words)[:3]] + [hit[1] for hit in test_hits[:3]]
        result += knowledge.lookup(found, title, [], hints=hints)
    # Explicit find also inspects local work. Keep unmerged definitions out of the shared result.
    drafts = []
    if found.team.definitions_on and not found.commit:
        local, tentative = definition_matches(found, [], title, search=True, working=True)
        drafts = [item for item in local + tentative if item not in items]
        result += [f"working definition only — {definitions.line_of(item)}" for item in drafts]
    result += suggestions(found, title, [], items, codemap.FOUND)
    if drafts:
        result += ["working copy · " + hint for hint in suggestions(found, "", [], drafts, codemap.FOUND)]
    for _, path, line, case, imports in test_hits[:5]:
        result.append(f"test wording · {path}:{line} {case}" + (" · imports " + ", ".join(imports[:3]) if imports else ""))
    return result or [f"no public name fits {title}"]
