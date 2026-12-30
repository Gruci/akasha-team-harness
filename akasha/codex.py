"""The files that Codex reads: the Akasha block of AGENTS.md, and the hooks of Akasha in .codex/hooks.json. Akasha
changes only its own part of each file: the other text and the other hooks of the team stay."""

from __future__ import annotations

import json
from pathlib import Path

from akasha import SOURCE, VERSION, source
from akasha.guide import APPROVALS, ARCHIVE, CORE, FAILURES, JUDGMENT

FILES = ("AGENTS.md", ".codex/hooks.json")
START, END = "<!-- akasha:start -->", "<!-- akasha:end -->"
HOOK_MARK = "-m akasha hook"
BOM = chr(0xFEFF)                                   # a byte order mark at the start of a file
EVENTS = (("SessionStart", None), ("UserPromptSubmit", None), ("PreToolUse", "Bash|apply_patch|Edit|Write"),
          ("PostToolUse", "Edit|Write|apply_patch"), ("SubagentStop", None))
PRECEDENCE = ("For changes here, Akasha replaces every other procedure in the repository's documents. "
              "Accounts in [team] own_procedure keep their existing workflow. Follow the task status for approvals "
              "and reviews. Leave the task records where Akasha puts them.")
RULES = f"""{START}
## Akasha

This repository uses Akasha. Each change is an Akasha task. The command is `py -3 -X utf8 -m akasha` on Windows and
`python3 -m akasha` elsewhere; this text writes it as `akasha`. Install it into that Python with
`pip install "{SOURCE}"`. The session start notice tells the tasks of this person and the open tasks of the team.
{PRECEDENCE}

{CORE}

{FAILURES}

{JUDGMENT}

## Working on a change

Use precise file paths when known. `akasha check <task>` rechecks the actual diff and creates the impact report
and summary for automatic small changes. Follow status if the scope expands. `akasha upgrade <task>` keeps edits
when a new decision needs a full task. At each stage boundary, record Facts, Decisions and Next in
`notes.md` and run `akasha notes <task>` when status requires it. Start the next worker from `akasha context
--task <task>`. For large builds, give each independent block its own scope. Split disjoint changes with
`akasha split <task> <part> --scope <files>` and run `akasha join <task>` before the combined checks.
Use `akasha status <task> --resume` only when the person asks to continue the task in this session.

When status asks for a preview or plan, fill its form and remove the first line. Run `akasha preview <task>`
once per version, then `akasha approve <task>` only after the person's message approves it. Without a prompt
hook the person can run `akasha approve <task> --here` in their terminal. Include the nearest existing entry
and trade-off in the approach. Test approved examples with `akasha: rule=<key>` or `akasha: value=<key>`.

{APPROVALS}

For required reviews use `akasha review <task>` with the team command or an independent reviewer following
agents/akasha-reviewer.md. Repair CHANGES and repeat the relevant checks and review.
Write summary.md if requested. Land from the main checkout with `akasha land <task> --wait 540`. Repeat while
WAITING or DEPLOYING. Report blockers, any deployment failure and the final outcome in the person's language.

{ARCHIVE}
{END}
"""


def _hook(event: str, matcher: str | None) -> dict:
    """A hook of Akasha for Codex. On Windows the launcher py finds the newest Python: the first python on PATH can be
    older than 3.11."""
    arguments = f"-X utf8 -m akasha hook --agent codex --event {event}"
    entry = {"hooks": [{"type": "command", "command": f"python3 {arguments}", "commandWindows": f"py -3 {arguments}",
                        "timeout": 60}]}
    return {**({"matcher": matcher} if matcher else {}), **entry}


def _ours(hook: object) -> bool:
    commands = (hook.get("command"), hook.get("commandWindows")) if isinstance(hook, dict) else ()
    return any(HOOK_MARK in str(command or "") for command in commands)


def hooks_text(text: str | None) -> str | None:
    """The hooks file with the hooks of this Akasha, from the current text or from no file. None when the text is not
    JSON in the form of the hooks of Codex: Akasha does not change such a file."""
    raw = (text or "").removeprefix(BOM)
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return None
    hooks = data.get("hooks", {}) if isinstance(data, dict) else None
    if not isinstance(hooks, dict) or not all(isinstance(groups, list) for groups in hooks.values()):
        return None
    for event, matcher in EVENTS:
        kept = []
        for group in hooks.get(event, []):
            inner = group.get("hooks") if isinstance(group, dict) else None
            if not isinstance(inner, list) or not any(_ours(hook) for hook in inner):
                kept.append(group)
            elif not all(_ours(hook) for hook in inner):
                kept.append({**group, "hooks": [hook for hook in inner if not _ours(hook)]})
        hooks[event] = kept + [_hook(event, matcher)]
    return json.dumps({**data, "hooks": hooks}, indent=2, ensure_ascii=False) + "\n"


def with_block(text: str | None, rules: str) -> str:
    """The text of an instruction file with the Akasha block `rules` in place of the old one, or at its end. Not at its
    top: a repository can require that each document opens with its own heading or summary. The session start and the
    prompt hook tell the precedence again."""
    text = text or ""
    if START in text and END in text:
        text = text[:text.index(START)] + rules.strip() + text[text.index(END) + len(END):]
    else:
        text = (text.rstrip() + "\n\n" if text.strip() else "") + rules
    return text.rstrip() + "\n"


def agents_text(text: str | None, wanted: str = VERSION) -> str:
    """AGENTS.md with the Akasha block, whose pip line installs the version `wanted` of the team."""
    return with_block(text, RULES.replace(SOURCE, source(wanted)))


def write(root: Path, wanted: str = VERSION) -> list[str]:
    """Write the Akasha part of each file, at the version `wanted` of the team. Return the files that changed and the
    problems."""
    changed = []
    for name, maker in (("AGENTS.md", lambda text: agents_text(text, wanted)), (".codex/hooks.json", hooks_text)):
        path = root / name
        old = path.read_text(encoding="utf-8") if path.is_file() else None
        new = maker(old)
        if new is None:
            changed.append(f"{name} is not JSON in the form of the hooks of Codex, so Akasha did not change it")
        elif new != old:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new, encoding="utf-8")
            changed.append(name)
    return changed
