"""The map of the code: the public names of each file, where they are, and what they say about themselves.

A task that makes a function looks first at what the repository has. The map gives the names, the signatures, and
the first line of each description; never a body. It is what the code is now, not a model: a name that many files use
or that has a description is not good code for that reason. What to follow comes from the guides of the team.

Python is read with `ast` of the standard library; JavaScript, TypeScript, Java, Kotlin, and Go with patterns. What
Akasha cannot read stays in the map by its kind (`unread`), and never counts as read. A file of another language is
not in the map of the names: the sheets of the areas still show what its area keeps (sheets.py).

The map of each file is kept by the id of its content in .docs/state/map.json (the blob id of git for a file that the
work copy did not change, a hash of the text else). A new version of the reader drops the copy. The server builds
without a copy."""

from __future__ import annotations

import ast
import hashlib
import posixpath
import re
import subprocess
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from akasha import core, index_cache
from akasha.checks import matches
from akasha.config import STATE_DIR, Team
from akasha.repo import git, names, paths

READER = 3                     # the version of the reader: a change of it drops the kept maps
CACHE = STATE_DIR / "map.json"
MOST = 12_000                  # characters of the map in the output of `akasha start`
FOUND = 20                     # the answers of `akasha find`
METHODS = ("get", "post", "put", "patch", "delete", "head", "options", "websocket", "route", "api_route")
# Names that a framework fixes: they are no choice of the team, and tell nothing about what the code does
GIVEN = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "loader", "action", "Page", "Layout", "default",
         "generateMetadata", "generateStaticParams", "getServerSideProps", "getStaticProps", "getStaticPaths",
         "metadata", "config", "middleware", "main"}
JS_FUNCTION = re.compile(r"^export\s+(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*(\([^)]*\))",
                         re.M)
JS_CLASS = re.compile(r"^export\s+(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)", re.M)
JS_ARROW = re.compile(r"^export\s+const\s+([A-Za-z_$][\w$]*)\s*(?::[^=\n]+)?=\s*(?:async\s+)?"
                      r"(?:function\s*)?(\([^)]*\)|[A-Za-z_$][\w$]*)\s*(?::[^=\n]+?)?\s*=>", re.M)
JS_WRAPPED = re.compile(r"^export\s+const\s+([A-Z][\w$]*)\s*(?::[^=\n]+)?=\s*(?:React\.)?(?:memo|forwardRef|styled)\b",
                        re.M)
JS_PARTIAL = (("module.exports", re.compile(r"\bmodule\.exports\b|\bexports\.[A-Za-z_$]")),
              ("export * from", re.compile(r"^export\s+\*", re.M)))
JS_NAMED = re.compile(r"^export\s+(?:type\s+)?\{([^}]*)\}", re.M)          # export { a, b as c } [from "…"]
ADDRESS = re.compile(r"""['"`](/[A-Za-z0-9_\-./{}:$]*[A-Za-z0-9_}])['"`]""")
WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
# Words that name one kind of work. The reader groups them only to count: a group is no rule, and words of one
# group can mean different work (one or many, a cache, a remote call, a file)
WORK = {"a read": ("get", "fetch", "load", "find", "read", "list", "query", "select", "retrieve", "search"),
        "a write": ("save", "store", "write", "put", "insert", "update", "set", "upsert"),
        "making a new thing": ("create", "make", "build", "new", "add", "generate"),
        "a removal": ("delete", "remove", "drop", "clear")}


@dataclass
class Symbol:
    name: str
    line: int
    kind: str                      # function, class, or component
    signature: str = ""
    doc: str = ""
    digest: str = ""               # of the body: Python only
    size: int = 0                  # the statements of the body: Python only
    returns: str = ""              # the return annotation: Python only
    gives: bool = True             # False when no `return <value>` and no `yield` is in the body: Python only


@dataclass
class FileMap:
    symbols: list[Symbol] = field(default_factory=list)
    routes: list[tuple[str, str, str, int]] = field(default_factory=list)      # method, address, handler, line
    addresses: list[str] = field(default_factory=list)                         # text like an address: JS and TS
    exports: list[str] = field(default_factory=list)       # the names that the file says it gives out: a plain
    #                                                        __all__ of Python, `export { a, b }` of TypeScript
    raw_imports: list[tuple[str, ...]] = field(default_factory=list)
    unread: str = ""               # why Akasha could not read all of it, or ""


def _words(name: str) -> list[str]:
    return [word.lower() for word in WORD.findall(name)]


def query_words(text: str) -> list[str]:
    """Keep non-ASCII words even when a query mixes scripts and camelCase."""
    return _words(text) + re.findall(r"[^\W_0-9a-zA-Z]+", text.casefold())


def korean_stems(text: str) -> set[str]:
    """Secondary search terms only. Keep the original even when a noun itself ends like a particle."""
    return set(re.findall(r"(?<![가-힣])([가-힣]{2,}?)(?:에서|으로|처럼|까지|부터|에게|[은는이가을를의에도로와과])(?![가-힣])", text))


def _first_line(text: str | None) -> str:
    for line in (text or "").strip().splitlines():
        line = line.strip(" *\t")
        if line and not line.startswith("@"):
            return line[:160]
    return ""


def _arguments(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """The parameters of a function, each default as `=…`: the map tells how to call it, not the values."""
    found = node.args
    plain = found.posonlyargs + found.args
    first_default = len(plain) - len(found.defaults)
    shown = [item.arg + ("=…" if at >= first_default else "") for at, item in enumerate(plain)]
    if found.vararg:
        shown.append("*" + found.vararg.arg)
    elif found.kwonlyargs:
        shown.append("*")
    shown += [item.arg + ("=…" if default is not None else "")
              for item, default in zip(found.kwonlyargs, found.kw_defaults)]
    if found.kwarg:
        shown.append("**" + found.kwarg.arg)
    return "(" + ", ".join(shown) + ")"


def _body(node: ast.AST) -> tuple[str, int]:
    """The digest and the size of the body of a function or a class, without its description."""
    body = list(getattr(node, "body", []))
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
            and isinstance(body[0].value.value, str):
        body = body[1:]
    text = "\n".join(ast.dump(item, annotate_fields=False) for item in body)
    return hashlib.sha256(text.encode()).hexdigest()[:12], sum(1 for item in body for _ in ast.walk(item)
                                                               if isinstance(_, ast.stmt))


def _gives(node: ast.AST) -> bool:
    """True when the function can give a value: a `return <value>` or a `yield` of its own body. A body that only
    raises or is `...` (an abstract method, a stub) tells nothing, so it counts as giving one."""
    body = [item for item in getattr(node, "body", []) if not (isinstance(item, ast.Expr) and isinstance(
        getattr(item, "value", None), ast.Constant))]
    if not body or all(isinstance(item, (ast.Raise, ast.Pass)) for item in body):
        return True
    stack = list(body)
    while stack:
        item = stack.pop()
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue                                  # a return of an inner function is not of this one
        if isinstance(item, (ast.Yield, ast.YieldFrom)) or (isinstance(item, ast.Return) and item.value is not None):
            return True
        stack.extend(ast.iter_child_nodes(item))
    return False


def _text_of(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def read_python(text: str) -> FileMap:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return FileMap(unread="a Python syntax error")
    found = FileMap()
    listed, prefixes = None, {}
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) \
            else []
        value = getattr(node, "value", None)
        for target in targets:
            if isinstance(target, ast.Name) and target.id == "__all__":
                items = [_text_of(item) for item in value.elts] if isinstance(value, (ast.List, ast.Tuple)) else [None]
                if all(item is not None for item in items):
                    listed = set(items)
                    found.exports = sorted(listed)
                else:
                    found.unread = "__all__ is made while the code runs"
            if isinstance(target, ast.Name) and isinstance(value, ast.Call):
                for keyword in value.keywords:               # router = APIRouter(prefix="/funds")
                    if keyword.arg == "prefix" and _text_of(keyword.value) is not None:
                        prefixes[target.id] = _text_of(keyword.value)
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, ast.ClassDef):
            signature = ""
        else:
            signature = _arguments(node)
            for mark in node.decorator_list:                  # @router.get("/x")
                call = mark if isinstance(mark, ast.Call) else None
                where = call.func if call else None
                if isinstance(where, ast.Attribute) and where.attr in METHODS and call.args \
                        and _text_of(call.args[0]) is not None:
                    owner = where.value.id if isinstance(where.value, ast.Name) else ""
                    address = (prefixes.get(owner, "").rstrip("/") + "/" + _text_of(call.args[0]).lstrip("/"))
                    found.routes.append((where.attr.upper(), address.rstrip("/") or "/", node.name, node.lineno))
        public = node.name in listed if listed is not None else not node.name.startswith("_")
        if public and node.name not in GIVEN:
            digest, size = _body(node)
            plain = not isinstance(node, ast.ClassDef)
            found.symbols.append(Symbol(node.name, node.lineno, "function" if plain else "class", signature,
                                        _first_line(ast.get_docstring(node)), digest, size,
                                        ast.unparse(node.returns) if plain and node.returns else "",
                                        _gives(node) if plain else True))
    return found


def _line(text: str, at: int) -> int:
    return text.count("\n", 0, at) + 1


def _jsdoc(text: str, at: int) -> str:
    """The first line of the /** comment that ends right before the place `at`, or ""."""
    before = text[:at].rstrip()
    start = before.rfind("/**")
    if not before.endswith("*/") or start < 0 or "*/" in before[start:-2]:
        return ""
    return _first_line(before[start + 3:-2])


def read_script(path: str, text: str) -> FileMap:
    """JavaScript and TypeScript: the exported functions, classes, and components. Patterns, not a parser: a form
    that they do not read is named in `unread`."""
    found = FileMap(unread=", ".join(name for name, pattern in JS_PARTIAL if pattern.search(text)))
    seen = set()
    for pattern, kind in ((JS_FUNCTION, "function"), (JS_ARROW, "function"), (JS_CLASS, "class"),
                          (JS_WRAPPED, "component")):
        for hit in pattern.finditer(text):
            name = hit.group(1)
            if name in seen or name in GIVEN:
                continue
            seen.add(name)
            signature = hit.group(2) if kind == "function" else ""
            signature = " ".join(signature.split()) if signature.startswith("(") else f"({signature})" if signature \
                else ""
            screen = name[:1].isupper() and kind != "class" and path.endswith((".tsx", ".jsx"))
            found.symbols.append(Symbol(name, _line(text, hit.start()), "component" if screen else kind,
                                        signature[:200], _jsdoc(text, hit.start())))
    found.symbols.sort(key=lambda symbol: symbol.line)
    found.exports = sorted({item.split(" as ")[-1].strip() for names in JS_NAMED.findall(text)
                            for item in names.split(",") if item.strip()})
    found.addresses = sorted({hit for hit in ADDRESS.findall(text) if hit.count("/") >= 2 or len(hit) > 3})[:200]
    return found


JAVA_TYPE = re.compile(r"^[ \t]*public[ \t]+(?:(?:static|final|abstract|sealed)[ \t]+)*"
                       r"(?:class|interface|enum|record)[ \t]+([A-Za-z_]\w*)", re.M)
JAVA_METHOD = re.compile(r"^[ \t]*public[ \t]+(?:(?:static|final|abstract|synchronized|default)[ \t]+)*"
                         r"(?:<[^>\n]+>[ \t]+)?[\w.<>\[\], ?]+?[ \t]+([a-z_]\w*)[ \t]*(\([^)\n]*\))", re.M)
KOTLIN_TYPE = re.compile(r"^(?:(?:public|open|data|sealed|abstract|enum|annotation|value)[ \t]+)*"
                         r"(?:class|interface|object)[ \t]+([A-Za-z_]\w*)", re.M)
KOTLIN_FUN = re.compile(r"^(?:(?:public|suspend|inline|operator|infix)[ \t]+)*fun[ \t]+(?:<[^>\n]+>[ \t]+)?"
                        r"(?:[\w.<>?]+\.)?([A-Za-z_]\w*)[ \t]*(\([^)\n]*\))", re.M)
GO_FUNC = re.compile(r"^func[ \t]+(?:\([^)\n]*\)[ \t]*)?([A-Z]\w*)[ \t]*(\([^)\n]*\))", re.M)
GO_TYPE = re.compile(r"^type[ \t]+([A-Z]\w*)[ \t]+(?:struct|interface)\b", re.M)
# The patterns of the public names of a language, each with the kind of its names
PLAIN = {".java": ((JAVA_TYPE, "class"), (JAVA_METHOD, "function")),
         ".kt": ((KOTLIN_TYPE, "class"), (KOTLIN_FUN, "function")),
         ".kts": ((KOTLIN_TYPE, "class"), (KOTLIN_FUN, "function")),
         ".go": ((GO_TYPE, "class"), (GO_FUNC, "function"))}


def _said_before(text: str, at: int) -> str:
    """The first line of the comment that ends right before the place `at`: a /** block, or lines with //."""
    found = _jsdoc(text, at)
    if found:
        return found
    lines = []
    for line in reversed(text[:at].rstrip().splitlines()):
        line = line.strip()
        if not line.startswith("//"):
            break
        lines.insert(0, line.lstrip("/ "))
    return _first_line("\n".join(lines))


def read_plain(path: str, text: str) -> FileMap:
    """Java, Kotlin, and Go: the public types and functions, with the comment before each. Patterns, not a parser:
    they read the usual form of a declaration at the start of a line."""
    found, seen = FileMap(), set()
    for pattern, kind in PLAIN[posixpath.splitext(path)[1]]:
        for hit in pattern.finditer(text):
            name = hit.group(1)
            if (name, kind) in seen or name in GIVEN:
                continue
            seen.add((name, kind))
            signature = " ".join(hit.group(2).split())[:200] if kind == "function" else ""
            found.symbols.append(Symbol(name, _line(text, hit.start(1)), kind, signature,
                                        _said_before(text, hit.start())))
    found.symbols.sort(key=lambda symbol: symbol.line)
    return found


def read_file(path: str, text: str) -> FileMap:
    if path.endswith(core.PY):
        found = read_python(text)
    else:
        found = read_plain(path, text) if path.endswith(core.OTHER) else read_script(path, text)
    found.raw_imports = core.raw_imports(path, text)
    return found


def _restore(data: dict) -> FileMap:
    return FileMap([Symbol(**item) for item in data.get("symbols", [])],
                   [tuple(item) for item in data.get("routes", [])], list(data.get("addresses", [])),
                   list(data["exports"]), [tuple(item) for item in data["raw_imports"]], data["unread"])


class Map:
    """The map of a work copy: path -> what the file holds."""

    def __init__(self, tree: Path, team: Team, keep: Path | None = None, commit: str = "",
                 *, graph: core.Graph | None = None) -> None:
        """`keep`: the main checkout, whose .docs/state holds the copy of the maps. None builds without a copy.
        `commit`: the map of that commit, in place of the work copy: the code that was there before a change."""
        self.tree, self.team, self.commit = tree, team, commit
        skip = team.record_roots + (team.work_dir,)
        if commit:
            blobs = _blobs_at(tree, commit, skip)
            listed, edited = list(blobs), set()
        else:
            listed = paths(tree, skip, others=True)
            edited = set(names(tree, "diff", "--name-only", "--no-renames"))
            staged = names(tree, "ls-files", "-s")
            blobs = {entry.split("\t", 1)[1]: entry.split()[1] for entry in staged if "\t" in entry}
        self.listed = listed
        listed = [path for path in listed if path.endswith(core.READ) and not core.TEST.search(path)]
        self.keep = keep
        self.blobs = {p: blob for p, blob in blobs.items() if p not in edited}
        cache = keep / CACHE if keep is not None else None
        kept = index_cache.read(cache, READER)
        self.files: dict[str, FileMap] = {}
        ids, missing = {}, []
        for path in listed:
            key = ids[path] = index_cache.key(path, self.blobs.get(path, ""))
            if key in kept:
                try:
                    self.files[path] = _restore(kept[key])
                    continue
                except (TypeError, KeyError, ValueError, AttributeError):
                    kept.pop(key, None)
            missing.append(path)
        for start in range(0, len(missing), 256):
            group = missing[start:start + 256]
            texts = self.read_texts(group)
            for path in group:
                if path not in texts:
                    self.files[path] = FileMap(unread="the file is larger than 1 MB, or Akasha cannot read it")
                    continue
                key = ids[path] = index_cache.key(path, self.blobs.get(path, ""), texts[path])
                self.files[path] = _restore(kept[key]) if key in kept else read_file(path, texts[path])
        # Restore Git order, including when cached and changed files interleave.
        self.files = {path: self.files[path] for path in listed}
        if cache is not None and missing:
            index_cache.save(cache, READER, {ids[path]: asdict(v) for path, v in self.files.items() if ids[path]})
        self._graph = graph
        self._cases = None

    def read_texts(self, group: list[str]) -> dict[str, str]:
        if self.commit:
            return _blob_texts(self.tree, {path: self.blobs[path] for path in group})
        return core._texts(self.tree, group)

    @property
    def cases(self):
        from akasha import case_index
        if self._cases is None:
            self._cases = case_index.build(self)
        return self._cases

    @property
    def graph(self) -> core.Graph:
        if self._graph is None:
            self._graph = core.Graph(self.tree, self.commit or "HEAD", self.team.record_roots + (self.team.work_dir,),
                                     commit=self.commit, imports={p: v.raw_imports for p, v in self.files.items()})
        return self._graph

    def area(self, path: str) -> str:
        return core.area(path, self.team)

    def areas(self) -> dict[str, tuple[int, int]]:
        """area -> (public names, files)."""
        found: dict[str, list[int]] = {}
        for path, held in self.files.items():
            count = found.setdefault(self.area(path), [0, 0])
            count[0] += len(held.symbols)
            count[1] += 1
        return {name: (count[0], count[1]) for name, count in sorted(found.items())}

    def under(self, place: str) -> dict[str, FileMap]:
        """The files of a folder, of a file, or of an area."""
        place = place.strip("/").replace("\\", "/")
        return {path: held for path, held in sorted(self.files.items())
                if not place or path == place or path.startswith(place + "/")}

    def unread(self) -> dict[str, list[str]]:
        """What Akasha could not read, by its kind: kind -> files."""
        found: dict[str, list[str]] = {}
        for path, held in sorted(self.files.items()):
            if held.unread:
                found.setdefault(held.unread, []).append(path)
        return found

    def routes(self, start: str = "") -> list[tuple[str, str, str, int, list[str]]]:
        """Each address of the server: method, address, the file of its handler and the handler, its line, and the
        screen files that hold the address as text (the same text, or the same end of two parts or more)."""
        users: dict[str, list[str]] = {}
        for path, held in self.files.items():
            for text in held.addresses:
                users.setdefault(_shape(text), []).append(path)
        found = []
        for path, held in sorted(self.files.items()):
            for method, address, handler, line in held.routes:
                if start and not address.startswith(start):
                    continue
                shape = _shape(address)
                screens = sorted({user for text, files in users.items() if _same_address(shape, text)
                                  for user in files})
                found.append((method, address, f"{path}::{handler}", line, screens))
        return sorted(found, key=lambda item: (item[1], item[0]))

    def shared_parts(self) -> list[tuple[str, int, int]]:
        """The component files that more than one area imports: path, the files that import it, their areas."""
        found = []
        for path, held in self.files.items():
            if not any(symbol.kind == "component" for symbol in held.symbols):
                continue
            users = self.graph.users.get(path, set())
            areas = {self.area(user) for user in users} - {self.area(path)}
            if areas:
                found.append((path, len(users), len(areas)))
        return sorted(found, key=lambda item: (-item[2], -item[1], item[0]))

    def find(self, words: list[str], prefer: tuple[str, ...] = ()) -> list[tuple[str, Symbol]]:
        """The public names that the words fit best: in the words of the name, the description, the signature, and
        the path."""
        wanted = {word for item in words for word in (query_words(item) or [item.lower()])}
        extra = korean_stems(" ".join(words)) - wanted
        scored = []
        for path, held in self.files.items():
            folder = set(query_words(path))
            for symbol in held.symbols:
                name, doc = set(query_words(symbol.name)), symbol.doc.lower()
                score = sum(4 * (word in name) + 2 * (word in doc) + (word in folder)
                            + (word in symbol.signature.lower()) for word in wanted)
                score += 3 * sum(1 for item in words if item.lower() in symbol.name.lower())
                # Only fill remaining slots. An inferred term must never displace a literal match.
                if not score and extra and any(word in name or word in doc or word in folder
                                               or word in symbol.signature for word in extra):
                    scored.append((0, path, symbol))
                elif score:
                    scored.append((score, path, symbol))
        # Break ties by task scope before limiting results. A common name can occur in hundreds of files.
        local = {path for path in self.files if any(matches(path, pattern) for pattern in prefer)}
        scored.sort(key=lambda item: (-item[0], item[1] not in local, item[1], item[2].line))
        return [(path, symbol) for _score, path, symbol in scored[:FOUND]]


class Pair:
    """The maps of a change: of the work copy, and of the commit before the change. Each one is read once, and only
    when a check asks for it: the checks of the product share them (consistency.py, sheets.py)."""

    def __init__(self, tree: Path, team: Team, keep: Path | None, base: str) -> None:
        self.tree, self.team, self.keep, self.base = tree, team, keep, base
        self._now: Map | None = None
        self._before: Map | None = None

    @property
    def now(self) -> Map:
        if self._now is None:
            self._now = Map(self.tree, self.team, self.keep)
        return self._now

    @property
    def before(self) -> Map:
        if self._before is None:
            self._before = Map(self.tree, self.team, self.keep, commit=self.base)
        return self._before


def _blobs_at(tree: Path, commit: str, skip: tuple[str, ...]) -> dict[str, str]:
    """The files of a commit without the folders `skip`, each with the id of its content: path -> blob id. Git
    reads the commit into an index of its own (repo.paths_at tells why)."""
    from akasha.repo import _without
    with tempfile.TemporaryDirectory() as folder:
        env = {"GIT_INDEX_FILE": str(Path(folder) / "index")}
        read = git(tree, "read-tree", commit, env=env)
        if read.returncode:
            raise RuntimeError(f"git read-tree {commit} failed: {read.stderr.strip()[:300]}")
        staged = names(tree, "ls-files", "-s", *_without(skip), env=env)
    return {entry.split("\t", 1)[1]: entry.split()[1] for entry in staged if "\t" in entry}


def _blob_texts(tree: Path, blobs: dict[str, str]) -> dict[str, str]:
    """The text of each file by the id of its content, in one process of git, without the files larger than
    core.BIGGEST."""
    asked = list(blobs.items())
    done = subprocess.run(["git", "cat-file", "--batch"], cwd=tree, capture_output=True,
                          input="".join(f"{blob}\n" for _path, blob in asked).encode("utf-8"))
    output, at, texts = done.stdout, 0, {}
    for path, _blob in asked:
        end = output.find(b"\n", at)
        if end < 0:
            break
        header, at = output[at:end].split(), end + 1
        if len(header) < 3 or header[1] != b"blob":
            continue
        size = int(header[2])
        if size <= core.BIGGEST:
            texts[path] = output[at:at + size].decode("utf-8", errors="replace")
        at += size + 1
    return texts


def _shape(address: str) -> str:
    """An address without the names of its variable parts: /funds/{cd}, /funds/:cd, and /funds/${cd} are the same."""
    parts = [("{}" if part.startswith((":", "{", "$")) or "${" in part else part)
             for part in address.split("?")[0].strip("/").split("/")]
    return "/".join(parts)


def _same_address(route: str, text: str) -> bool:
    if route == text:
        return True
    one, other = route.split("/"), text.split("/")
    size = min(len(one), len(other))
    return size >= 2 and one[-size:] == other[-size:]


def line_of(path: str, symbol: Symbol, folder: str = "") -> str:
    shown = posixpath.relpath(path, folder) if folder and path != folder else path
    return f"{shown}:{symbol.line} {symbol.name}{symbol.signature}" + (f" — {symbol.doc}" if symbol.doc else "")


def overview(found: Map) -> list[str]:
    lines = [f"{area}: {count} public names in {files} files" for area, (count, files) in found.areas().items()]
    for kind, files in found.unread().items():
        lines.append(f"not read ({kind}): {len(files)} files, for example {', '.join(files[:3])}")
    return lines or ["no Python, JavaScript, or TypeScript file"]


def listing(found: Map, place: str) -> list[str]:
    files = found.under(place)
    lines = [line_of(path, symbol) for path, held in files.items() for symbol in held.symbols]
    lines += [f"{path}: not read ({held.unread})" for path, held in files.items() if held.unread]
    return lines or [f"no public name under {place}"]


def _areas_of(found: Map, scope: list[str]) -> list[str]:
    """The areas that the planned files of a task are in. A pattern that fits no file yet names its fixed folder."""
    areas = []
    for item in scope:
        hits = [path for path in found.files if matches(path, item)]
        if not hits:
            fixed = item.split("*")[0].rstrip("/")
            fixed = fixed if item.endswith("/**") or "*" in item else posixpath.dirname(fixed)
            hits = [fixed + "/x"] if fixed else []
        areas += [found.area(path) for path in hits]
    return list(dict.fromkeys(areas))


def shown_map(found: Map, scope: list[str], most: int = MOST) -> list[str]:
    """The `map` lines of `akasha start`: the public names of the areas of the scope, in at most `most`
    characters. Over that, one line for each file, and the output says so."""
    lines = []
    left = most
    for area in _areas_of(found, scope):
        files = found.under(area)
        count = sum(len(held.symbols) for held in files.values())
        if not count:
            continue
        head = f"map — {area}: {count} public names in {len(files)} files · the code as it is now, not a model"
        full = [f"  {line_of(path, symbol, area)}" for path, held in files.items() for symbol in held.symbols]
        if sum(len(line) + 1 for line in full) > left:
            full = [f"  {posixpath.relpath(path, area)}: {len(held.symbols)} public names"
                    for path, held in files.items() if held.symbols]
            head += " · shortened to one line for each file"
            if sum(len(line) + 1 for line in full) > left:
                full = []
        lines += [head, *full]
        left -= sum(len(line) + 1 for line in full)
    if lines:
        lines.append("  `akasha map <folder>` shows each name · `akasha find <words>` searches names and descriptions")
    return lines


def verbs(found: Map, place: str = "") -> Counter:
    """The first word of each public function under a place."""
    return Counter(_words(symbol.name)[0] for held in found.under(place).values() for symbol in held.symbols
                   if symbol.kind == "function" and _words(symbol.name))


def usual_words(found: Map, area: str) -> list[str]:
    """What the names of nearby code tell about each kind of work, for the `names` line: the usual word of the area
    (three functions or more, one word for 80% of them), else of the repository (15 or more, 80%), else that the
    count alone shows no usual word, with the count as a fact. Akasha never calls the names mixed, and never tells
    to make one word of them: words of one group can mean different work."""
    here, everywhere = verbs(found, area), verbs(found)
    lines = []
    for work, words in WORK.items():
        near = {word: here[word] for word in words if here[word]}
        total = sum(near.values())
        if not total:
            continue
        top, most = max(near.items(), key=lambda item: item[1])
        counted = ", ".join(f"{word}_ {count}" for word, count in sorted(near.items(), key=lambda item: -item[1]))
        if total >= 3 and most * 5 >= total * 4:
            lines.append(f"{area}: the usual word for {work} here is {top}_ ({most} of {total})")
            continue
        far = {word: everywhere[word] for word in words if everywhere[word]}
        whole = sum(far.values())
        far_top, far_most = max(far.items(), key=lambda item: item[1])
        if total < 3 and whole >= 15 and far_most * 5 >= whole * 4:
            lines.append(f"{area}: the usual word for {work} in the repository is {far_top}_ ({far_most} of {whole})")
        elif total >= 3:
            lines.append(f"{area}: the count alone shows no usual word for {work} here ({counted}): one word for "
                         "the same work; when the work differs, the name shows the difference")
        else:
            lines.append(f"{area}: {work} here is named {counted}")
    return lines


def _sheet_lines(team: Team, tree: Path, found: Map, scope: list[str], title: str = "") -> list[str]:
    """The place of the task on the map of the product: the sheet of each area of the scope, and where the whole
    map is. [] before the map is drawn."""
    from akasha import sheets
    files = found.listed
    if not sheets.drawn(team, files):
        return []
    selected = _areas_of(found, scope)
    needed = {sheets.place(area) for area in selected}
    held = sheets.read(team, tree, [path for path in files if path in needed])
    areas = sheets.areas_of(team, files)
    lines = []
    for area in selected:
        sheet = held.get(area)
        if sheet is None:
            lines.append(f"area — {area}: not on the map. New code goes into the area that keeps that work: `akasha "
                         "map` shows each area. A new area needs a sheet (area.toml) with its purpose")
            continue
        uses = ", ".join(sheets.short(sheets.resolve(name, areas) or name, areas) for name in sheet.uses) or "none"
        lines.append(f"area — {area}: {sheet.purpose} · uses {uses}"
                     + (f" · writes {', '.join(sheet.tables)}" if sheet.tables else ""))
        terms = {word for word in query_words(title) if len(word) > 1} | korean_stems(title)
        decisions = sorted(sheet.decisions, key=lambda s: -sum(t in s.casefold() for t in terms))
        if len(decisions) > 3:
            lines.append(f"{len(decisions) - 3} other area decisions · see {sheets.place(area)}")
        lines += [f"decision — {area} · {' '.join(item.split())}" for item in decisions[:3]]
    return lines + ["area — `akasha map` shows the whole map: each area with what it keeps. Code that belongs to "
                    "another area goes there, and a use of an area that the sheet does not name needs its name in "
                    "`uses`"]


def start_lines(team: Team, tree: Path, keep: Path | None, scope: list[str], title: str = "",
                *, graph: core.Graph | None = None, collect: bool = False, review: bool = False):
    """Structured evidence for a worker or reviewer. The final caller owns the length budget."""
    from akasha import definitions, knowledge, naming, reuse
    from akasha.context import ContextItem, render
    found = Map(tree, team, keep, graph=graph)
    items, candidates = reuse.definition_matches(found, scope, title)
    targets = scope or [definitions.split(ref)[0] for item in items for ref in item.implementation]
    if not targets and title:
        targets = list(dict.fromkeys(path for path, _ in found.find(title.split())[:3]))
    files = [path for path in found.listed if any(matches(path, item) for item in targets)] + list(targets)
    roles = ("plan", "review") if review else ("plan", "build")
    guides = list(dict.fromkeys(item for step in roles for item in team.guides.get(step, ())))
    policy = [f"guides — {' · '.join(guides)}"] if guides else []
    policy += reuse.guidance(found, files)
    risks = [p for p in files if any(matches(p, pat) for pat in team.risk_paths + team.core_paths)]
    if risks:
        policy.append("protected paths — " + ", ".join(dict.fromkeys(risks)))
    output = [ContextItem("policy", line, 0, "akasha.toml", required=True) for line in policy]
    areas = _areas_of(found, targets)
    compact = sum(len(held.symbols) for area in areas for held in found.under(area).values()) > 10
    evidence = reuse.collect_evidence(found, title, targets, items) if title or compact else []
    hints = [*targets, *(v.source_ref for v in evidence if v.kind == "test" and not v.group)]
    linked = knowledge.lookup(found, title, scope, task=collect, hints=hints)
    output += [ContextItem("knowledge", line, 0 if i < 2 else 1, knowledge.ROOT)
               for i, line in enumerate(linked)]
    # A verified implementation and test already provide the entry point the fallback looks for.
    has_source = any(line.startswith("knowledge candidate —") for line in linked)
    output += [item for item in evidence if item.kind != "fallback" or not has_source]
    output += [ContextItem("definition", line, 1, definitions.FILE) for line in reuse.definition_lines(items)]
    if candidates:
        output += [ContextItem("tentative", line, 3) for line in reuse.definition_lines(candidates, tentative=True)]
    lines = _sheet_lines(team, tree, found, targets, title)
    lines += naming.lines(files)
    for area in areas[:2]:
        lines += [f"names — {line}" for line in usual_words(found, area)[:1 if compact else 3]]
    if compact:
        lines.append("map — akasha map <folder> shows all names · akasha find <words> expands matches")
    elif not (title and len(areas) == 1 and areas[0] in found.files):
        lines += shown_map(found, targets)
    screens = [path for path in files if path.endswith((".tsx", ".jsx"))
               or any(matches(path, item) for item in team.screen_paths)]
    parts = found.shared_parts()[:5] if screens else []
    if parts:
        lines.append("parts — found: " + " · ".join(f"{path} ({users} files in {areas} other areas import this "
                                                    "file)" for path, users, areas in parts)
                     + ". The count is how far a change reaches, not a model to follow")
    output += [ContextItem("guide", line) for line in lines]
    return output if collect else render(output)
