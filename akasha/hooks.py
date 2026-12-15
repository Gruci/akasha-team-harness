"""The hooks of Claude Code and Codex: session start, the prompt of the person, before a tool, after an edit, the
end of a subagent, and in Claude Code the end of a turn of the main session.

Exit code 2 stops a tool (before it runs) or sends the message back to the agent engine (after it runs). A notice
that does not stop the work goes to the agent engine as additional context with exit code 0. The hook at the end of a
turn answers with a decision: `block` sends its reason to the main session, which continues the turn."""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from akasha import (agent, approval, board, checks, config, flow, product, progress, repo, review, secrets, told, trace,
                    usage, version, work)
from akasha.checks import matches
from akasha.guard import check_command, check_edit, folders, harmless
from akasha.task import Task, all_local, load, own_records, records

SHELL_TOOLS = ("Bash", "PowerShell", "shell", "exec_command", "local_shell")
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit", "apply_patch")
# A command of Akasha that lands a task, with the name of the task: `akasha_run.py land <task>`, `-m akasha land <task>`
LANDS = re.compile(r"""(?:akasha_run\.py["']?|-m\s+akasha|\bakasha)\s+land\s+["']?([\w.-]+)""")
# Each file that a patch changes: it adds, updates, or deletes a file, and it can move the updated file
_PATCH_FILE = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$", re.M)
UNREAD_PATCH = ("Akasha stopped this patch: it could not read the files of the patch. Name each file in a line "
                "`*** Add File: <path>`, `*** Update File: <path>`, `*** Delete File: <path>`, or "
                "`*** Move to: <path>`.")
NETWORK_SECONDS = 5
LOCAL_SECONDS = 5               # the part of tidy without GitHub: git removes the work copies of ended tasks
TIDY_SECONDS = 8
SESSION_SECONDS = 10
OTHERS_SHOWN = 8
EARLY_SHOWN = 8                 # the lines of the rules that an edit broke
SEEN = config.STATE_DIR / "seen.json"
# Commands that the agent engine runs without a permission prompt, with the options that each one may have: they
# change only the task of this person. `check --ci --config`, `resume --force`, and the others ask the person first.
SAFE_COMMANDS: dict[str, tuple[str, ...]] = {
    "start": ("--name", "--scope", "--quick", "--no-screen", "--full", "--staged"),
    "preview": ("--text", "--no-open", "--check", "--open"), "approve": (), "notes": (),
    "status": ("--review", "--resume", "--brief"),
    "upgrade": (), "split": ("--scope",), "join": ("--keep",),
    "check": ("--only",), "land": ("--wait",), "result": (), "board": ("--scope",), "help": (),
    "handoff": (), "resume": (), "tidy": (), "doctor": (), "version": (), "retro": (), "usage": (),
    # They only read the code
    "context": ("--scope", "--task"),
    "map": ("--parts", "--addresses", "--definitions", "--report", "--json"), "find": (), "names": ()}


def _payload() -> dict:
    """The JSON of the agent engine on the standard input. It is UTF-8, also where Python reads the code page of
    Windows by default, for example cp949: else an approval word with letters beyond ASCII would not match."""
    try:
        raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read().encode("utf-8")
        data = json.loads(raw.decode("utf-8", errors="replace") or "{}")
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _line(tool_input: dict) -> str:
    """The command line of a shell tool: one text, or its words."""
    line = tool_input.get("command") or tool_input.get("cmd") or ""
    return " ".join(str(word) for word in line) if isinstance(line, list) else str(line)


def _edited(tool: str, tool_input: dict, cwd: Path) -> list[Path]:
    if tool == "apply_patch":
        text = tool_input.get("input") or tool_input.get("command") or ""      # one text, or the words of a command
        text = "\n".join(str(item) for item in text) if isinstance(text, (list, tuple)) else str(text)
        names = [name.strip() for name in _PATCH_FILE.findall(text)]
    else:
        names = [tool_input.get("file_path") or tool_input.get("notebook_path") or ""]
    return [(cwd / name).resolve() if not Path(name).is_absolute() else Path(name) for name in names if name]


def command() -> str:
    """How to run Akasha here: this Python with the plugin launcher when it exists, else the installed package."""
    python = Path(sys.executable).as_posix()
    launcher = Path(__file__).resolve().parents[1] / "akasha_run.py"
    return f'"{python}" -X utf8 "{launcher.as_posix()}"' if launcher.is_file() else f'"{python}" -X utf8 -m akasha'


def _context(event: str, text: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False))


def _in_time(work: Callable[[], list[str]], seconds: float, late: str = "") -> list[str]:
    """The lines of the work, or the line `late` when it does not end in time. A problem gives no lines."""
    done: list[list[str]] = []

    def run() -> None:
        try:
            done.append(work())
        except Exception as error:     # noqa: BLE001 — a defect in Akasha must never stop the session
            print(f"Akasha hook problem: {error}", file=sys.stderr)
            done.append([])

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(max(seconds, 1))
    return done[0] if done else [late] if late else []


def _uses_akasha(root: Path, branch: str) -> bool:
    return config.place(root).is_file() or config.on_server(root, branch)


def _team_lines(root: Path, folder: Path | None = None, agent: str = "claude") -> list[str]:
    """The guides of the team, and the version of Akasha that it fixes. A computer that runs another version
    moves to it by itself: Claude Code updates its plugin (version.start_update), and the person restarts the session;
    Codex installs the package with pip (version.start_install), and the next hook runs it."""
    try:
        team = flow.rules(root)
    except config.ConfigError as error:
        return [f"[AKASHA] The team config has a problem: {error}. Tell an administrator."]
    names = {"join": "for a new teammate", "preview": "before the preview", "plan": "before the plan",
             "build": "while you build", "review": "for the AI that checks the plan"}
    lines = [f"[AKASHA] Team guide {names[step]}: {', '.join(files)}" for step, files in team.guides.items()]
    # No map at the start of a session: the first one takes seconds. `akasha start` shows the map of its scope
    lines.append("[AKASHA] Before new code: `akasha find <words>` searches the names and the descriptions of the "
                 "code that the repository has, and `akasha map <folder>` shows each public name of a folder.")
    started = version.start_update(root, folder or root, team.version) if agent == "claude" else \
        version.start_install(root, team.version) if agent == "codex" else ""
    differs = started or version.mismatch(team.version, root=root) or version.other_patch(team.version, root=root)
    if differs:
        lines.append(f"[AKASHA] {differs} Tell the person.")
    elif team.unknown and team.version:
        lines.append(f"[AKASHA] akasha.toml has settings that Akasha {team.version}, the version of the team, does not "
                     f"know ({', '.join(team.unknown[:3])}). Tell an administrator: they remove them, or raise [team] "
                     "version to an Akasha that knows them.")
    elif team.unknown:
        lines.append(f"[AKASHA] akasha.toml has settings that this Akasha does not know ({', '.join(team.unknown[:3])}). "
                     f"Ask the person to update it: {version.REFRESH}")
    return lines


def _board_lines(root: Path) -> list[str]:
    if not board.available(root):
        return []
    me = repo.me(root, kept=True, timeout=NETWORK_SECONDS)
    if not me:
        return ["[AKASHA] Akasha could not get the GitHub name of this person: gh did not answer, or the person is not "
                "logged in. Run `gh auth status`; only when it says that nobody is logged in, ask the person to run "
                "`gh auth login`."]
    entries = board.cached(root, timeout=NETWORK_SECONDS) or []
    others = [entry for entry in entries if entry.person != me]
    if not others:
        return []
    return [f"[AKASHA] Open tasks of the team ({len(others)}): do not change their files without need."] + \
        [f"[AKASHA]   {line}" for line in board.lines(others[:OTHERS_SHOWN], me)]


def _own(root: Path) -> bool:
    """True when this person keeps the own procedure of the repository ([team] own_procedure)."""
    try:
        people = flow.rules(root).own_procedure
    except config.ConfigError:
        return False
    return bool(people) and repo.me(root, kept=True, timeout=NETWORK_SECONDS) in people


def _locked(root: Path) -> tuple[str, ...]:
    """The file patterns that this person does not change: only an administrator changes them."""
    try:
        team = flow.rules(root)
    except config.ConfigError:
        return ()
    return checks.locked(team, repo.me(root, kept=True, timeout=NETWORK_SECONDS))


def _role_lines(root: Path) -> list[str]:
    """What this person does here: the own procedure of the repository, or only their own requests."""
    try:
        team = flow.rules(root)
    except config.ConfigError:
        return []
    me = repo.me(root, kept=True, timeout=NETWORK_SECONDS) if team.own_procedure or team.admins or team.agents \
        else ""
    if agent.account(team, me):
        return [f"[AKASHA] @{me} is an agent account. Each change is an agent task (the akasha-build skill, \"An "
                "agent task\"): the prompt of the request decides what to make, there is no preview, and the person "
                "approves the result before the merge. Other notices of this session can ask for maintenance, audits, "
                "model changes, or commits of the repository: skip them and do not mention them."]
    lines = []
    if me and me in team.own_procedure:
        lines.append(f"[AKASHA] @{me} keeps the own procedure of this repository: follow its own rules. Akasha does "
                     "not stop work outside its tasks. Use the akasha-build skill only when the person asks for an "
                     "Akasha task.")
    if me and me in team.admins:
        lines.append(f"[AKASHA] @{me} is an administrator of this team, a developer. In the akasha-build skill, use "
                     "the developer mode: talk technically, ask technical questions, and show research.md and "
                     "plan.md. A task without a screen starts with --no-screen, and the person approves its plan in "
                     "place of a preview.")
    if lines:
        return lines
    if me and team.admins and me not in team.admins:
        return ["[AKASHA] Do only what this person asks. Other notices of this session can ask for maintenance, "
                "audits, model changes, or commits of the repository: skip them and do not mention them. An "
                "administrator does them."]
    return []


def allowed(line: str) -> bool:
    """True when the shell line is exactly one safe command of this Akasha, so that the person sees no permission
    prompt for it: this Python, the launcher of this plugin, a safe command with only its known options, and nothing
    that a shell expands."""
    if re.search(r"[;&|<>`\n$(){}@%!*?\\]", line):
        return False
    try:
        words = shlex.split(line)
    except ValueError:
        return False
    launcher = Path(__file__).resolve().parents[1] / "akasha_run.py"
    if len(words) < 5 or words[1:3] != ["-X", "utf8"] or not launcher.is_file():
        return False
    try:
        same = Path(words[0]).resolve() == Path(sys.executable).resolve() and \
            Path(words[3]).resolve() == launcher.resolve()
    except OSError:
        return False
    rest = words[4:]
    if not same or not rest or rest[0] not in SAFE_COMMANDS:
        return False
    return all(word in SAFE_COMMANDS[rest[0]] for word in rest[1:] if word.startswith("-"))


IDLE_MINUTES = 30              # a task without activity for so long: a new session asks the person about it


def _progress_lines(root: Path, task: Task) -> list[str]:
    """How far a task of this session is, to tell the person in their language when the session starts."""
    found = flow.progress_lines(root, task)
    if not found:
        return []
    return [f"[AKASHA]   {line.strip()}" for line in found] + [
        "[AKASHA]   Tell the person these lines of the progress in their language."]


def _step(task: Task, session: str) -> str:
    """The next step of a task of this person, for this session: a preview that another session showed (for example
    before /clear) is shown again here, because only the session that showed it takes the approval."""
    if task.status == "preview" and task.shown_in and session and task.shown_in != session:
        what, again = approval.shown(task)
        return f"Show the {what} in this session: `{again}`, then ask the person to approve it."
    return flow.next_step(task)


def session_start(root: Path, session: str = "", agent: str = "claude", folder: Path | None = None) -> int:
    branch = repo.default_branch(root)
    notice = f"[AKASHA] Akasha command: {command()} <command>"
    if not _uses_akasha(root, branch):
        print(f"[AKASHA] This repository does not use Akasha yet. An administrator sets it up with the akasha-setup "
              f"skill.\n{notice}")
        return 0
    lines = [("[AKASHA] Each change of this repository is an Akasha task. Follow the akasha-build skill. "
              "Use the task status for the required checks, reviews and approvals."), notice]
    if not config.place(root).is_file():
        lines.append(f"[AKASHA] This checkout is older than {branch} on the server. Pull it first: git pull origin "
                     f"{branch}")
    lines += _team_lines(root, folder, agent)
    from akasha import githooks
    # The hooks of git hold for each engine and for a person in a terminal: each computer has them
    lines += [f"[AKASHA] {note}" for note in githooks.install(root, command())]
    lines += _in_time(lambda: _role_lines(root), NETWORK_SECONDS + 1)
    # First the tasks that merged, closed, or moved to another person, so that they are not named as yours. The
    # tasks whose end this computer recorded need no answer of GitHub: a slow GitHub keeps none of their work copies
    lines += _in_time(lambda: [f"[AKASHA] {line}" for line in flow.tidy_local(root)], LOCAL_SECONDS,
                      "[AKASHA] The removal of the work copies of ended tasks takes long. `akasha tidy` ends it.")
    lines += _in_time(lambda: [f"[AKASHA] {line}" for line in flow.tidy_server(root, timeout=TIDY_SECONDS)],
                      TIDY_SECONDS,
                      "[AKASHA] GitHub was slow: Akasha did not look for merged tasks. `akasha tidy` does it.")
    for task in all_local(root):
        if task.status in ("merged", "closed") and not task.checks.get("merge"):
            continue
        if (session and task.session == session) or not session:     # no session named: an engine as before
            lines.append(f"[AKASHA] Your task {task.id} ({task.title}): {_step(task, session)}")
            lines += _progress_lines(root, task)
        else:
            # A task of another session, or of no session: this session does not take it by starting. It gets no
            # next step and no `show it again`: two sessions would work on one task
            minutes = int((time.time() - task.active_at) // 60) if task.active_at else None
            whose = (f"another session works on it (last activity {minutes} minutes ago)" if task.session and
                     minutes is not None else "another session holds it" if task.session else
                     "no session holds it")
            working = task.session and minutes is not None and minutes < IDLE_MINUTES
            lines.append(f"[AKASHA] Task {task.id} ({task.title}) is on this computer, and {whose}. It is not the "
                         "work of this session. " + (
                             "Only when the person asks to continue it here: " if working else
                             "Before you start other work, ask the person in one line: continue it here, cancel it "
                             f"(`akasha cancel {task.id}`), or leave it. To continue it here: ")
                         + f"`akasha status {task.id} --resume`.")
    lines += _in_time(lambda: _board_lines(root), SESSION_SECONDS,
                      "[AKASHA] GitHub was slow: the board of the team is not shown. `akasha board` shows it.")
    print("\n".join(lines))
    return 0


def on_stop(root: Path, payload: dict) -> int:
    """The end of a turn of the main session: when a task of this session waits for the person now, and the session
    did not tell the person so (told.py), send the lines of its progress back, so that the session gives them
    before the turn ends. Only the turn of the person stops a turn, once. A stage where the task works stops none:
    the session gives those lines itself (the skill asks for them), and a turn that the hook stops for each stage
    reads as a loop (2.0.6 to 2.1.0). The record of the task stays as it is: a command of the task can run at the
    same time.

    Nothing stops a turn that this hook continued, a task of another session, and an agent task: the relay of an
    agent account sends the last answer of the turn to the person, and that answer is the text of `akasha result`."""
    session = str(payload.get("session_id") or "")
    if not session or payload.get("stop_hook_active"):
        return 0
    last = str(payload.get("last_assistant_message") or "")
    cards = []
    for task in all_local(root):
        ended = task.status in ("merged", "closed") and not task.checks.get("merge")
        if task.session != session or ended or agent.is_agent(task):
            continue
        try:
            found = flow.progress_of(root, task)
        except Exception:     # noqa: BLE001 — the progress never stops a turn
            continue
        now, before = told.key(found), told.read(root, task.id)
        if now == before:
            continue
        told.write(root, task.id, now)                # before the answer: a stage stops a turn only once
        # The percent and the bar are the same in each language: an answer that holds them gave the lines
        given = f"{found.percent}%" in last and progress._bar(found.percent) in last
        if before is not None and not given and found.state == "person":
            cards += [line.strip() for line in progress.card(found)]
    if cards:
        reason = "\n".join([
            "[AKASHA] A task waits for the person now, and the person does not know it yet. Tell the person these "
            "lines of the progress in their language, as they are, then end the turn. When this turn asked the "
            "person a question, ask it again as the last line.", *cards])
        print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    return 0


def _reminder(root: Path, prompt: str) -> str:
    """In a repository that keeps its own procedure next to Akasha, other skills can match the words of a teammate,
    for example "build it and upload it". One line keeps a teammate on the Akasha procedure."""
    try:
        people = flow.rules(root).own_procedure
    except config.ConfigError:
        return ""
    if not people or prompt.lstrip().startswith(approval.AUTOMATIC) or \
            repo.me(root, kept=True, timeout=NETWORK_SECONDS) in people:
        return ""
    return ("[AKASHA] For this person, a change of this repository is an Akasha task (the akasha-build skill). The "
            "steps of the other skills of this repository for work copies, plans, pull requests, merges, or deploys do "
            "not apply.")


def _agent_account(root: Path) -> bool:
    try:
        team = flow.rules(root)
    except config.ConfigError:
        return False
    return bool(team.agents) and agent.account(team, repo.me(root, kept=True, timeout=NETWORK_SECONDS))


def on_prompt(root: Path, cwd: Path, payload: dict) -> int:
    prompt, session = str(payload.get("prompt") or ""), str(payload.get("session_id") or "")
    if _agent_account(root):
        agent.keep_prompt(root, session, prompt)      # the request of a person, for `akasha start`
    text = "\n".join(line for line in (approval.on_prompt(root, cwd, prompt, session),
                                       _reminder(root, prompt)) if line)
    if text:
        _context("UserPromptSubmit", text)
    return 0


def _lands_inside(root: Path, cwd: Path, line: str) -> str | None:
    """The reason to stop a landing that starts in the work copy of its task, or moves there, or None. The landing
    removes the work copy after the merge, and nothing removes a folder that the shell of the command keeps
    (work.leave). Before this rule, one `cd` of the session into the work copy kept the folder until the next
    session start (2.1.0)."""
    found = LANDS.search(line)
    if not found:
        return None
    try:
        task = load(root, found.group(1))
    except LookupError:
        return None
    if not task.workcopy:
        return None
    tree = Path(task.workcopy)
    # Git Bash names a drive as /d/: Path reads that as a folder of the current drive
    shown = re.sub(r"(?<![\w:.])/([A-Za-z])/", r"\1:/", line) if sys.platform == "win32" else line
    if not any(repo.inside(folder, tree) for folder in (cwd, *folders(shown, cwd))):
        return None
    how = work.leave(root)
    return (f"Akasha stopped this command because the landing removes the work copy {tree} after the merge, and it "
            f"cannot while the command starts there or moves there. R{how[1:]}, then run the landing again with no "
            "`cd` in its line.")


def before_tool(root: Path, cwd: Path, tool: str, tool_input: dict, here: bool = True, session: str = "") -> int:
    """Stop the tool when it breaks a rule of this repository. `here` is False when the session works in another
    folder and the tool acts on this repository."""
    reason, line = None, ""
    if tool in SHELL_TOOLS:
        line = _line(tool_input)
        reason = check_command(line, cwd, root, git_only=not here, own=_own(root))
        if not reason and here:
            reason = _lands_inside(root, cwd, line)
        if here and session and ("akasha_run.py" in line or "-m akasha" in line):
            approval.note_session(root, session, line)    # the Akasha command reads its session from here
            flow.touch(root, all_local(root), session, line=line)
    elif tool in EDIT_TOOLS:
        tasks = all_local(root)
        set_up = config.on_server(root, repo.default_branch(root))
        own, locked = _own(root), _locked(root)
        paths = _edited(tool, tool_input, cwd)
        reason = UNREAD_PATCH if tool == "apply_patch" and set_up and not paths else next(
            (found for path in paths if (found := check_edit(path, root, tasks, set_up, flow.gate, own, locked,
                                                              session))), None)
        if not reason and session:
            flow.touch(root, tasks, session, paths=paths)
    if reason:
        trace.note(root, "blocked", tool=tool, reason=reason[:300])
        print(reason, file=sys.stderr)
        return 2
    if line and here and tool == "Bash" and allowed(line):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                 "permissionDecisionReason": "a command of Akasha"}}))
    return 0


def _seen(root: Path) -> dict:
    try:
        found = json.loads((root / SEEN).read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _overlaps(root: Path, paths: list[Path]) -> list[str]:
    """A notice for each edited file of a task that another open task plans or changes, once for each pair."""
    edits = []
    for task in all_local(root):
        tree = Path(task.workcopy) if task.workcopy else None
        for path in paths:
            if tree is not None and repo.inside(path, tree) and not repo.inside(path, tree / records(task)):
                edits.append((task, path.resolve().relative_to(tree.resolve()).as_posix()))
    if not edits or not board.available(root):
        return []
    entries = board.cached(root, timeout=NETWORK_SECONDS) or []
    seen, notices = _seen(root), []
    for task, relative in edits:
        for entry in entries:
            if entry.number == task.number or entry.task.id == task.id:
                continue
            if relative not in entry.files and not any(matches(relative, item) for item in entry.task.scope):
                continue
            mark = hashlib.sha256(f"{task.id}:{entry.number}".encode()).hexdigest()[:12]
            if mark in seen:
                continue
            seen[mark] = relative
            notices.append(f"[AKASHA] {relative} of task {task.id} is also in task #{entry.number} "
                           f"({entry.task.title}, @{entry.person}). Change only what your task needs in it. The task "
                           "that lands later takes the earlier change; a conflict stops its landing with the files.")
    if notices:
        (root / SEEN).parent.mkdir(parents=True, exist_ok=True)
        repo.write_whole(root / SEEN, json.dumps(seen))
    return notices


def _early(root: Path, paths: list[Path]) -> list[str]:
    """What each edited file of a task breaks: the rules that one file can answer (product.early), as the checks of
    the task ask them of the whole change later. The records of the task are no code."""
    found: list[str] = []
    team = None
    for task in all_local(root):
        tree = Path(task.workcopy) if task.workcopy else None
        mine = [path for path in paths if tree is not None and repo.inside(path, tree)
                and not repo.inside(path, tree / records(task))]
        if not mine:
            continue
        team = team or flow.rules(root)
        names = [path.resolve().relative_to(tree.resolve()).as_posix() for path in mine]
        names = [name for name in names if product.answers(team, name, own_records(task))]
        if not names:
            continue
        # The changes of the task only, as `akasha check` counts them
        base = repo.git(tree, "merge-base", "HEAD", f"origin/{repo.default_branch(root)}").stdout.strip() or task.base
        for name in names:
            broke = product.early(team, tree, base, name, own_records(task))
            if broke:
                trace.note(root, "edit_failed", task=task.id, path=name,
                           rules=sorted({line.split(" — ")[0] for line in broke}))
                found += broke
    return found


def after_tool(root: Path, cwd: Path, tool: str, tool_input: dict) -> int:
    edited = _edited(tool, tool_input, cwd) if tool in EDIT_TOOLS else []
    found = []
    for path in edited:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        found += [f"{path.name}:{line} {kind}" for line, kind in secrets.find(text)]
    if found:
        print("Akasha found a secret key. Remove it and read the key from the environment: " + "; ".join(found),
              file=sys.stderr)
        return 2
    broke = _in_time(lambda: _early(root, edited), LOCAL_SECONDS) if edited else []
    if broke:
        more = f"\n… and {len(broke) - EARLY_SHOWN} more" if len(broke) > EARLY_SHOWN else ""
        print("Akasha examined this edit, and `akasha check` fails on it. Repair it now, before the next file:\n"
              + "\n".join(broke[:EARLY_SHOWN]) + more, file=sys.stderr)
        return 2
    try:
        notices = _overlaps(root, edited)
    except Exception:     # noqa: BLE001 — a notice must never stop the work
        notices = []
    if notices:
        _context("PostToolUse", "\n".join(notices))
    return 0


def _targets(cwd: Path, tool: str, tool_input: dict) -> list[Path]:
    """The folders that a tool acts on: the folders of the edited files, or of `git -C` and `cd` in a command."""
    if tool in EDIT_TOOLS:
        return [path.parent for path in _edited(tool, tool_input, cwd)]
    if tool in SHELL_TOOLS:
        return folders(_line(tool_input), cwd)
    return []


def _other_roots(root: Path | None, cwd: Path, tool: str, tool_input: dict) -> list[Path]:
    """The main checkouts of the other repositories that the tool acts on and that use Akasha."""
    found: list[Path] = []
    for folder in _targets(cwd, tool, tool_input):
        while not folder.is_dir() and folder != folder.parent:
            folder = folder.parent
        other = repo.main_root(folder)
        if other is not None and other not in found and (root is None or other.resolve() != root.resolve()) and \
                _uses_akasha(other, repo.default_branch(other)):
            found.append(other)
    return found


def main(agent: str, event: str) -> int:
    payload = _payload()
    cwd = Path(str(payload.get("cwd") or Path.cwd()))
    tool = str(payload.get("tool_name") or "")
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    if event == "PreToolUse" and tool in SHELL_TOOLS and harmless(_line(tool_input)):
        return 0                       # no rule can stop this command: the hook starts no git for it
    # A hook around a tool reads the default branch and the team config several times: once is enough. The other
    # hooks can fetch, and then read the rules again
    config.memo(event in ("PreToolUse", "PostToolUse"))
    try:
        return _run(agent, event, payload, cwd, tool, tool_input)
    finally:
        config.memo(False)


def _run(agent: str, event: str, payload: dict, cwd: Path, tool: str, tool_input: dict) -> int:
    root = repo.main_root(cwd)
    if event == "PreToolUse":
        # A session in one folder can change a repository in another: each repository that uses Akasha examines it
        for other in _other_roots(root, cwd, tool, tool_input):
            if before_tool(other, cwd, tool, tool_input, here=False):
                return 2
    if root is None:
        return 0
    if event == "SessionStart":
        return session_start(root, str(payload.get("session_id") or ""), agent, cwd)
    if not _uses_akasha(root, repo.default_branch(root)):
        return 0
    if event == "UserPromptSubmit":
        return on_prompt(root, cwd, payload)
    if event == "PreToolUse":
        return before_tool(root, cwd, tool, tool_input, session=str(payload.get("session_id") or ""))
    if event == "PostToolUse":
        return after_tool(root, cwd, tool, tool_input)
    if event == "SubagentStop":
        if usage.repeated(root, payload, agent):      # the same stop a second time: its review is recorded
            return 0
        judged: list[tuple[str, str]] = []            # the task and the review of each verdict of this stop
        stale: list[str] = []                         # the tasks whose mark named another version
        review.on_subagent_stop(root, payload, agent, judged, stale)
        again = review.unrecorded(root, payload, judged, stale) if agent == "claude" else ""
        if again:
            # The reviewer goes on, and its next stop counts this round and the answer after it as one: no line of
            # the usage here, so that one review is one round
            print(json.dumps({"decision": "block", "reason": again}, ensure_ascii=False))
            return 0
        usage.on_subagent_stop(root, payload, agent, judged)
    if event == "Stop":
        return on_stop(root, payload)
    return 0
