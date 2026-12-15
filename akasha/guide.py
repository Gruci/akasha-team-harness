"""The core guidance of Akasha for an agent engine, in one place.

The skill of Claude Code, the Akasha block of AGENTS.md (Codex), and the Akasha block of CLAUDE.md are made from this
text, and a test keeps the three the same. What differs between engines is only how a command is written, how the
reviewer is called, and how the words of the person arrive: each instruction tells those in a few lines of its own.
The detail of a step comes from the command of that step, at the moment that it is needed: `akasha start`,
`akasha status`, and the forms that they write."""

from __future__ import annotations

CORE = """\
1. Start with `akasha start "<title>" --scope <files>`. Use `--full` for a new decision, structure or user experience.
   Follow `akasha status <task> --brief`. Keep one worker for a quick fix. For a full task, start fresh
   at each stage (preview, plan, build) with the checked handoff. Use a separate reviewer when required.
2. Read the relevant rules, decisions and examples in `akasha context`. Search `akasha find <words>` and inspect
   the public entry, its callers and tests. Use `akasha map` for ownership and `akasha names` for naming.
3. Reuse an existing entry first. Extend it only for the same responsibility. Otherwise add the smallest local
   implementation and explain the difference. Avoid speculative abstractions and duplicate business logic.
4. Ask only for missing decisions that affect the outcome. Verify values and expected results at the source.
5. When approval is required, only a message typed by the person approves. Never approve for the person.
   Show changed decisions again. A routine policy is a team setting and records no personal approval.
6. Edit only in the task work copy. Run `akasha check`, follow the requested reviews and run `akasha land`.
   Never merge manually, force a push, change .docs/state or weaken a check. Use `akasha help` for admin work."""

ARCHIVE = """\
The records of merged tasks are in the archive ([work] archive). Never read the archive to find how to
do a task: it is no input of a new task, and no work copy holds it. Read one folder of it only when the
person names an earlier task, with `git show origin/<default branch>:<folder>/<file>`."""
