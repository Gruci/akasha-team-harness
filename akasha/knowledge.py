"""One read model for official definitions and reviewed, portable business records."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from akasha import case_index, codemap, config, core, definitions, proof, repo
from akasha.knowledge_format import (
    ROOT,
    SCHEMA,
    decode,
    is_path,
    matches_schema,
    protected,
    regular,
    safe_path,
    same,
    schema_text,
)

__all__ = ["CHECK", "ConceptRecord", "affected", "export", "lookup", "protected", "schema_text", "validate_change"]
CHECK = "akasha.knowledge"  # The dot cannot occur in a user-defined check (knowledge is already legal).
RECORD = re.compile(r"team-knowledge/(?:[^/.][^/]*/)+[^/.][^/]*\.json$")


@dataclass(frozen=True)
class ConceptRecord:
    path: str
    data: dict
    official: definitions.Definition | None = None

    @property
    def meaning(self):
        return self.official.meaning if self.official else self.data.get("meaning", "")

    @property
    def words(self):
        return (self.data["id"], self.data["label"], *self.data["aliases"],
                *(self.official.words if self.official else ()))

    @property
    def paths(self):
        return {link[k].partition("::")[0] for link in self.data.get("evidence", [])
                for k in ("test", "use", "implementation")}


def _catalog(files: dict[str, str], team: config.Team, official: list[definitions.Definition]) -> dict[str, ConceptRecord]:
    if not files:
        return {}
    if SCHEMA not in files or not matches_schema(files[SCHEMA]):
        raise ValueError(f"include the unmodified {SCHEMA} from 'akasha map --knowledge --schema'")
    result, owners, rules = {}, {}, {}
    for path, text in sorted(files.items()):
        if path == SCHEMA:
            continue
        if not RECORD.fullmatch(path) or not safe_path(path, team):
            raise ValueError(f"unexpected file in {ROOT}: {path}")
        try:
            data = decode(text, team)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from None
        key = data["id"]
        if key in result:
            raise ValueError(f"duplicate knowledge ID {key}")
        for rule in data["rules"]:
            name = rule["id"]
            if name in rules:
                raise ValueError(f"{path}: rule {name} is already linked to {rules[name]}")
            rules[name] = key
        contract = next((item for item in official if item.key == data.get("definition_ref")), None)
        subjects = {item["implementation"] for item in data["evidence"]}
        for item in official:
            if item != contract and (key == item.key or subjects.intersection(item.implementation)):
                raise ValueError(f"{path}: use definition_ref for official definition {item.key}")
        if contract:
            if not subjects.intersection(contract.implementation):
                raise ValueError(f"{path}: link the implementation of {contract.key}")
            if contract.key in owners:
                raise ValueError(f"{contract.key} already has a record in {owners[contract.key]}")
            owners[contract.key] = path
        result[key] = ConceptRecord(path, data, contract)
    return result


def _blobs(tree: Path, commit: str, paths: list[str]) -> dict[str, str]:
    """Read regular blobs by identity. Inspect the Git mode before opening anything."""
    blobs = {}
    for group in repo.batches(paths):
        for entry in repo.names(tree, "--literal-pathspecs", "ls-tree", "-r", commit, "--", *group):
            meta, path = entry.split("\t", 1)
            mode, kind, blob = meta.split()
            if mode not in ("100644", "100755") or kind != "blob":
                raise ValueError(f"{path} is a link or a non-regular object")
            blobs[path] = blob
    result = codemap._blob_texts(tree, blobs) if blobs else {}
    if set(result) != set(blobs) or any("\ufffd" in text for text in result.values()):
        raise ValueError("unreadable or oversized record or reference")
    return result


def _definitions(team, texts):
    if not team.definitions_on:
        return []
    config_path = next((p for p in config.PLACES if p in texts), config.PLACES[0])
    path = Path(config_path).with_name(definitions.FILE).as_posix()
    return definitions.parse(texts.get(path, ""))


def _pinned(tree: Path, commit: str, team: config.Team | None = None):
    held = _blobs(tree, commit, [ROOT, *config.PLACES, definitions.FILE, ".github/" + definitions.FILE])
    if team is None:
        team = config.parse(next((held[p] for p in config.PLACES if p in held), ""))
    records = _catalog({p: v for p, v in held.items() if is_path(p)}, team, _definitions(team, held))
    return records


def _working(tree, team):
    listed = repo.names(tree, "ls-files", "--cached", "--others", "--exclude-standard", "--", ROOT)
    files = {}
    for path in listed:
        if not safe_path(path, team):
            raise ValueError(f"unsafe record path: {path}")
        file = tree / path
        # A deleted file is still in the index until staged. Never treat a link as absent.
        if not file.exists() and not file.is_symlink() and file.resolve() == tree.resolve() / path:
            continue
        if not regular(tree, path) or file.stat().st_size > 1_000_000:
            raise ValueError(f"{path}: missing, oversized or linked record")
        files[path] = file.read_text(encoding="utf-8")
    official = []
    if team.definitions_on:
        path = definitions.place(tree)
        if regular(tree, path.relative_to(tree).as_posix()):
            official = definitions.parse(path.read_text(encoding="utf-8"))
    return _catalog(files, team, official)


class _References:
    """Parse each file once per snapshot. Never reuse a working file's facts across checks."""

    def __init__(self, read):
        self.read = read
        self.tests = {}
        self.symbols = {}

    def cases(self, path, text):
        if path not in self.tests:
            by_name = defaultdict(list)
            for case in case_index.declarations(path, text):
                by_name[case.name].append(case)
            self.tests[path] = by_name
        return self.tests[path]

    def names(self, path, text):
        if path not in self.symbols:
            self.symbols[path] = {s.name for s in codemap.read_file(path, text).symbols}
        return self.symbols[path]


def _broken(record: ConceptRecord, read) -> list[str]:
    refs = read if isinstance(read, _References) else _References(read)
    data = record.data
    problems = []
    if "definition_ref" in data and not record.official:
        problems.append("official definition is disabled or missing")
    for link in data["evidence"]:
        for kind in ("implementation", "use", "test"):
            ref = link[kind]
            path, name = definitions.split(ref)
            text = refs.read(path)
            if text is None:
                problems.append(f"missing {path}")
            elif kind == "test":
                cases = refs.cases(path, text).get(name, ())
                if not proof.is_test(path) or len(cases) != 1 or link["rule"] not in cases[0].rules:
                    problems.append(f"need a unique {ref} with an adjacent akasha: rule={link['rule']} comment")
            elif proof.is_test(path) or not path.endswith(core.READ) or name not in refs.names(path, text):
                problems.append(f"missing public symbol {ref}")
    return list(dict.fromkeys(problems))


def _reader(tree):
    contents = {}

    def read(path):
        if path not in contents:
            file = tree / path
            contents[path] = file.read_text(encoding="utf-8") if regular(tree, path) and file.stat().st_size <= 1_000_000 \
                else None
        return contents[path]
    return read


def _default(tree, verify=False):
    if verify:
        head = repo.git(tree, "ls-remote", "--symref", "origin", "HEAD", timeout=20)
        lines = head.stdout.splitlines()
        if head.returncode or len(lines) != 2 or not lines[0].startswith("ref: refs/heads/"):
            raise ValueError("cannot verify the default branch of origin")
        commit = lines[1].split()[0]
        if not re.fullmatch(r"[a-f0-9]{40,64}", commit):
            raise ValueError("unknown default commit")
        return commit
    ref = "refs/remotes/origin/" + repo.default_branch(tree)
    return repo.git(tree, "rev-parse", "--verify", "-q", ref + "^{commit}").stdout.strip()


def export(root: Path, commit: str = "") -> dict:
    """The caller can pin a trusted default commit. The CLI always verifies origin's current HEAD."""
    commit = commit or _default(root, verify=True)
    if not re.fullmatch(r"[a-f0-9]{40,64}", commit):
        raise ValueError("a fixed commit is required")
    records = _pinned(root, commit)
    references = _References(_blobs(root, commit, sorted({p for rec in records.values() for p in rec.paths})).get)
    output = []
    for key, rec in sorted(records.items()):
        problems = _broken(rec, references)
        row = {**rec.data, "verification": "unverified" if problems else "references-present"}
        if rec.official:
            row["meaning"] = rec.meaning
        if problems:
            row["problems"] = problems
        output.append(row)
    return {"schema_version": 1, "source": {"commit": commit, "scope": ROOT,
            "verification": "static references only; historical test execution unknown"}, "records": output}


def lookup(found: codemap.Map, title: str, scope: list[str], *, task=False, hints=()) -> list[str]:
    """Only merged records with current references can supply a rule. Hints are search-only."""
    from akasha import knowledge_search
    if not any(is_path(path) for path in found.listed):
        return []
    tree, team = found.tree, found.team
    try:
        base = found.commit or _default(tree)
        merged = _pinned(tree, base) if base else {}
        working = merged if found.commit else _working(tree, team)
    except (ValueError, RuntimeError, OSError, RecursionError) as error:
        return [f"knowledge unverified — {error}"]
    query = knowledge_search.Query(title, scope, hints)
    read = _reader(tree)
    candidates, notices = [], []
    sources = {}
    refs = _References(sources.get)
    changed = set()
    for key, rec in merged.items():
        matches = knowledge_search.ranked(rec, query)
        if not matches:
            continue
        if key not in working or not same(working[key].data, rec.data) or working[key].official != rec.official:
            notices.append(f"knowledge unverified — {key} differs from the default branch · {rec.path}")
            continue
        try:
            paths = rec.paths
            missing = paths - sources.keys()
            if missing:
                loaded = _blobs(tree, base, sorted(missing))
                if not found.commit:
                    changed.update(p for p, text in loaded.items() if read(p) != text.replace("\r\n", "\n"))
                sources.update(loaded)
                paths.update(loaded)
            if paths & changed or _broken(rec, refs):
                notices.append(f"knowledge unverified — check {rec.path} against its current references")
                continue
        except (ValueError, OSError, RuntimeError):
            notices.append(f"knowledge unverified — cannot read references for {rec.path}")
            continue
        candidates.extend(matches)
    if task:
        notices += [f"task draft only — {key} · {rec.path}" for key, rec in working.items()
                    if merged.get(key) != rec]
    if len(notices) > 3:
        notices[3:] = [f"{len(notices) - 3} other unverified records · inspect {ROOT}/"]
    return knowledge_search.summary(candidates) + notices


def touches(tree, base, team, files):
    if any(is_path(path) for path in files):
        return True
    return any(record.paths.intersection(files) for record in _pinned(tree, base, team).values())


@dataclass
class Impact:
    before: dict[str, ConceptRecord]
    after: dict[str, ConceptRecord]
    keys: set[str] = field(default_factory=set)
    paths: set[str] = field(default_factory=set)
    tests: set[str] = field(default_factory=set)
    retired: set[str] = field(default_factory=set)
    prior_uses: set[str] = field(default_factory=set)


def _links(record):
    return {(v["rule"], v["implementation"], v["use"], v["test"])
            for v in record.data["evidence"]} if record else set()


def _include(result, key, changed):
    old, new = result.before.get(key), result.after.get(key)
    edited = any(rec and rec.path in changed for rec in (old, new))
    if not edited and old and new and old.official == new.official and not old.paths.intersection(changed):
        return
    previous, current = _links(old), _links(new)
    links = previous | current
    # Do not feed derived paths back into this comparison. Sharing one broad test suite
    # does not make every record in the suite a change of this task.
    selected = {rule for rule, *refs in links if any(ref.partition("::")[0] in changed for ref in refs)}
    global_change = (not old or not new or old.official != new.official or any(
        not same(old.data.get(k), new.data.get(k)) for k in
        ("label", "scope", "meaning", "unit", "definition_ref")))
    if global_change:
        selected.update(link[0] for link in links)
    else:
        prior = {r["id"]: r for r in old.data["rules"]}
        now = {r["id"]: r for r in new.data["rules"]}
        selected.update(k for k in prior.keys() | now.keys() if not same(prior.get(k), now.get(k)))
        selected.update(link[0] for link in previous ^ current)
        # A replacement changes the reach of the rule it supersedes as well.
        for rules in (prior, now):
            selected.update(r["replaces"] for r in rules.values() if r["id"] in selected and "replaces" in r)
    if not selected and not edited:
        return
    result.keys.add(key)
    # Alias-only and formatting edits still have to prove the record's tests.
    whole = not selected or (old and new and old.data["aliases"] != new.data["aliases"])
    for link in links:
        rule, implementation, use, test = link
        if rule in selected:
            result.paths.update(ref.partition("::")[0] for ref in (implementation, use))
        elif not whole:
            continue
        result.paths.add(test.partition("::")[0])
        if link in current:
            result.tests.add(test)
        else:
            result.retired.add(test)
            result.prior_uses.add(use)


def affected(tree, base, team, files) -> Impact:
    """One before/after comparison for both only_when and the required passing cases."""
    changed = set(files)
    before = _pinned(tree, base, team)
    if not any(is_path(p) or p.endswith(definitions.FILE) for p in changed) and not any(
            record.paths & changed for record in before.values()):
        return Impact(before, before)
    result = Impact(before, _working(tree, team))
    for key in before.keys() | result.after.keys():
        _include(result, key, changed)
    result.retired.difference_update(result.tests)
    return result


def _policy(before, after, plan, admin):
    from akasha import consistency, knowledge_search
    rows = consistency.rows(plan or "")
    for key, old in before.items():
        current = after.get(key)
        if current and (same(old.data, current.data) or not protected(old.data, current.data)):
            continue
        if not admin:
            yield f"{key}: changing an existing outcome or scope needs an administrator. Run akasha help <task>."
        elif not any(kind == "change" and name == key and note for kind, name, note in rows):
            yield f"{key}: describe the effect on consumers in a Public changes row | change | {key} | ... |"
    owners = defaultdict(set)
    for key, record in after.items():
        for word in record.words:
            owners[knowledge_search.normalized(word)].add(key)
    for key, record in after.items():
        if record == before.get(key):
            continue
        shared = {k for w in record.words for k in owners[knowledge_search.normalized(w)]} - {key}
        for other_key in sorted(shared):
            other = after[other_key]
            if knowledge_search.normalized(record.data["scope"]) == knowledge_search.normalized(other.data["scope"]):
                yield f"{key}: duplicate name in the same scope as {other.data['id']}"
            elif not any(kind == "different" and name == key and note for kind, name, note in rows):
                yield f"{key}: distinguish the scope from {other.data['id']} in a Public changes row | different | {key} | ... |"


def _plan_errors(edited, plan):
    from akasha import steps
    declared = {p for step in steps.parse(plan or "") for p in step.files}
    if edited - declared:
        yield "name each knowledge path explicitly under - files: in plan.md"


def committed_problem(tree, start, end, author, changed, plan):
    """Verify the immutable merge with the base branch's admin list. The watch never re-runs product code."""
    edited = {p for p in changed if is_path(p)}
    if not edited:
        return ""
    try:
        team = config.parse(config.shown(tree, start) or "")
        before, after = _pinned(tree, start, team), _pinned(tree, end, team)
        if not before and not after:
            return "create the schema with the first concept"
        errors = list(_plan_errors(edited, plan))
        errors += _policy(before, after, plan, author.lower() in team.admins)
        records = [record for key, record in after.items()
                   if record != before.get(key) or record.paths.intersection(changed)]
        refs = _References(_blobs(tree, end, sorted({p for record in records for p in record.paths})).get)
        for record in records:
            errors += _broken(record, refs)
        return "\n".join(dict.fromkeys(errors))
    except (ValueError, OSError, RuntimeError, RecursionError) as error:
        return f"Cannot verify committed team knowledge: {error}"


def validate_change(change):
    paths = set(change.changed)
    edited = {path for path in paths if is_path(path)}
    if not edited and not (change.tree / ROOT).is_dir():
        return "NOT_NEEDED", "", []
    try:
        impact = affected(change.tree, change.base, change.team, paths)
        if not edited and not impact.keys:
            return "NOT_NEEDED", "", []
        before, after = impact.before, impact.after
        if not before and not after:
            raise ValueError("create the schema with the first concept")
        admin = change.admin if change.knowledge_admin is None else change.knowledge_admin
        errors = list(_policy(before, after, change.plan, admin))
        errors += _plan_errors(edited, change.plan)
        refs = _References(_reader(change.tree))
        for key, record in after.items():
            if key not in impact.keys:
                continue
            errors += _broken(record, refs)
            previous = {r["id"]: r for r in before[key].data["rules"]} if key in before else {}
            if change.preview is not None:
                approved = set(proof.keys(change.preview)[0])
                for rule in record.data["rules"]:
                    if not same(rule, previous.get(rule["id"])) and rule["id"] not in approved:
                        errors.append(f"{rule['id']}: show the new condition and scope in the approved preview")
        required = set(impact.tests)
        for test in impact.retired:
            path, name = definitions.split(test)
            # Removing a link must not bypass a surviving regression test. An intentionally
            # removed test is itself part of the reviewed diff and cannot be run again.
            if path not in paths or name in refs.cases(path, refs.read(path) or ""):
                required.add(test)
        for test in sorted(required - change.runs):
            errors.append(f"{test}: no passing execution in a required server check. "
                          "Check only_when, skips and the test report.")
        notes = []
        if impact.prior_uses:
            uses = sorted(impact.prior_uses)
            notes.append(f"Review {len(uses)} former evidence consumer(s) against the base · " + ", ".join(uses[:5]))
        return ("FAIL" if errors else "PASS"), "\n".join(dict.fromkeys(errors)), notes
    except (ValueError, OSError, RuntimeError, RecursionError) as error:
        return "FAIL", f"Cannot verify team knowledge: {error}", []
