"""Read and plan setup files before either the checkout or GitHub is changed."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path

from akasha import claude, codex, config, github, repo, source, version

# SHA-256 of the LF templates in the public tags (git show vX:akasha/templates/<file>).
# Before 2.0.2 the installer included a release pin. Only allow pins from that template's lifetime.
_PINNED = {
    github.CHECK_FILE: {
        "7ef0ac1d2fef80e997097226253d127b813d4e7a77a8669cb8e4bd649e56b710": ("1.0.0", "1.1.0", "1.1.1", "1.1.2"),
        "65028f3c07d9a07fb2a0dfe0b93972694ca902cae29423eb48cef331def8b85b": ("1.1.3", "1.1.4", "1.1.5"),
        "a11835d411fc51f1311922675a5323a8a0437aaef4578593700fcd87daf86bc4": ("2.0.0", "2.0.1"),
    },
    github.WATCH_FILE: {
        "a087eb886df0b870527b784af27c5fc2869b47f68e4b541586c6af670d2d0864": (
            "1.0.0", "1.1.0", "1.1.1", "1.1.2", "1.1.3", "1.1.4", "1.1.5"),
        "72ff08403a04a748e4fdb60f34156733330ad5781fe7b116b46ac88708b85c88": ("2.0.0", "2.0.1"),
    },
}
_V202 = {
    github.CHECK_FILE: "d1b5b5064e93d33e2d5273f67dbbc99a06f2abebc09a28c2abf66c9f566ff39f",
    github.WATCH_FILE: "898b9a4067bdac55484a33d406a7edf06a83dce9c8cfab59aac848150d538fa2",
}
_LOCAL = {"GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"}


def _example(text: str) -> str:
    """Ignore just the three numeric fields of the installation error's example, never an actual pin."""
    return re.sub(r'(?m)^(              echo "::error::akasha\.toml has no \[team\] version such as )'
                  r'[0-9]+\.[0-9]+\.[0-9]+(?=, so the server cannot install Akasha:)', r'\g<1>2.0.2', text)


def _legacy_workflow(name: str, old: str, team: config.Team) -> bool:
    """Undo only the exact substitutions of setup. A header or a matching install step is insufficient."""
    if any(mark in old for mark in (github.RUNS_ON_MARK, github.PYTHON_MARK, github.SOURCE_MARK)):
        return False
    pin = re.search(re.escape(source("")) + r'([0-9]+\.[0-9]+\.[0-9]+)}"', old)
    # The 1.x watch had a fixed runner and Python, so compare both lines verbatim in that case.
    if not (name == github.WATCH_FILE and pin and pin[1].startswith("1.")):
        old = old.replace(f"    runs-on: {github.runs_on(team.runs_on)}\n", f"    runs-on: {github.RUNS_ON_MARK}\n")
        old = old.replace(f'          python-version: "{team.python}"\n',
                          f'          python-version: "{github.PYTHON_MARK}"\n')
    if pin:
        template = old.replace(source(pin[1]), github.SOURCE_MARK)
        return pin[1] in _PINNED[name].get(hashlib.sha256(template.encode()).hexdigest(), ())
    # From 2.0.2 through 2.1.1 the only change was the example in the error message.
    template = old.replace(source(""), github.SOURCE_MARK)
    return hashlib.sha256(_example(template).encode()).hexdigest() == _V202[name]


def _generated(name: str, old: str, team: config.Team) -> bool:
    expected = github.workflows(replace(team, server_rules="akasha"))[name]
    return _example(old) == _example(expected) or _legacy_workflow(name, old, team)


def _committed_team(root: Path, rev: str) -> config.Team | None:
    for name in config.PLACES:
        shown = repo.git(root, "show", f"{rev}:{name}", env=_LOCAL)
        if shown.returncode == 0:
            try:
                return config.parse(shown.stdout)
            except config.ConfigError:
                return None
    return None


def _previous_workflow(root: Path, name: str, old: str) -> bool:
    """The team may have committed new [ci] values separately, before rerunning setup."""
    last = repo.git(root, "rev-list", "-1", "HEAD", "--", name, env=_LOCAL)
    rev = last.stdout.strip()
    if last.returncode or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", rev):
        return False
    # The workflow and its settings must come from the same commit. A later manual edit is not evidence.
    shown = repo.git(root, "show", f"{rev}:{name}", env=_LOCAL)
    if shown.returncode or _example(shown.stdout) != _example(old):
        return False
    prior = _committed_team(root, rev)
    return prior is not None and _generated(name, old, prior)


def _read(root: Path, name: str) -> str | None:
    target = root / name
    if target.resolve() != root.resolve() / name or target.is_symlink():
        raise ValueError(f"{name} is a link or below a link")
    if any(parent.exists() and not parent.is_dir() for parent in target.parents if parent != root):
        raise ValueError(f"{name} has a file in place of a parent directory")
    if not target.exists():
        return None
    if not target.is_file() or target.stat().st_nlink != 1:
        raise ValueError(f"{name} is not a regular, unshared file")
    try:
        return target.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ValueError(f"cannot read {name}: {error}") from error


def _hooks(old: str | None) -> str | None:
    """Only the unmodified command groups installed by Akasha can be replaced safely."""
    new = codex.hooks_text(old)
    if not new or not old or not old.removeprefix(codex.BOM).strip():
        return new
    hooks = json.loads(old.removeprefix(codex.BOM)).get("hooks", {})
    for event, matcher in codex.EVENTS:
        for group in hooks.get(event, []):
            inner = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(inner, list) and any(codex._ours(item) for item in inner) \
                    and group != codex._hook(event, matcher):
                return None
    return new


def _settings(old: str | None) -> str | None:
    new = claude.settings_text(old)
    if not new or not old or not old.strip():
        return new
    data = json.loads(old)
    if data.get("enabledPlugins", {}).get(claude.PLUGIN, True) is not True:
        return None
    if claude.MARKETPLACE in data.get("extraKnownMarketplaces", {}):
        # Through 1.1.3 setup wrote no ref. Only 1.1.4 through 2.0.1 wrote a pinned entry here.
        place = data["extraKnownMarketplaces"][claude.MARKETPLACE]
        public = {"source": "github", "repo": claude.REPOSITORY}
        if place != {"source": public} and not any(place == {"source": dict(public, ref=ref)}
                                                   for ref in ("v1.1.4", "v1.1.5", "v2.0.0", "v2.0.1")):
            return None
    return new


class Files:
    """The snapshot also includes files that would not change. A reread detects concurrent edits."""

    def __init__(self, root: Path):
        self.root = root
        self.before: dict[str, str | None] = {}
        self.after: dict[str, str | None] = {}
        self.problems: list[str] = []

    def read(self, name: str) -> str | None:
        if name not in self.before:
            self.before[name] = _read(self.root, name)
        return self.before[name]

    def put(self, name: str, text: str | None) -> None:
        if self.read(name) != text:
            self.after[name] = text
        else:
            self.after.pop(name, None)

    def clients(self, wanted: str) -> None:
        for name in ("AGENTS.md", claude.INSTRUCTIONS):
            old = self.read(name) or ""
            if (codex.START in old or codex.END in old) and (
                    old.count(codex.START) != 1 or old.count(codex.END) != 1 or
                    old.index(codex.END) < old.index(codex.START)):
                self.problems.append(f"{name} has incomplete or duplicate Akasha markers")
                continue
            self.put(name, codex.agents_text(old, wanted) if name == "AGENTS.md" else codex.with_block(old, claude.RULES))
        for name, make in ((".codex/hooks.json", _hooks), (claude.SETTINGS, _settings)):
            new = make(self.read(name))
            if new is None:
                self.problems.append(f"{name} contains invalid or customized settings that Akasha cannot safely combine")
            else:
                self.put(name, new)
        old = self.read(claude.MARKET_FILE)
        pin = version._pin(old)
        if old is not None and (not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", pin) or old != claude.market_text(pin)):
            self.problems.append(f"{claude.MARKET_FILE} is not an unmodified Akasha marketplace")
        self.put(claude.MARKET_FILE, claude.market_text(wanted))

    def workflows(self, team: config.Team) -> None:
        """Check both files. A plain setup and --apply can each change who guards the branch."""
        for name in (github.CHECK_FILE, github.WATCH_FILE):
            old = self.read(name)
            if old is None or _generated(name, old, team):
                continue
            # Before the first config commit, an initial setup may have used the defaults.
            previous = _committed_team(self.root, "HEAD") or config.Team()
            if _generated(name, old, previous) or _previous_workflow(self.root, name, old):
                continue
            self.problems.append(f"{name} is not an unmodified Akasha workflow. Nothing was overwritten. "
                                 "Keep custom steps in a separate workflow and set the runner and Python in "
                                 "[ci] of akasha.toml. Restore the generated file or back it up outside "
                                 ".github/workflows, then preview with akasha setup --dry-run")

    def server(self, team: config.Team, name: str, text: str, rules: str) -> None:
        if rules != team.server_rules:
            text = config.with_value(text, "server", "rules", rules)
            team = replace(team, server_rules=rules)
            if config.parse(text) != team:
                raise ValueError("cannot change [server] rules without changing other team settings")
        self.put(name, text)
        for path, content in github.workflows(team).items():
            self.put(path, content)
        for path in github.leftovers(team):
            self.put(path, None)

    def check(self) -> None:
        if self.problems:
            raise ValueError("setup conflict: " + "; ".join(self.problems) + ". Keep the team files and resolve "
                             "the conflicts before running setup again.")
        for name, old in self.before.items():
            if _read(self.root, name) != old:
                raise ValueError(f"{name} changed during setup. Run setup again to recalculate the changes.")

    def preview(self) -> list[str]:
        lines = []
        for name, new in self.after.items():
            action = "delete" if new is None else "create" if self.before[name] is None else "modify"
            lines.append(f"{action} {name}")
        return lines or ["the files of Akasha are up to date"]

    def write(self, archive: str) -> list[str]:
        self.check()
        wrote = []
        for name, new in self.after.items():
            path = self.root / name
            if _read(self.root, name) != self.before[name]:
                raise ValueError(f"{name} changed during setup. Run setup again.")
            if new is None:
                path.unlink()
                wrote.append(f"{name} (removed: the team does not need it now)")
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(new, encoding="utf-8")
                wrote.append(name)
            if name == f"{archive}/.ignore" and repo.git(self.root, "add", "--sparse", "--", name).returncode:
                repo.git(self.root, "add", "--", name)
        return wrote
