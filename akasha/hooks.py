"""The hooks of Claude Code and Codex: session start, the prompt of the person, before a tool, after an edit, the
end of a subagent, and in Claude Code the end of a turn of the main session.

Exit code 2 stops a tool (before it runs) or sends the message back to the agent engine (after it runs). A notice
that does not stop the work goes to the agent engine as additional context with exit code 0. The main session's
Stop hook only observes questions. It never continues a turn to request a progress report."""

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

from akasha import (agent, approval, board, checks, config, flow, product, repo, review, secrets, told, trace,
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
PROGRESS_SECONDS = 8            # the next steps and the progress of the tasks of this session, together
AT_ONCE = 4                     # the tasks that the session start reads at the same time
CLEANUP_GRACE = 2               # a part of the cleanup that reached its time ends the task that it works on
LOCAL_LATE = "The removal of the work copies of ended tasks takes long. `akasha tidy` ends it."
SERVER_LATE = "GitHub was slow: Akasha did not look for merged tasks. `akasha tidy` does it."
UNSETTLED = ("[AKASHA] The cleanup of ended tasks still runs: Akasha read no work copy beside it, and a task below "
             "can have ended meanwhile. Take the state of a task from `akasha status <task> --brief`, not from these "
             "lines.")
HOOK_SECONDS = 36               # the session start ends its waits by then: Claude Code stops the hook at 45
OTHERS_SHOWN = 8
EARLY_SHOWN = 8                 # the lines of the rules that an edit broke
SEEN = config.STATE_DIR / "seen.json"
# Commands that the agent engine runs without a permission prompt, with the options that each one may have: they
# change only the task of this person. `check --ci --config`, `resume --force`, and the others ask the person first.
SAFE_COMMANDS: dict[str, tuple[str, ...]] = {
    "start": ("--name", "--scope", "--quick", "--no-screen", "--full", "--staged"),
    "preview": ("--text", "--no-open", "--check", "--open"), "ask": (), "approve": (), "notes": (),
    "status": ("--review", "--resume", "--brief"),
    "upgrade": (), "split": ("--scope",), "join": ("--keep",),
    "check": ("--only",), "land": ("--wait",), "result": (), "board": ("--scope",), "help": (),
    "handoff": (), "resume": (), "tidy": (), "doctor": (), "version": (), "retro": (), "usage": (),
    # They only read the code
    "context": ("--scope", "--task", "--review"),
    "map": ("--parts", "--addresses", "--definitions", "--report", "--json", "--knowledge", "--schema"), "find": (), "names": ()}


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


def _begin(work: Callable[[], list[str]]) -> tuple[threading.Thread, list[list[str]]]:
    """Start the work now, beside the rest of the hook: `_taken` gives its lines. A problem gives no lines."""
    done: list[list[str]] = []

    def run() -> None:
        try:
            done.append(work())
        except Exception as error:     # noqa: BLE001 — a defect in Akasha must never stop the session
            print(f"Akasha hook problem: {error}", file=sys.stderr)
            done.append([])

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    return worker, done


def _taken(begun: tuple[threading.Thread, list[list[str]]], until: float, late: str = "") -> list[str]:
    """The lines of a work that `_begin` started, or the line `late` when it has not ended at the moment `until`
    (time.monotonic). After that moment it waits no longer."""
    worker, done = begun
    worker.join(max(until - time.monotonic(), 0))
    return done[0] if done else [late] if late else []


def _in_time(work: Callable[[], list[str]], seconds: float, late: str = "", end: float | None = None) -> list[str]:
    """The lines of the work, or the line `late` when it does not end in time, or at the moment `end` when that
    comes first. A problem gives no lines. When `end` has passed, the work does not start."""
    until = time.monotonic() + max(seconds, 1)
    if end is not None and time.monotonic() >= end:
        return [late] if late else []
    return _taken(_begin(work), until if end is None else min(until, end), late)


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


def _board_lines(root: Path, ask: bool = True) -> list[str]:
    """The open tasks of the other people of the team. Without `ask`, only from the copy of the board that this
    computer holds and that is young enough: nothing asks GitHub."""
    if not board.available(root):
        return []
    unread = [("[AKASHA] Akasha did not read the board of the team again. `akasha board` shows the open tasks of the "
               "team: do not change their files without need.")]
    entries = None if ask else board.kept(root)
    if not ask and entries is None:
        return unread
    me = repo.me(root, kept=True, timeout=NETWORK_SECONDS, ask=ask)
    if not me and not ask:
        return unread                  # whose tasks they are is not known: the copy does not tell the own ones apart
    if not me:
        return ["[AKASHA] Akasha could not get the GitHub name of this person: gh did not answer, or the person is not "
                "logged in. Run `gh auth status`; only when it says that nobody is logged in, ask the person to run "
                "`gh auth login`."]
    if ask:
        entries = board.cached(root, timeout=NETWORK_SECONDS)
    others = [entry for entry in entries or [] if entry.person != me]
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
        lines.append(f"[AKASHA] @{me} is an administrator of this team, a developer. Explain technical details "
                     "when useful. Resolve implementation details yourself. For --no-screen show the decisions "
                     "and risks that need approval after the plan review.")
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


def _progress_lines(root: Path, task: Task) -> list[str]:
    """Give the session context for a status request without demanding an extra turn."""
    return [f"[AKASHA]   {line.strip()}" for line in flow.progress_lines(root, task)]


def _step(task: Task, session: str) -> str:
    """The next step of a task of this person, for this session: a preview that another session showed (for example
    before /clear) is shown again here, because only the session that showed it takes the approval."""
    if task.status == "preview" and task.shown_in and session and task.shown_in != session:
        what, again = approval.shown(task)
        return f"Show the {what} in this session: `{again}`, then ask the person to approve it."
    return flow.next_step(task)


def _together(works: list[Callable[[], object]], until: float) -> list[object]:
    """What each work gave, in their order, with at most AT_ONCE of them at the same time: the first works start
    first. None for a work that stopped with a problem, and for one that has not ended at the moment `until`
    (time.monotonic): the hook waits no longer for it, and no work starts after that moment."""
    found: list[object] = [None] * len(works)
    left, taking, ended = iter(enumerate(works)), threading.Lock(), threading.Semaphore(0)

    def run() -> None:
        while time.monotonic() < until:
            with taking:
                at, work = next(left, (0, None))
            if work is None:
                return
            try:
                found[at] = work()
            except Exception as error:     # noqa: BLE001 — a problem of one task never takes the lines of the others
                print(f"Akasha hook problem: {error}", file=sys.stderr)
            finally:
                ended.release()

    for _number in range(min(AT_ONCE, len(works)) if time.monotonic() < until else 0):
        threading.Thread(target=run, daemon=True).start()
    for _work in works:
        if not ended.acquire(timeout=max(until - time.monotonic(), 0)):
            break
    return list(found)                 # as it is now: a work that ends later changes nothing of it


def _cleanup(root: Path, lines: list[str], end: float) -> bool:
    """Remove the work copies of the tasks that ended, and add what that tells to `lines`: first the tasks whose end
    this computer recorded, which asks GitHub nothing, then a question to GitHub about each other task with a pull
    request. Each part has its time and ends by itself soon after it. True when the cleanup ended, also when no time
    was left to start it. False when a part still runs after its time: it can remove a work copy or save a task at
    any moment, so the second part does not start beside the first, and the session start reads no work copy and
    asks for no board beside it (a read of git in a work copy also keeps Windows from removing it)."""
    def part(tidy: Callable[[float, str], list[str]], seconds: float, late: str) -> bool:
        stop = min(time.monotonic() + max(seconds, 1), end)
        if time.monotonic() >= stop:
            lines.append(f"[AKASHA] {late}")
            return True
        def run() -> list[str]:
            try:
                return [f"[AKASHA] {line}" for line in tidy(stop, late)]
            except Exception as error:     # noqa: BLE001 — it ended, with a problem: nothing runs, and a line tells it
                print(f"Akasha hook problem: {error}", file=sys.stderr)
                return [f"[AKASHA] {late}"]

        worker, done = _begin(run)
        worker.join(max(stop + CLEANUP_GRACE - time.monotonic(), 0))
        ended = list(done)             # one look: the part can end right after it
        lines.extend(ended[0] if ended else [f"[AKASHA] {late}"])
        return bool(ended)

    return part(lambda stop, late: flow.tidy_local(root, until=stop, late=late), LOCAL_SECONDS, LOCAL_LATE) and \
        part(lambda stop, late: flow.tidy_server(root, timeout=TIDY_SECONDS, until=stop, late=late), TIDY_SECONDS,
             SERVER_LATE)


def _task_lines(root: Path, tasks: list[Task], session: str, until: float, read: bool = True) -> list[str]:
    """The line of each task on this computer. A task of this session gets its next step and the lines of its
    progress. Both read git in the work copy of the task, about 2 seconds a task on Windows. One after another and
    without a limit, a session with 5 tasks waited 35 seconds at its start, and one start gave no line at all: the
    engine stopped the hook (2.4.0). So the tasks are read at the same time and within one time, the next steps
    first. A task whose step is late, or whose work copy has a problem, keeps its line and gets the command that
    tells the step: the session does not guess it. Without `read`, each task of the session gets that line, and
    nothing reads a work copy."""
    own = [task for task in tasks if not session or task.session == session]     # no session named: an engine as before
    found = _together([lambda task=task: _step(task, session) for task in own]
                      + [lambda task=task: _progress_lines(root, task) for task in own],
                      min(time.monotonic() + PROGRESS_SECONDS, until)) if read else [None] * (2 * len(own))
    steps = {task.id: found[at] for at, task in enumerate(own)}
    cards = {task.id: found[len(own) + at] for at, task in enumerate(own)}
    lines: list[str] = []
    for task in tasks:
        brief = f"`akasha status {task.id} --brief`"
        if task.id in steps and steps[task.id] is None:
            late = "Akasha could not read its next step in time. " if read else ""
            lines.append(f"[AKASHA] Your task {task.id} ({task.title}): {late}{brief} gives its next step. Change "
                         "nothing of the task before that.")
        elif task.id in steps:
            lines.append(f"[AKASHA] Your task {task.id} ({task.title}): {steps[task.id]}")
            lines += cards[task.id] or [f"[AKASHA]   {brief} shows its progress."]
        else:
            # A task of another session, or of no session: this session does not take it by starting. It gets no
            # next step and no `show it again`: two sessions would work on one task
            minutes = int((time.time() - task.active_at) // 60) if task.active_at else None
            whose = (f"another session works on it (last activity {minutes} minutes ago)" if task.session and
                     minutes is not None else "another session holds it" if task.session else
                     "no session holds it")
            lines.append(f"[AKASHA] Task {task.id} ({task.title}) is on this computer, and {whose}. It is not the "
                         "work of this session. Only when the person asks to continue it here, run "
                         f"`akasha status {task.id} --resume`.")
    return lines


def session_start(root: Path, session: str = "", agent: str = "claude", folder: Path | None = None,
                  source: str = "") -> int:
    """The lines of Akasha for a session that starts. `source` is how it starts, as the engine names it. After a
    compact the session goes on: it needs its lines again, and its start already did the cleanup and installed the
    hooks of git. So this start removes nothing and asks GitHub nothing about the tasks or the board: the board comes
    from the copy that this computer holds. The role asks GitHub for the name of the person once, only when the
    name that Akasha kept is older than one hour; the board takes that name and asks for none. (The lines of the
    team can still start the update to the version of the team.) Each other start, also one that names no source,
    is whole. Each part that can wait has a time, and no wait starts
    after HOOK_SECONDS: an engine that stops the hook gives the session no line. The parts that never wait, the
    lines of the team and the read of the tasks, come on top of that time."""
    end = time.monotonic() + HOOK_SECONDS
    branch = repo.default_branch(root)
    notice = f"[AKASHA] Akasha command: {command()} <command>"
    if not _uses_akasha(root, branch):
        print(f"[AKASHA] This repository does not use Akasha yet. An administrator sets it up with the akasha-setup "
              f"skill.\n{notice}")
        return 0
    lines = [("[AKASHA] Each change of this repository is an Akasha task. Follow the akasha-build skill. "
              "Use the task status for the required checks, reviews and approvals. Ask once per decision. "
              "Never repeat a pending question with progress reports or background notifications."), notice]
    if not config.place(root).is_file():
        lines.append(f"[AKASHA] This checkout is older than {branch} on the server. Pull it first: git pull origin "
                     f"{branch}")
    again = source == "compact"
    # The role can wait for GitHub, and nothing needs the answer before its lines are due: it starts now and runs
    # beside the lines of the team and the cleanup. Its lines go to the place that they always had
    role, asked = _begin(lambda: _role_lines(root)), time.monotonic()
    lines += _team_lines(root, folder, agent)
    if not again:
        from akasha import githooks
        # The hooks of git hold for each engine and for a person in a terminal: each computer has them
        lines += [f"[AKASHA] {note}" for note in githooks.install(root, command())]
    place = len(lines)
    # First the tasks that merged, closed, or moved to another person, so that they are not named as yours. The
    # tasks whose end this computer recorded need no answer of GitHub: a slow GitHub keeps none of their work copies
    settled = again or _cleanup(root, lines, end)
    lines[place:place] = _taken(role, min(asked + NETWORK_SECONDS + 1, end))
    if not settled:
        lines.append(UNSETTLED)
    lines += _task_lines(root, [task for task in all_local(root)
                                if not (task.status in ("merged", "closed") and not task.checks.get("merge"))],
                         session, end, read=settled)
    # The board comes after the cleanup: the cleanup removes the copy of the board when a task ended
    if again or not settled:
        lines += _in_time(lambda: _board_lines(root, ask=False), NETWORK_SECONDS, "", end)
    else:
        lines += _in_time(lambda: _board_lines(root), SESSION_SECONDS,
                          "[AKASHA] GitHub was slow: the board of the team is not shown. `akasha board` shows it.", end)
    print("\n".join(lines))
    return 0


def on_stop(root: Path, payload: dict) -> int:
    """Observe the last question for the retro. A progress report never blocks a turn."""
    try:
        told.observe(root, str(payload.get("session_id") or ""), str(payload.get("last_assistant_message") or ""))
    except Exception:     # noqa: BLE001 — a problem measuring questions must never stop work
        return 0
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
    if prompt.lstrip().startswith(approval.AUTOMATIC):
        # A background completion can start a new turn while another task waits. Neither replace the answer
        # already received nor repeat the pending question as part of this unrelated update.
        if any(task.shown_in == session and task.session in ("", session) and task.kind != "agent"
               for task in approval.waiting(root)):
            _context("UserPromptSubmit", "[AKASHA] Background update only. Preserve any reply already received. "
                     "Do not repeat pending approval questions. Continue work that already has approval.")
        return 0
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
    if event == "Stop" and not (payload.get("session_id")
                                and told.question(str(payload.get("last_assistant_message") or ""))):
        return 0                       # a turn that ends without a question: nothing to observe, and no git starts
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
        return session_start(root, str(payload.get("session_id") or ""), agent, cwd,
                             str(payload.get("source") or ""))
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
