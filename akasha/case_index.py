"""Test declarations and import hints for search. These edges never affect core approvals."""

from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass

from akasha import core, index_cache, proof, secrets
from akasha.config import STATE_DIR

CACHE = STATE_DIR / "knowledge-index.json"
READER = 1
TITLE = re.compile(r"""^\s*(?:it|test)\s*\(\s*(['"\x60])([^\r\n]+?)\1\s*,""", re.M)
SUITE = re.compile(r"""^\s*describe\s*\(\s*(['"\x60])([^\r\n]+?)\1\s*,""", re.M)


@dataclass(frozen=True)
class Case:
    name: str
    line: int
    summary: str
    rules: tuple[str, ...]


def _case(name, line, summary, lines, marker):
    comments = []
    for i in range(line - 2, -1, -1):
        content = lines[i].strip()
        if not content.startswith(marker):
            break
        comments.append(content)
    rules = {key for block in proof.MARK.findall("\n".join(comments))
             for kind, key in proof.PAIR.findall(block) if kind.lower() == "rule"}
    short = " ".join(summary.split())[:180]
    return Case(name, line, "" if secrets.find(short) else short, tuple(sorted(rules)))


def declarations(path: str, text: str) -> list[Case]:
    lines = text.splitlines()
    found = []
    if path.endswith(core.PY):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):
            return []
        groups = [("", tree.body)] + [(cls.name + ".", cls.body) for cls in tree.body if isinstance(cls, ast.ClassDef)]
        for prefix, body in groups:
            for node in body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                    line = min([node.lineno, *(mark.lineno for mark in node.decorator_list)])
                    found.append(_case(prefix + node.name, line, ast.get_docstring(node) or "", lines, "#"))
    elif path.endswith(core.JS):
        suites = " ".join(name for _, name in SUITE.findall(text) if "\x24{" not in name)
        for hit in TITLE.finditer(text):
            name = hit[2]
            if "\x24{" not in name and not secrets.find(name) and len(name) <= 512:
                found.append(_case(name, text.count("\n", 0, hit.start(1)) + 1, suites, lines, "//"))
    return found


def build(found) -> dict[str, tuple[list[Case], set[str]]]:
    cache = found.keep / CACHE if found.keep is not None else None
    saved = index_cache.read(cache, READER)
    items, new, result = {}, [], {}
    for path in found.listed:
        if not proof.is_test(path) or not path.endswith(core.PY + core.JS):
            continue
        key = index_cache.key(path, found.blobs.get(path, ""))
        if key in saved:
            items[path] = (key, saved[key])
        else:
            new.append(path)
    for start in range(0, len(new), 256):
        for path, text in found.read_texts(new[start:start + 256]).items():
            key = index_cache.key(path, found.blobs.get(path, ""), text)
            items[path] = (key, {"cases": [asdict(c) for c in declarations(path, text)],
                                 "imports": core.raw_imports(path, text)})
    if new and cache is not None:
        index_cache.save(cache, READER, dict(items.values()))
    for path, (_, data) in sorted(items.items()):
        cases = [Case(c["name"], c["line"], c["summary"], tuple(c["rules"])) for c in data["cases"]]
        result[path] = (cases, found.graph.resolve(path, data["imports"]))
    return result
