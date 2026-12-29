"""One read model for official definitions and reviewed, portable business records."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from akasha import case_index, codemap, config, core, definitions, proof, repo
from akasha.knowledge_format import (ROOT, SCHEMA, decode, is_path, matches_schema, protected, regular, safe_path,
                                     same, schema_text)

__all__ = ["CHECK", "ConceptRecord", "export", "lookup", "protected", "schema_text", "validate_change"]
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
        if not safe_path(path, team) or not regular(tree, path) or (tree / path).stat().st_size > 1_000_000:
            raise ValueError(f"{path}: missing, oversized or linked record")
        files[path] = (tree / path).read_text(encoding="utf-8")
    official = []
    if team.definitions_on:
        path = definitions.place(tree)
        if regular(tree, path.relative_to(tree).as_posix()):
            official = definitions.parse(path.read_text(encoding="utf-8"))
    return _catalog(files, team, official)


def _broken(record: ConceptRecord, read) -> list[str]:
    data = record.data
    problems = []
    if "definition_ref" in data and not record.official:
        problems.append("official definition is disabled or missing")
    for link in data["evidence"]:
        for field in ("implementation", "use", "test"):
            ref = link[field]
            path, name = definitions.split(ref)
            text = read(path)
            if text is None:
                problems.append(f"missing {path}")
            elif field == "test":
                cases = [c for c in case_index.declarations(path, text) if c.name == name]
                if not proof.is_test(path) or len(cases) != 1 or link["rule"] not in cases[0].rules:
                    problems.append(f"need a unique {ref} with an adjacent akasha: rule={link['rule']} comment")
            elif proof.is_test(path) or not path.endswith(core.READ) or name not in {
                    s.name for s in codemap.read_file(path, text).symbols}:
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
    references = _blobs(root, commit, sorted({p for rec in records.values() for p in rec.paths}))
    output = []
    for key, rec in sorted(records.items()):
        problems = _broken(rec, references.get)
        row = {**rec.data, "verification": "unverified" if problems else "references-present"}
        if rec.official:
            row["meaning"] = rec.meaning
        if problems:
            row["problems"] = problems
        output.append(row)
    return {"schema_version": 1, "source": {"commit": commit, "scope": ROOT,
            "verification": "static references only; historical test execution unknown"}, "records": output}


def lookup(found: codemap.Map, title: str, scope: list[str], *, task=False) -> list[str]:
    """Return search evidence. Only a merged record can recommend a case. Never promote a draft."""
    if not any(is_path(path) for path in found.listed):
        return []
    tree, team = found.tree, found.team
    try:
        base = found.commit or _default(tree)
        merged = _pinned(tree, base) if base else {}
        working = merged if found.commit else _working(tree, team)
    except (ValueError, RuntimeError, OSError, RecursionError) as error:
        return [f"knowledge unverified — {error}"]
    read = _reader(tree)
    candidates = []
    for key, rec in merged.items():
        direct = any(word.casefold() in title.casefold() for word in rec.words)
        if not direct and not rec.paths.intersection(scope):
            continue
        if key not in working or not same(working[key].data, rec.data) or working[key].official != rec.official:
            candidates.append(f"knowledge unverified — {key} differs from the default branch · {rec.path}")
            continue
        try:
            sources = _blobs(tree, base, sorted(rec.paths))
            stale = not found.commit and any(read(path) != text.replace("\r\n", "\n")
                                             for path, text in sources.items())
            if stale or _broken(rec, sources.get):
                candidates.append(f"knowledge unverified — check {rec.path} against its current references")
                continue
        except (ValueError, OSError, RuntimeError):
            candidates.append(f"knowledge unverified — cannot read references for {rec.path}")
            continue
        rules = rec.data["rules"]
        superseded = {rule.get("replaces") for rule in rules}
        for rule in rules:
            if rule["id"] in superseded or any(x.casefold() in title.casefold() for x in rule["excludes"]):
                continue
            link = next(item for item in rec.data["evidence"] if item["rule"] == rule["id"])
            if "valid_from" in rule or "valid_to" in rule:
                # A request date is not necessarily the business event date. Do not choose a period here.
                candidates.append(f"knowledge date required — {key} · {rec.data['scope']} · "
                                  f"check {rule['basis']} in {rule['timezone']} "
                                  f"({rule.get('valid_from', '?')} to {rule.get('valid_to', '?')}) · {rec.path}")
                continue
            condition = json.dumps(rule["when"], ensure_ascii=False) if isinstance(rule["when"], dict) else rule["when"]
            excluded = " · excludes " + ", ".join(rule["excludes"]) if rule["excludes"] else ""
            candidates.append(f"knowledge candidate — {key} · {rec.data['scope']} · {rec.meaning} · "
                              f"{condition} → {rule['then']}{excluded} · {link['implementation']} · "
                              f"{link['test']} · {rec.path}")
    if task:
        candidates += [f"task draft only — {key} · {rec.path}" for key, rec in working.items()
                       if merged.get(key) != rec]
    if len(candidates) > 1:
        candidates.insert(0, "Compare scopes, dates and counterexamples before applying a rule.")
    return candidates


def touches(tree, base, team, files):
    if any(is_path(path) for path in files):
        return True
    return any(record.paths.intersection(files) for record in _pinned(tree, base, team).values())


def _policy(before, after, plan, admin):
    from akasha import consistency
    rows = consistency.rows(plan or "")
    for key, old in before.items():
        current = after.get(key)
        if current and not protected(old.data, current.data):
            continue
        if not admin:
            yield f"{key}: changing an existing outcome or scope needs an administrator. Run akasha help <task>."
        elif not any(kind == "change" and name == key and note for kind, name, note in rows):
            yield f"{key}: describe the effect on consumers in a Public changes row | change | {key} | ... |"
    for key, record in after.items():
        if record == before.get(key):
            continue
        for other in after.values():
            if other.data["id"] == key:
                continue
            shared = set(w.casefold() for w in record.words) & set(w.casefold() for w in other.words)
            if shared and record.data["scope"] == other.data["scope"]:
                yield f"{key}: duplicate name in the same scope as {other.data['id']}"
            elif shared and not any(kind == "different" and name == key and note for kind, name, note in rows):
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
        for key, record in after.items():
            if record != before.get(key) or record.paths.intersection(changed):
                errors += _broken(record, _blobs(tree, end, sorted(record.paths)).get)
        return "\n".join(dict.fromkeys(errors))
    except (ValueError, OSError, RuntimeError, RecursionError) as error:
        return f"Cannot verify committed team knowledge: {error}"


def validate_change(change):
    paths = set(change.changed)
    edited = {path for path in paths if is_path(path)}
    if not edited and not (change.tree / ROOT).is_dir():
        return "NOT_NEEDED", "", []
    try:
        before = _pinned(change.tree, change.base, change.team)
        touched = {key for key, rec in before.items() if rec.paths & paths}
        if any(p.endswith(definitions.FILE) for p in paths):
            touched.update(k for k, v in before.items() if v.official)
        if not edited and not touched:
            return "NOT_NEEDED", "", []
        after = _working(change.tree, change.team)
        if not before and not after:
            raise ValueError("create the schema with the first concept")
        admin = change.admin if change.knowledge_admin is None else change.knowledge_admin
        errors = list(_policy(before, after, change.plan, admin))
        errors += _plan_errors(edited, change.plan)
        read = _reader(change.tree)
        for key, record in after.items():
            if key not in touched and record.path not in edited and record == before.get(key):
                continue
            errors += _broken(record, read)
            previous = before[key].data["rules"] if key in before else []
            if change.preview is not None:
                approved = set(proof.keys(change.preview)[0])
                for rule in record.data["rules"]:
                    if not any(same(rule, old) for old in previous) and rule["id"] not in approved:
                        errors.append(f"{rule['id']}: show the new condition and scope in the approved preview")
            for link in record.data["evidence"]:
                if link["test"] not in change.runs:
                    errors.append(f"{link['test']}: no passing execution in a required server check. "
                                  "Check only_when, skips and the test report.")
        return ("FAIL" if errors else "PASS"), "\n".join(dict.fromkeys(errors)), []
    except (ValueError, OSError, RuntimeError, RecursionError) as error:
        return "FAIL", f"Cannot verify team knowledge: {error}", []
