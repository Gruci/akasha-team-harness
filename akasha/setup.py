"""The setup of a repository by an administrator, and the readiness of each person (doctor)."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from akasha import VERSION, checks, claude, config, github, langs, repo, version, work
from akasha.config import CONFIG_FILE, STATE_DIR, Team
from akasha.setup_files import Files
from akasha.task import all_local

NEXT_STEPS = ("Next: answer the questions of the setup in akasha.toml and run `akasha setup` again. An administrator "
              "of the GitHub repository runs `akasha setup --apply` on their computer. Then commit these files on a "
              "new branch, open a pull request, wait for its checks, and merge it.")
HOOK_SCRIPT = Path(__file__).resolve().parents[1] / "hook.sh"      # in the plugin: the hooks find Python with it
PERSONAL = (".claude/settings.local.json", "CLAUDE.local.md")      # the own agent settings of each person: not in git
NO_BRANCH = ("GitHub has no branch yet. Local setup can proceed. Initialize the default branch before "
             "applying GitHub settings, then run `akasha setup --dry-run` again.")


@dataclass(frozen=True)
class Choice:
    """The answers of an administrator at the first setup."""
    new: bool = False                      # a repository that starts now: the definitions and the structure guide
    stack: tuple[str, ...] = ()            # the languages, for example ("python", "typescript")
    areas: str = ""                        # the folder of one area, for example "domains/*"
    entries: tuple[str, ...] = ()          # the entry files of an area, for example ("api.py", "index.ts")


ARCHITECTURE = "docs/architecture.md"
TEMPLATES = Path(__file__).parent / "templates"


def _checks(packs: list) -> tuple[list[str], list[str]]:
    """The required checks of the packs and their tables: the tests and the lint of each language, each with the
    files of that language in only_when. A pull request without a file of a language does not run its checks; the
    first file of the language starts them."""
    required, tables = [], []
    for pack in packs:
        for kind, command in (("tests", pack.tests), ("lint", pack.lint)):
            if not command:
                continue
            name = kind if len(packs) == 1 else f"{pack.name}-{kind}"
            required.append(name)
            only = ", ".join(f'"{item}"' for item in pack.patterns)
            tables += ["", f"[checks.{name}]", f'command = "{command}"', f"only_when = [{only}]"]
    return required, tables


def first_config(root: Path, choice: Choice = Choice()) -> str:
    """The first akasha.toml: the person who sets up Akasha is the administrator, and the usual commands of each
    language of the repository are the checks. The administrator corrects them before the merge."""
    me = repo.me(root, cache=False) if repo.origin(root) else ""
    packs = langs.chosen(root, choice.stack)
    pack = packs[0] if packs else None
    admins = f'"{me}"' if me else ""
    folder = config.WORK_DIR                                     # Claude Code enters a work copy there without asking
    lines = ["# The team rules of Akasha. An administrator changes them with a pull request.", "",
             "[team]", f"admins = [{admins}]          # GitHub names: they set up and maintain Akasha, and help when "
             "the AI is stuck",
             "own_procedure = []      # GitHub names that keep the own procedure of the repository outside Akasha",
             f'version = "{VERSION}"' + " " * max(1, 24 - len(f'version = "{VERSION}"')) + "# the Akasha of the team: "
             "each computer, the CI, and the watch run only this version. An administrator changes it", "",
             "[risk]"]
    # The standard of a new repository is not for a task to change: the structure guide, and the rules of the lint
    kept = [ARCHITECTURE, *(item for each in packs for item in each.rules)] if choice.new else []
    lines += ["paths = [" + ", ".join(f'"{item}"' for item in kept) + "]" + " " * (3 if kept else 14)
              + '# for example ["db/**", "deploy/**"]: only an administrator changes them', "", "[checks]"]
    named, tables = _checks(packs)
    lines.append("required = [" + ", ".join(f'"{name}"' for name in ["secrets", *named]) + "]")
    if pack and pack.setup:
        lines.append(f'# setup = "{pack.setup}"    # prepares each new work copy, and runs in the check of Akasha')
    lines += tables
    lines += ["", "[ci]", '# required = ["build"]   # the checks of your own CI that GitHub must see pass, beside '
              "the check of Akasha", "", "[guides]",
              '# preview = ["docs/design.md"]       # team files that the AI reads before the preview']
    if choice.new:
        lines += [f'plan = ["{ARCHITECTURE}"]      # the AI reads the structure guide before each plan',
                  f'review = ["{ARCHITECTURE}"]    # and the AI that checks the plan judges the plan against it', "",
                  "[definitions]",
                  "on = true               # each business value and each feature for the outside has one "
                  "meaning: akasha.definitions.toml", ""]
        entries = ", ".join(f'"{choice.areas}/{name}"' for name in choice.entries)
        if choice.areas and choice.entries:
            lines += ["[core]", f'areas = ["{choice.areas}"]', "", "[boundaries.areas]",
                      f'private = ["{choice.areas}/**"]   # the files of an area', f"public = [{entries}]"
                      "   # are open to the outside only through these entries", ""]
        else:
            lines += ["# Answer with the administrator: which folder is one area, and which file is its entry? Then",
                      '# [core]', '# areas = ["domains/*"]', "# [boundaries.areas]",
                      '# private = ["domains/*/**"]', '# public = ["domains/*/api.py"]', ""]
        lines += ['# [pins]', '# policy = "all"        # each version of a library and of a base image is fixed, '
                  "once the package tool is chosen", ""]
    else:
        lines += ['# plan = ["docs/architecture.md"]    # ... before the plan, and the AI that checks the plan '
                  "reads them too", ""]
    if not choice.new:
        lines += ["# Optional area policy. Only on an administrator's request, set areas and run `akasha map --draft`: "
                  "it writes a", "# sheet (area.toml) for each area, and new code then goes into the area that keeps "
                  "that work.", '# [core]', '# areas = ["domains/*"]', "# [boundaries.areas]",
                  '# private = ["domains/*/**"]', '# public = ["domains/*/api.py"]', ""]
    lines += [
        "[size]", f"function = {config.SIZE_FUNCTION}          # lines of one function that a change makes or makes "
        "longer. 0: no limit",
        f"file = {config.SIZE_FILE}              # lines of one file of code: a longer file does not grow",
        f"task = {config.SIZE_TASK}             # lines of code that one task changes: a larger change goes in "
        "parts", "",
        "# [ops]                  # what a change needs to go live safely (the check ops)",
        '# migrations = ["db/migrations/**"]   # a new line there that removes a table or a column fails',
        '# env = [".env.example"]              # a new setting that this file does not name fails', "",
        "# [models]               # the model of each agent, when the team chooses one",
        '# work = "sonnet"        # akasha-worker: the preview, the plan, and the build',
        '# review = "opus"        # akasha-reviewer: never weaker than the worker', ""]
    lines += [
        "[work]", f'folder = "{folder}"' + " " * max(1, 22 - len(folder)) + "# the work copies of the tasks: a "
        "folder that git ignores",
        f'branch_prefix = "{config.BRANCH_PREFIX}"',
        f'records = "{config.RECORDS_DIR}"     # the records of a task in work: the preview, the plan, the '
        "summary. They are in the branch of the task",
        f'archive = "{config.ARCHIVE_DIR}"   # the landing moves the records of a merged task here, and they go '
        "into git. Choose both folders now: Akasha refuses a later change. The own checkers of the team skip "
        "them", ""]
    return "\n".join(lines)


def _ignored(root: Path, path: str) -> bool:
    return repo.git(root, "-c", "core.fsmonitor=false", "check-ignore", "-q", path,
                    env={"GIT_OPTIONAL_LOCKS": "0"}).returncode == 0


def _ignore(files: Files, team: config.Team) -> None:
    text = files.read(".gitignore") or ""
    made = [line for pack in langs.detect(files.root) for line in pack.ignore]
    wanted = list(dict.fromkeys([f"{STATE_DIR.as_posix()}/", f"{team.work_dir}/", *PERSONAL, *made]))
    missing = [line for line in wanted if line not in text.splitlines()
               and not (line.endswith("/") and _ignored(files.root, f"{line}x"))]
    if missing:
        files.put(".gitignore", text.rstrip("\n") + ("\n" if text.strip() else "") + "\n".join(missing) + "\n")


def record_notes(root: Path, team: config.Team) -> list[str]:
    """What stops the records of the tasks in this repository, with the fix: a rule of .gitignore that hides them
    from git, and a build of Docker that takes them in."""
    found = []
    for key, folder in (("records", team.records_dir), ("archive", team.archive_dir)):
        if _ignored(root, f"{folder}/a-task/plan.md"):
            found.append(f".gitignore hides [work] {key} ({folder}) from git, so the records of the tasks would not "
                         f"go into git. Add the line `!/{folder}/` after the rule that hides it (git names the rule: "
                         f"git check-ignore -v {folder}/a-task/plan.md), or choose another folder")
    ignore = root / ".dockerignore"
    if ignore.is_file():
        lines = {line.strip().strip("/") for line in ignore.read_text(encoding="utf-8", errors="replace").splitlines()}
        tops = {folder.split("/")[0] for folder in (team.records_dir, team.archive_dir, STATE_DIR.as_posix())}
        missing = sorted(top for top in tops if top not in lines and f"{top}/**" not in lines)
        if missing:
            found.append(f"note: .dockerignore does not leave out {', '.join(missing)}, so a build that copies the "
                         "repository takes the records of the tasks and the state of Akasha into the image. Add "
                         + ", ".join(f"`{top}/`" for top in missing))
    return found


def _archive_ignore(files: Files, team: config.Team) -> None:
    """Write <archive>/.ignore once: a search tool that reads .ignore files (ripgrep) skips the archive in a
    checkout that holds it, for example where a person turned the sparse rules off. Only the setup makes this file:
    a file that each landing changed would make the landings of one day conflict."""
    name = f"{team.archive_dir}/.ignore"
    if files.read(name) is None and repo.git(files.root, "cat-file", "-e", f"HEAD:{name}",
                                              env={"GIT_NO_LAZY_FETCH": "1"}).returncode:
        files.put(name, "# Akasha: the records of merged tasks are no input of a new task\n*\n")


def _standard(files: Files, choice: Choice) -> None:
    """The files of a repository that starts now: the empty list of the definitions, with a correct first example
    in its head, and the structure guide from its template. The AI writes no sentence of the guide: the rules are
    fixed text, and the administrator answers the blanks."""
    from akasha import definitions
    listed = definitions.place(files.root).relative_to(files.root).as_posix()
    if files.read(listed) is None:
        files.put(listed, definitions.HEAD)
    if files.read(ARCHITECTURE) is None:
        card = (TEMPLATES / "structure.md").read_text(encoding="utf-8")
        rules = card.split("\n\n", 2)[2].split("\n\nSources:")[0]
        entries = ", ".join(f"`{choice.areas}/{name}`" for name in choice.entries)
        text = (TEMPLATES / "architecture.md").read_text(encoding="utf-8").format(
            card=rules, areas=f"`{choice.areas}`" if choice.areas else "TODO", entries=entries or "TODO")
        files.put(ARCHITECTURE, text)


def open_answers(root: Path) -> int:
    """The blanks of the structure guide that still wait for an administrator."""
    try:
        return (root / ARCHITECTURE).read_text(encoding="utf-8", errors="replace").count("TODO")
    except OSError:
        return 0


def _prepare(root: Path, choice: Choice) -> tuple[Files, Team, str, str]:
    """Render the local changes once, including the files a different protection result could affect."""
    files = Files(root)
    name = config.place(root).relative_to(root).as_posix()
    text = files.read(name)
    if text is None:
        text = first_config(root, choice)
        if choice.new:
            _standard(files, choice)
    elif choice.new or choice.stack:
        raise ValueError(f"{name} is there already: --new and --stack are for the first setup. Change the "
                         "rules of the team in a task of an administrator")
    if not config.parse(text).version:
        text = config.with_value(text, "team", "version", VERSION)
    team = config.parse(text)
    _ignore(files, team)
    _archive_ignore(files, team)
    files.clients(team.version)
    files.workflows(team)
    files.server(team, name, text, team.server_rules)
    files.check()
    return files, team, name, text


def write_files(root: Path, choice: Choice = Choice()) -> list[str]:
    """Write just the team files, keeping the version the administrator pinned."""
    files, team, _, _ = _prepare(root, choice)
    return files.write(team.archive_dir)


def _preview(files: Files, team: Team, name: str, text: str, remote: bool) -> list[str]:
    """Only reads. In particular no fetch, login cache, Git index, sparse checkout, installers or scripts."""
    report = ["Dry run: no files or GitHub settings changed.", "Local setup:", *files.preview()]
    if not remote:
        return [*report, "GitHub: no GitHub origin, no remote changes."]
    try:
        rules, notes = github.preview(files.root, team)
    except (RuntimeError, PermissionError, ValueError) as error:
        raise RuntimeError("\n".join([*report, f"GitHub: {error}"])) from error
    files.server(team, name, text, rules)
    if files.preview() != report[2:]:
        report += ["Local files if run with --apply:", *files.preview()]
    return report + ["GitHub with --apply:", *notes]


def _empty_origin(root: Path, branch: str) -> bool:
    """A missing default branch is safe for first setup only when origin confirms it has no branches."""
    if not repo.fetch(root, branch).returncode:
        return False
    heads = repo.git(root, "ls-remote", "--heads", "origin", timeout=60)
    if heads.returncode == 0 and not heads.stdout.strip():
        return True
    raise RuntimeError(f"Could not fetch origin/{branch} to check for an existing team. "
                       "Check the default branch and access, then retry setup. No setup files or settings changed.")


def run(root: Path, apply: bool = False, choice: Choice = Choice(), *, dry_run: bool = False) -> list[str]:
    if apply and dry_run:
        raise ValueError("--dry-run and --apply cannot be used together")
    from akasha import baseline
    if problem := baseline.conflict(root):
        raise ValueError(problem)
    files, team, name, text = _prepare(root, choice)
    first, wanted = files.before[name] is None, team.version
    branch = repo.default_branch(root)
    slug = repo.origin(root)
    remote = bool(slug)
    report = []
    diagnosis = baseline.summary(root, team, first) if dry_run else []
    if remote and dry_run and repo.gh_json(root, "api", f"repos/{slug}/branches?per_page=1") == []:
        return [*diagnosis, "Dry run: no files or GitHub settings changed.", "Local setup:", *files.preview(), NO_BRANCH]
    empty = remote and first and not dry_run and _empty_origin(root, branch)
    if empty and apply:
        raise RuntimeError(NO_BRANCH)
    if remote and first and not dry_run and not empty and config.on_server(root, branch):
        return [f"{branch} on the server already uses Akasha. Do not set it up again: pull it, git pull origin "
                f"{branch}"]
    if remote and not dry_run:
        problem = version.release_problem(root, wanted)
        if problem:
            raise ValueError(problem)
    if apply:
        # Both outcomes must be representable before changing GitHub, even for a hand-edited TOML.
        files.server(team, name, text, "github" if team.server_rules == "akasha" else "akasha")
        files.check()
        rules, problems = github.apply(root, team)
        if problems:
            raise RuntimeError("\n".join(f"GitHub: {item}" for item in problems))
        files.server(team, name, text, rules)
        report.append(f"GitHub: server rules {rules}. " + ("GitHub stops a merge before the checks pass."
                      if rules == "github" else "Akasha merges after the checks on each computer, and the watch "
                      "reports changes that went around them."))
    elif remote and not empty and team.server_rules != "akasha":
        guarded = github.protected(root, team)
        if guarded is False:
            files.server(team, name, text, "akasha")
            report.append(f"GitHub does not protect {branch} now, so Akasha merges after its own examination, and "
                          "the watch reports a change that went around it. `akasha setup --apply` turns the "
                          "protection on where the plan of GitHub allows it.")
        elif guarded is None and files.before.get(github.WATCH_FILE) is not None:
            raise RuntimeError(f"Cannot confirm protection of {branch}. Kept the watch. Retry setup later.")
    if dry_run:
        return [*diagnosis, *_preview(files, team, name, text, remote)]
    try:
        changed = files.write(team.archive_dir)
    except (OSError, ValueError) as error:
        earlier = "GitHub settings were applied. " if apply else ""
        raise RuntimeError(f"{earlier}Local setup incomplete: {error}. Inspect the files and run setup again.") from error
    if first and choice.new:
        report += _new_notes(root, choice)
    report += [f"wrote {name}" for name in changed] or ["the files of Akasha are up to date"]
    team = config.load(root)
    report += record_notes(root, team)
    if not team.pins_policy:                          # an administrator answers once: [pins] policy
        found = pin_listings(root, team)
        if any(item.floating or item.unread for item in found):
            report += [f"versions — {item.line}" for item in found]
            report.append("versions — nothing fixes these versions: the same commit can install other things "
                          "on another day, and a deployment that goes back installs other versions than "
                          "before. Ask the administrator, and write the answer into akasha.toml: [pins] policy "
                          "= \"observe\" (known, and left), \"new\" (what is there stays, and no change adds "
                          "more), or \"all\" (each one is fixed; a raise of a version is then a task). A "
                          "library that others install keeps its ranges: choose \"observe\" there")
    note = work.leave_out(repo.main_root(root) or root, team.archive_dir)
    report += [note] if note else []
    if wanted != VERSION:
        report.append(f"The team uses Akasha {wanted}, and this computer runs {VERSION}: the files pin {wanted}, and "
                      f"the workflows and the agent instructions (AGENTS.md, CLAUDE.md, .codex/hooks.json) come from "
                      f"{VERSION}. After the merge each computer moves to {wanted} with `{version.UPDATE}`. When "
                      "`akasha doctor` then names old server rules, run `akasha setup` again in a task.")
    main = repo.main_root(root)
    in_task = main is not None and any(task.workcopy and Path(task.workcopy).resolve() == root.resolve()
                                       for task in all_local(main))
    if empty:
        report.append(NO_BRANCH)
    elif changed and in_task:
        report.append("Next: these files are in the work copy of the task. Run `akasha check <task>`, then land it.")
    elif changed:
        report.append(NEXT_STEPS if not apply else "Next: commit these files on a new branch, open a pull request, "
                      "wait for its checks, and merge it.")
    return report


def pin_listings(root: Path, team: config.Team) -> list:
    """The lists of libraries and the Dockerfiles of the checkout, with what floats in each (pins.py)."""
    from akasha import pins

    def read(path: str) -> str | None:
        try:
            return (root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    return pins.observe(repo.paths(root, team.record_roots + (team.work_dir,), others=True), read)


def _new_notes(root: Path, choice: Choice) -> list[str]:
    """What the administrator of a repository that starts now still answers."""
    packs = langs.chosen(root, choice.stack)
    notes = [f"new — {ARCHITECTURE} holds the rules of the structure and {open_answers(root)} blanks (TODO). Ask "
             "the administrator each one, and write the answers there: the AI writes no rule of its own. Only an "
             "administrator changes this file later"]
    if not (choice.areas and choice.entries):
        notes.append("new — the boundaries are not on yet: answer which folder is one area and which file is its "
                     "entry ([core] areas, [boundaries.areas]), or run the setup with --areas and --entries")
    if any(pack.name == "typescript" for pack in packs):
        notes.append("new — the package tool of TypeScript is pnpm: the checks run `pnpm install --frozen-lockfile`, "
                     "`pnpm test`, and `pnpm exec eslint .`. The first task with a package.json writes "
                     "`packageManager` there with one exact version of pnpm, and adds pnpm-lock.yaml: pnpm then runs "
                     "that version on each computer and on the CI. Each computer needs pnpm once (`npm install -g "
                     "pnpm`, or `corepack enable`)")
        notes.append("new — the lint of TypeScript needs a config of ESLint in the repository. Propose to the "
                     "administrator: @typescript-eslint/naming-convention, react/jsx-handler-names, and "
                     "complexity, in eslint.config.*")
    if any(pack.name == "python" for pack in packs):
        notes.append("new — the lint of Python is `ruff check --extend-select N` (the names). Ask whether the "
                     "team also wants the rule of complexity (C901): its limit is of the team, in ruff.toml")
    if not packs:
        notes.append("new — Akasha found no language. Name it: `akasha setup --new --stack python,typescript`, "
                     "else the repository starts without a test and a lint as required checks")
    notes.append("new — the first task that adds a library also adds the lock of its package tool. Propose "
                 "[pins] policy = \"all\" once the tool is chosen")
    return notes


def _tool(command: str) -> str:
    """The program of a command line, for example npm in `npm ci && npm run build`."""
    try:
        words = shlex.split(command.split("&&")[0])
    except ValueError:
        words = command.split()
    return words[0] if words else ""


def _python() -> tuple[bool, str]:
    """The Python that the hooks use. In the plugin, the hooks find it with hook.sh, which can differ from this one."""
    if not HOOK_SCRIPT.is_file():
        return sys.version_info >= (3, 11), f"Python {sys.version.split()[0]} (Akasha needs 3.11 or higher)"
    try:
        done = subprocess.run(["sh", str(HOOK_SCRIPT), "--python"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False, "sh, which runs the hooks (install Git; on Windows it brings Git Bash)"
    found = done.stdout.strip()
    return done.returncode == 0, (f"Python for the hooks: {found}" if done.returncode == 0 else
                                  "Python 3.11 or higher for the hooks (install it so that `py -3`, `python3`, or "
                                  "`python` finds it, then restart the agent app)")


def _check_ready(root: Path, name: str, check: config.Check | None, guide: bool) -> tuple[bool, str] | None:
    """Whether this computer can run a check of the team: its `ready` command passes, else its program is there."""
    where = " (follow [guides] join of akasha.toml)" if guide else ""
    if check and check.ready:
        status, detail = checks.shell(check.ready, root / check.cwd)
        last = detail.strip().splitlines()[-1][:120] if status != "PASS" and detail.strip() else ""
        return status == "PASS", f"the check {name} can run here{where}" + (f": {last}" if last else "")
    command = checks.command(check) if check else ""
    program = _tool(command)
    if program and program not in (".", "./") and not program.startswith(("./", ".\\")):
        if check and (target := _python_module(command)):
            interpreter, module = target
            if not _runs(interpreter[0]):
                return False, f"the program {interpreter[0]} of the check {name}{where}"
            ready = _module_ready(root / check.cwd, interpreter, module)
            return ready, f"the module {module} in {' '.join(interpreter)} for the check {name}{where}"
        return _runs(program), f"the program {program} of the check {name}{where}"
    return None


def _python_module(command: str) -> tuple[list[str], str] | None:
    """Recognize direct Python module checks. Do not replay arbitrary options or the check itself."""
    try:
        words = [item.strip('"\'') for item in shlex.split(command.split("&&")[0], posix=False)]
    except ValueError:
        return None
    if not words or not re.fullmatch(r"(?:python(?:\d+(?:\.\d+)?)?|py)(?:\.exe)?", Path(words[0]).name, re.IGNORECASE):
        return None
    prefix = [words[0]]
    if Path(words[0]).stem.lower() == "py" and len(words) > 1 and re.fullmatch(r"-3(?:\.\d+)?", words[1]):
        prefix.append(words[1])
    tail = words[len(prefix):]
    if tail[:2] == ["-X", "utf8"]:
        tail = tail[2:]
    if len(tail) > 1 and tail[0] == "-m" and all(part.isidentifier() for part in tail[1].split(".")):
        return prefix, tail[1]
    return None


def _module_ready(folder: Path, interpreter: list[str], module: str) -> bool:
    """Locate modules and package entry points without importing or running the target."""
    probe = """\
from importlib.machinery import PathFinder
import sys
path = None
parts = sys.argv[1].split('.')
for i in range(1, len(parts) + 1):
    name = '.'.join(parts[:i])
    spec = PathFinder.find_spec(name, path)
    if spec is None or (i < len(parts) and spec.submodule_search_locations is None):
        sys.exit(1)
    path = spec.submodule_search_locations
if path is not None and PathFinder.find_spec(name + '.__main__', path) is None:
    sys.exit(1)
"""
    try:
        result = subprocess.run([*interpreter, "-B", "-c", probe, module], cwd=folder, capture_output=True,
                                timeout=30, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _runs(program: str) -> bool:
    """True when the program is on PATH, and a Python also answers `--version`: the shortcut of the Microsoft Store
    named python is on PATH, but does not run. (`npm` is npm.cmd on Windows, and `go` has no `--version`.)"""
    found = shutil.which(program)
    if not found or Path(program).stem.lower() not in ("python", "python3", "py"):
        return bool(found)
    try:
        return subprocess.run([found, "--version"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _hook_programs(root: Path) -> list[str]:
    """The programs that the own hooks of the repository run first, for example python or node."""
    try:
        data = json.loads((root / claude.SETTINGS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    found = []
    for groups in (data.get("hooks") or {}).values() if isinstance(data, dict) else []:
        for group in groups if isinstance(groups, list) else []:
            for hook in (group.get("hooks") or []) if isinstance(group, dict) else []:
                program = _tool(str(hook.get("command") or "")) if isinstance(hook, dict) else ""
                if re.fullmatch(r"[A-Za-z][\w.-]*", program) and program not in ("sh", "bash", "echo", "cd"):
                    found.append(program)
    return list(dict.fromkeys(found))


GH_NEEDED = (2, 73)                # the first gh whose `pr edit` asks GitHub.com for no classic project (pr.OLD_GH)


def _gh_version(root: Path) -> list[tuple[bool, str]]:
    """The line of the doctor for the version of gh, and one for each pull request of a task here whose last update
    GitHub did not take. No line when gh does not tell its version."""
    from akasha import pr
    told = re.search(r"gh version (\d+)\.(\d+)(?:\.(\d+))?", str(repo.gh(root, "--version").stdout or ""))
    lines = []
    if told:
        number = tuple(int(part) for part in told.groups() if part is not None)
        needed = ".".join(str(part) for part in GH_NEEDED)
        good, shown = number[:2] >= GH_NEEDED, ".".join(str(part) for part in number)
        lines.append((good, f"gh {shown}" if good else
                      f"gh {shown} (Akasha needs {needed} or newer: an older gh cannot change a pull request on "
                      "GitHub.com, so no pull request shows the state of its task and no task lands. Update gh: "
                      "https://cli.github.com)"))
    for task in all_local(root):
        why = pr.refused(root, task) if task.number else ""
        if why:
            lines.append((False, f"GitHub did not take the last update of pull request #{task.number} of task "
                                 f"{task.id}.{why}"))
    return lines


def doctor(root: Path) -> list[tuple[bool, str]]:
    """What this person needs to work with Akasha in this repository, with the fix of each problem."""
    found: list[tuple[bool, str]] = [_python()]
    found.append((bool(shutil.which("git")), "git (install Git)"))
    named = repo.git(root, "config", "user.name").stdout.strip() and repo.git(root, "config", "user.email").stdout.strip()
    found.append((bool(named), "the name and the e-mail of git (git config --global user.name / user.email)"))
    has_gh = bool(shutil.which("gh"))
    found.append((has_gh, "GitHub CLI gh (install it: https://cli.github.com)"))
    slug = repo.origin(root)
    found.append((bool(slug), f"origin on GitHub ({slug or 'not GitHub'})"))
    if has_gh and slug:
        found += _gh_version(root)
        me = repo.me(root)
        found.append((bool(me), f"GitHub login ({me or 'run: gh auth login'})"))
        push = bool((github.repository(root).get("permissions") or {}).get("push"))
        found.append((push, "write access to the repository (else an administrator adds you as a collaborator)"))
    branch = repo.default_branch(root)
    if slug:
        fetched = repo.fetch(root, branch)
        error = fetched.stderr.strip().splitlines()[-1][:160] if fetched.returncode and fetched.stderr.strip() else ""
        found.append((fetched.returncode == 0, f"git can read {branch} from origin" + (
            f" ({error}; a login problem: gh auth setup-git; a certificate problem: see [guides] join)" if error
            else "")))
    found += [(_runs(program), f"the program {program} that the own hooks of the repository run (install it, and put "
               "it first on PATH)") for program in _hook_programs(root)]
    if repo.git(root, "ls-files", "--error-unmatch", ".claude/settings.local.json").returncode == 0:
        found.append((False, "the personal settings .claude/settings.local.json are in git, so each teammate gets "
                             "them (an administrator removes them from git: git rm --cached)"))
    if not config.on_server(root, branch) and not config.place(root).is_file():
        found.append((False, f"{CONFIG_FILE} (an administrator sets up Akasha first: `akasha setup` writes it)"))
        return found
    try:
        team = config.shared(root, branch)
    except config.ConfigError as error:
        return found + [(False, f"{CONFIG_FILE}: {error}")]
    if team.version:
        differs = version.mismatch(team.version, root=root) or version.other_patch(team.version, root=root)
        found.append((not differs, differs or f"Akasha {VERSION}, the version of the team"))
        if team.unknown and team.version == VERSION:
            found.append((False, f"{CONFIG_FILE} has {', '.join(team.unknown[:3])}, which Akasha {VERSION}, the "
                                 "version of the team, does not know (an administrator removes them, or raises "
                                 "[team] version)"))
    elif team.unknown:
        found.append((False, f"Akasha is older than {CONFIG_FILE}, which has {', '.join(team.unknown[:3])} (update "
                             f"the plugin: {version.REFRESH})"))
    for name in team.required_checks:
        ready = _check_ready(root, name, team.checks.get(name), "join" in team.guides)
        found += [ready] if ready else []
    found += [(note.startswith("note:"), note) for note in record_notes(root, team)]
    main = repo.main_root(root) or root
    note = work.leave_out(main, team.archive_dir)     # a checkout that nobody set up leaves the archive out now
    if note:
        found.append((True, f"note: {note}"))
    elif not work.is_sparse(main) and repo.git(main, "cat-file", "-e", f"HEAD:{team.archive_dir}").returncode == 0:
        found.append((True, f"note: this checkout holds the archive of the merged tasks ({team.archive_dir}): each "
                            "search of a session finds their records. To leave it out: git sparse-checkout set "
                            f"--no-cone '/*' '!/{team.archive_dir}/'"))
    admin = bool(slug) and github.is_admin(root)
    if admin:
        problems = github.status(root)
        found += [(False, f"server: {item}") for item in problems] or [(True, "server rules of the team")]
    if slug and has_gh:                               # a notice, not a problem: each person sees what holds a merge
        guarded = github.protected(root, team)
        if guarded is True:
            found.append((True, f"GitHub stops a merge into {branch} before the checks of the team pass"))
        elif guarded is False:
            watch = ", and the watch reports a merge that went around them" if team.server_rules == "akasha" else ""
            found.append((True, f"note: GitHub does not protect {branch}. The rules hold for a merge through "
                                f"`akasha land`{watch}. Two computers that merge at the same moment can merge the "
                                "second task without its checks on the first: the line of the landings makes it "
                                "rare, and only the protection of GitHub stops it"))
    blanks = open_answers(root)
    if blanks and ARCHITECTURE in team.guides.get("plan", ()):
        found.append((True, f"note: {ARCHITECTURE} has {blanks} blanks (TODO) that wait for an administrator: "
                            "the AI follows the structure guide, and has nothing to follow there"))
    from akasha import report
    tracked = repo.paths(root, team.record_roots + (team.work_dir,))
    found += [(True, f"note: {line.removeprefix('observed — ')}") for line in report.unchecked(team, tracked)]
    if not team.pins_policy:                          # each person sees it, until an administrator answered
        from akasha import pins
        said = pins.notice(pin_listings(root, team))
        if said:
            found.append((True, f"note: {said}"))
    if admin and team.required_checks == ("secrets",):
        found.append((True, "note: the only required check is secrets. Put the tests, the lint, and the type check of "
                            f"the team in [checks] required of {CONFIG_FILE}: then each person and each agent engine "
                            "runs the same checks, on the computer and on the server. For a check that the CI of the "
                            "team runs on GitHub already, add server = false to its table: then only the computers "
                            "run it, before the push"))
    if admin and "work" not in team.models:
        found.append((True, "note: no model is named for the work of a task ([models] work): the akasha-worker "
                            "agent then runs on the model of each main session, also on the most costly one, and "
                            f"can be stronger than the reviewer. Name one in {CONFIG_FILE}, for example work = "
                            "\"sonnet\" with review = \"opus\": keep the reviewer as strong as the worker or stronger"))
    if admin:
        found += [(True, f"note: {said}") for said in script_notes(root, team, tracked)]
    return found + product_notes(root, team, tracked)


def script_notes(root: Path, team: Team, tracked: list[str]) -> list[str]:
    """What an administrator of a repository with TypeScript or JavaScript still decides: ESLint as a required
    check, and pnpm at one version as the package tool. They are the defaults of Akasha for a new repository, and
    notes for a repository that has code: nothing stops."""
    from akasha import core, report
    notes = []
    if any(path.endswith(core.JS) for path in tracked):
        has_config, wired = report.eslint(team, tracked)
        if not (has_config and wired):
            what = " and ".join(([] if has_config else ["the repository has no config of ESLint (eslint.config.*)"])
                                + ([] if wired else ["no required check runs ESLint"]))
            notes.append(f"{what}: ESLint is the lint of Akasha for TypeScript and JavaScript. Add its config, and a "
                         f"check with `pnpm exec eslint .` to [checks] required of {CONFIG_FILE}, with these files in "
                         "only_when")
    tool = report.package_tool(root, tracked)
    if tool:
        notes.append("pnpm at one version is the package tool of Akasha for TypeScript and JavaScript — "
                     + "; ".join(tool) + ". Write `packageManager` into the package.json with one exact version "
                     "(`pnpm@<version>`) and keep pnpm-lock.yaml in git: pnpm then runs that version on each "
                     "computer and on the CI, and `pnpm install --frozen-lockfile` installs what the lock holds")
    return notes


def product_notes(root: Path, team: Team, tracked: list[str]) -> list[tuple[bool, str]]:
    """What the checks of the product cannot hold yet in this repository (product.py): a note for each one, with
    what an administrator does about it. They are notes: a team turns each rule on when it is ready."""
    from akasha import githooks, hooks, sheets
    found = [(True, said if on else f"note: {said}") for on, said in githooks.state(root, hooks.command())]
    notes = []
    if not team.core_areas:
        notes.append(f"the product has no map: {CONFIG_FILE} names no areas. Name the folder of one area ([core] "
                     "areas, for example \"domains/*\"), then run `akasha map --draft` in a task: new code then goes "
                     "into the area that keeps that work")
    elif not sheets.drawn(team, tracked):
        notes.append("the map of the product is not drawn: no area has a sheet (area.toml). An administrator runs "
                     "`akasha map --draft` in a task and corrects each purpose")
    if team.core_areas and not team.boundaries:
        notes.append("the areas have no boundary: any file imports any file of another area. Name the entry of an "
                     "area in [boundaries.areas] (private, public)")
    real = [name for name in team.required_checks if name in team.checks and team.checks[name].kind == "integration"]
    if team.data_paths and not real:
        notes.append("no required check runs against a real store: a change of the files of [preview] data is proven "
                     "only by tests that never run its queries. Mark such a check with kind = \"integration\" in "
                     "[checks.<name>]")
    if team.deploy_workflow and not team.deploy_verify:
        notes.append("nothing examines the product after a deployment: [deploy] verify is a command that passes when "
                     "the change works live, for example a request to the health address")
    if not (team.size_function or team.size_file or team.size_task):
        notes.append("each limit of [size] is off: a function, a file, and a task can grow without a signal")
    return found + [(True, f"note: {said}") for said in notes]
