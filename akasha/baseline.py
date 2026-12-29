"""Read-only setup observations. CI examples never become commands or team policy."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from akasha import config, langs, repo
from akasha.knowledge_format import ROOT, SCHEMA, regular, matches_schema


@dataclass(frozen=True)
class Observation:
    kind: str
    scope: str
    source_ref: str
    status: str
    action: str
    summary: str


# Restrict the preview to recognizable tool names. CI arguments can contain private values.
_TOOL = re.compile(r"^(?:python3? -m (?:unittest|pytest|ruff)|pytest|ruff check|(?:pnpm|npm|yarn) (?:run )?"
                   r"(?:test|lint|build)|go test|mvn test|gradle test)(?=\s|$)")


def _commands(path: str, lines: list[str]):
    """Read literal run steps and defaults at workflow or job scope. Never interpret scripts."""
    defaults, parents, group = {}, [], []
    step_indent = None
    job = ""

    def observations():
        directory = next((value for key, value, _ in group if key == "working-directory"),
                         defaults.get(job, defaults.get("", "")))
        for key, value, location in group:
            if key != "run":
                continue
            simple = _TOOL.match(value)
            if simple and re.fullmatch(r"[\w ./-]*", directory) and not directory.startswith("/") and not any(
                    token in directory + value for token in ("$", "&", "|", ";", ">", "<", "..", "`")):
                yield Observation("ci_check", directory, location, "candidate", "observe_only", simple[0])
            else:
                yield Observation("ci_check", "", location, "unverified", "defer", "inspect CI step")

    for n, line in enumerate(lines, 1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if step_indent is not None and indent <= step_indent:
            yield from observations()
            group.clear()
            step_indent = None
        while parents and indent <= parents[-1][0]:
            parents.pop()
        trail = [k for _, k in parents]
        if text.startswith("- ") and (not trail or trail[-1] == "steps"):
            step_indent = indent
        key, colon, value = text.removeprefix("- ").partition(":")
        if not colon:
            continue
        value = value.strip().strip("'\"")
        if trail == ["jobs"]:
            job = key
        if key == "working-directory" and trail[-2:] == ["defaults", "run"]:
            defaults[job if "jobs" in trail else ""] = value
        elif step_indent is not None and key in ("run", "working-directory") and indent <= step_indent + 2:
            group.append((key, value, f"{path}:{n}"))
        elif not value and step_indent is None:
            parents.append((indent, key))
    yield from observations()


def conflict(root: Path) -> str:
    path = root / ROOT
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)() or (path.exists() and not path.is_dir()):
        return f"{ROOT} is already occupied or linked"
    if path.is_dir() and any(path.iterdir()):
        try:
            file = root / SCHEMA
            if regular(root, SCHEMA) and file.stat().st_size <= 1_000_000 and \
                    matches_schema(file.read_text(encoding="utf-8")):
                return ""
        except (OSError, ValueError, RecursionError):
            pass
        return f"{ROOT} is already in use without the Akasha schema. Resolve the path before setup."
    return ""


def inspect_repository(root: Path, existing: config.Team | None) -> list[Observation]:
    result = []
    if problem := conflict(root):
        result.append(Observation("conflict", ROOT, ROOT, "conflict", "ask_admin", problem))
    listing = repo.git(root, "-c", "core.fsmonitor=false", "ls-files", "-z", env={"GIT_OPTIONAL_LOCKS": "0"})
    if listing.returncode:
        result.append(Observation("files", "", "Git index", "unverified", "defer", "tracked files unavailable"))
        return result
    files = [p for p in listing.stdout.split("\0") if p]
    for pack in langs.from_files(files):
        source = next((p for p in files if p.endswith(pack.extensions)), pack.manifests[0] if pack.manifests else "")
        result.append(Observation("language", "", source, "confirmed", "observe_only", pack.name))
    for path in files:
        if path in config.PLACES and existing is not None:
            result.append(Observation("policy", "", path, "confirmed", "auto_apply", "preserve team settings"))
        if path.endswith(("package.json", "pyproject.toml", "tsconfig.json", "go.mod", "pom.xml")):
            result.append(Observation("manifest", str(Path(path).parent.as_posix()), path, "confirmed",
                                      "observe_only", Path(path).name))
        if path.endswith(("AGENTS.md", "CLAUDE.md", "architecture.md")):
            result.append(Observation("guide", "", path, "candidate", "observe_only", "existing guide"))
        if path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml")) and regular(root, path):
            if (root / path).stat().st_size <= 256_000:
                lines = (root / path).read_text(encoding="utf-8", errors="replace").splitlines()
                result.extend(_commands(path, lines))
    return result


def summary(root: Path, team: config.Team, first: bool) -> list[str]:
    observations = inspect_repository(root, None if first else team)
    names = ", ".join(x.summary for x in observations if x.kind == "language")
    checks = ", ".join(team.required_checks)
    lines = ["Repository diagnosis · " + (names or "language unconfirmed"),
             "Proposed checks · " + checks if first else "Retain existing checks · " + checks,
             "Boundaries · configured" if team.boundaries else "Boundaries · not enforced (NOT_NEEDED)",
             "Official definitions · " + ("enabled" if team.definitions_on else "disabled"),
             "Area sheets · " + ("inspect configured areas" if team.core_areas else "optional, no draft required")]
    if not team.admins:
        lines.append("Administrator decision · confirm ownership and required permissions before applying")
    for item in observations:
        if item.kind == "ci_check":
            lines.append(f"CI {item.status} · {item.scope or '.'} · {item.summary} · {item.source_ref}")
        elif item.kind == "conflict":
            lines.insert(1, item.summary)
    output = []
    for line in lines:
        if len("\n".join(output + [line])) > 1140:
            output.append("More details in the source files")
            break
        output.append(line)
    return output
