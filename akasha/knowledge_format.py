"""Validate the portable, declarative v1 record. Only the packaged schema defines the rules."""

from __future__ import annotations

import json
import math
import re
from datetime import date
from functools import lru_cache
from pathlib import Path, PureWindowsPath

from akasha import config, secrets

ROOT = "team-knowledge"
SCHEMA = ROOT + "/schema.json"
_PRIVATE = re.compile(r"(?i)^(?:approved|approval|command|script|token|secret|password|commit|transcript|"
                      r"customer[_-]?(?:id|name)|user[_-]?id|email|phone|address|conversation|prompt|raw_text|"
                      r"preference|chat|raw[_-]?request|api[_-]?key|access[_-]?token|commit[_-]?sha)$")
_CONTACT = re.compile(r"[\w.+-]+@[\w.-]+\.\w+|(?<!\d)01[016789]-?\d{3,4}-?\d{4}(?!\d)")
_COMMAND = re.compile(r"(?i)(?:^|\s)(?:sudo|powershell|cmd\.exe|curl|wget|bash|python -[cm]|git push)\s|\$\(|\x60\x60\x60")
_TYPES = {str: "string", list: "array", dict: "object", type(None): "null"}


def schema_text() -> str:
    return (Path(__file__).parent / "templates" / "team-knowledge-schema.json").read_text(encoding="utf-8")


@lru_cache
def schema() -> dict:
    return json.loads(schema_text())


def is_path(path: str) -> bool:
    name = path.casefold()
    return name == ROOT or name.startswith(ROOT + "/")


def safe_path(path: str, team: config.Team) -> bool:
    parts = path.split("/")
    excluded = (*team.record_roots, team.work_dir, config.STATE_DIR.as_posix())
    return bool(path and not any(part in ("", ".", "..") or part.endswith((" ", ".")) for part in parts)
                and not PureWindowsPath(path).drive and not re.search(r"[:\\\x00-\x1f*?\[\]]", path)
                and not any(part.casefold() == ".git" for part in parts)
                and not any((path.casefold() + "/").startswith(folder.casefold().rstrip("/") + "/")
                            for folder in excluded if folder))


def regular(tree: Path, name: str) -> bool:
    current = tree
    for part in name.split("/"):
        current /= part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            return False
    return current.is_file() and current.resolve().is_relative_to(tree.resolve())


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def same(left, right) -> bool:
    # Python equality can hide a change from the JSON number 1 to the boolean true.
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def matches_schema(text: str) -> bool:
    return same(json.loads(text, object_pairs_hook=_unique), schema())


def _validate(value, spec: dict, where: str) -> None:
    """The small JSON Schema subset used by the bundled record, plus input privacy checks."""
    types = spec.get("type")
    if types and _TYPES.get(type(value)) not in ([types] if isinstance(types, str) else types):
        raise ValueError(f"{where} has the wrong type")
    if isinstance(value, dict):
        props = spec.get("properties", {})
        if len(value) < spec.get("minProperties", 0) or set(spec.get("required", ())) - value.keys():
            raise ValueError(f"{where} is missing required fields")
        if spec.get("additionalProperties") is False and set(value) - props.keys():
            raise ValueError(f"{where} has unrecognized fields")
        for k, v in value.items():
            if not k.strip() or len(k) > 256 or _PRIVATE.fullmatch(k) or _CONTACT.search(k) or _COMMAND.search(k) \
                    or re.search(r"[\x00-\x1f\ud800-\udfff]", k):
                raise ValueError("keep personal data, commands and approvals out of team knowledge")
            _validate(v, props.get(k, {}), f"{where}.{k}" if k in props else where)
    elif isinstance(value, list):
        if len(value) < spec.get("minItems", 0):
            raise ValueError(f"{where} needs at least {spec['minItems']} items")
        if spec.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in value}) != len(value):
            raise ValueError(f"{where} holds duplicates")
        for v in value:
            _validate(v, spec.get("items", {}), where)
    elif isinstance(value, str):
        if len(value.strip()) < spec.get("minLength", 0) or len(value) > spec.get("maxLength", 1024) \
                or ("pattern" in spec and not re.search(spec["pattern"], value)):
            raise ValueError(f"invalid text in {where}")
        if _CONTACT.search(value) or _COMMAND.search(value) or secrets.find(value) or re.search(r"[\x00-\x1f\ud800-\udfff]", value):
            raise ValueError(f"unsafe text in {where}")
        if spec.get("format") == "date" and date.fromisoformat(value).isoformat() != value:
            raise ValueError("dates use YYYY-MM-DD")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("numbers must be finite")


def decode(text: str, team: config.Team) -> dict:
    if secrets.find(text):
        raise ValueError("possible secret in knowledge")
    try:
        data = json.loads(text, object_pairs_hook=_unique)
        _validate(data, schema(), "concept")
    except RecursionError as error:
        raise ValueError("record nested too deeply") from error
    if ("meaning" in data) == ("definition_ref" in data):
        raise ValueError("supply exactly one of meaning and definition_ref")
    keys, replaced = set(), set()
    for rule in data["rules"]:
        if rule["id"] in keys:
            raise ValueError("duplicate rule ID")
        if previous := rule.get("replaces"):
            if previous not in keys or previous in replaced:
                raise ValueError("replaces must name an earlier rule that has not already been replaced")
            replaced.add(previous)
        keys.add(rule["id"])
        if ("valid_from" in rule or "valid_to" in rule) and not (rule.get("basis") and rule.get("timezone")):
            raise ValueError("dated rules require a basis and timezone")
        if rule.get("valid_from", "") > rule.get("valid_to", "9999-12-31"):
            raise ValueError("invalid rule period")
        condition = rule["when"]
        if isinstance(condition, dict) and any(type(v) not in (str, bool, int) for v in condition.values()):
            raise ValueError("a selector uses exact text, integers or booleans")
        seen = set()
        for case in rule["examples"]:
            key = json.dumps(case["input"], sort_keys=True)
            if key in seen or isinstance(condition, dict) and not all(
                    k in case["input"] and same(v, case["input"][k]) for k, v in condition.items()):
                raise ValueError("examples need distinct inputs matching the condition")
            seen.add(key)
    links = data["evidence"]
    if {link["rule"] for link in links} != keys or {link["use"] for link in links} != set(data["uses"]):
        raise ValueError("link each rule and each use to evidence")
    for link in links:
        for field in ("test", "implementation", "use"):
            path, _, symbol = link[field].partition("::")
            if not safe_path(path, team) or is_path(path) or not symbol.strip() or symbol != symbol.strip():
                raise ValueError("unsafe evidence reference")
    return data


def protected(old: dict, new: dict) -> bool:
    """An appended rule is additive only if its exact selectors prove disjointness."""
    if any(old.get(k) != new.get(k) for k in ("id", "label", "scope", "meaning", "definition_ref", "unit")):
        return True
    for key in ("aliases", "uses", "rules", "evidence"):
        available = {json.dumps(item, sort_keys=True) for item in new[key]}
        if any(json.dumps(v, sort_keys=True) not in available for v in old[key]):
            return True
    compared = list(old["rules"])
    existing = {rule["id"] for rule in compared}
    for extra in new["rules"]:
        if extra["id"] in existing:
            continue
        if {"replaces", "valid_from", "valid_to", "basis", "timezone"} & extra.keys():
            return True
        a = extra["when"]
        for prior in compared:
            b = prior["when"]
            if not isinstance(a, dict) or not isinstance(b, dict) or not any(
                    type(a[k]) is type(b[k]) and a[k] != b[k] for k in a.keys() & b.keys()):
                return True
        compared.append(extra)
    return False
