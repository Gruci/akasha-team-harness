# Product checks and independent review

[All guides](../README.md) · [How it works](../how-it-works.md)

[The map of the product](#the-map-of-the-product) · [The checks of the product](#the-checks-of-the-product) · [The two reviews](#the-two-reviews)

## The map of the product

A task of an AI starts without a memory. Without a map, new code goes into the nearest folder, and the same work
appears in two places. The map tells what each part of the product keeps and whom it uses, on each computer and for
each agent engine: it comes from the repository itself.

- An area is a folder of `[core] areas`. Its sheet is the file `area.toml` in that folder: its `purpose` (one line),
  its `owners`, the areas that it `uses`, its `contracts` (files that other parts rely on), and its `tables` (the
  tables that only it writes). A sheet is with its area, so two tasks in two areas never change the same file.
- `akasha map` joins the sheets with the code: for each area its purpose, its entry, whom it uses (what the sheet
  says, and what the imports show beside it), its size, and its owners. `akasha map <folder>` shows the public
  names of an area with the first line of each description, and `akasha map --json` gives the map as data.
- `akasha map --draft` writes a first sheet for each area from the code. An administrator corrects them in the task
  that brings the map into the repository.
- The check `map` holds the map for what a change makes new: a new area has a sheet; new code in a new folder
  outside each area fails; a new import from one area to another fails when the sheet does not name it; a new
  public name of an entry file, or of a file that other areas use, has a description; and new code of an area does
  not write a table of another area. A repository without a sheet has no map yet, and the check does not run.
- A change of a sheet, and a change of existing lines of a contract, wait for the approval of an administrator at
  the landing, as a change of core code does. All else in an area is free.
- Akasha reads the names and the imports of Python, JavaScript, TypeScript, Java, Kotlin, and Go. In another
  language the sheets and the folders still make the map.

## The checks of the product

`akasha check` runs the checks of the team, then the checks of the product. The server runs the same functions. Each
one looks only at what the change makes new, so a team turns a rule on in a repository that has old code.

| Check | It fails when |
|:--|:--|
| `proof` | A rule or value lacks its mark (`akasha: rule=<key>` or `akasha: value=<key>`) in a test file, or a key repeats within the rules table or within the values table. Put the mark in a test comment. Akasha recognizes files under `test/`, `tests/` and `__tests__/`. Elsewhere it looks for `test`, `tests`, `spec` or `specs` as a word in the filename before the final extension, as in `order_test.go`, `OrderTest.java`, `OrderTests.cs` and `order.spec.ts`. It skips `latest.py` outside those folders. |
| `scope` | The plan has no steps, a rule of the preview is in no step, or the task changes a file of code that no step names. A test, the sheet of an area, and the records need no step. A rule is its key in `- rules:`, with a comma between two keys: when a rule has no step, the check names each piece of those lines that it did not read as a key (`csv-filter;`). Akasha asks the first two before the review of the plan too (see [The notes between the steps](records.md#the-notes-between-the-steps)) |
| `map` | See "The map of the product" |
| `rules` | A new line matches the pattern of a rule of the team itself, or the change brings a file into the state that such a rule names (`[rules.<name>]`). A team without such rules has no check `rules` |
| `code` | A changed Python file does not parse any more, or the change leaves a name in capitals that the file does not define or import: a rename missed one use, or the first line of a file names the path of another file: the file moved. With `[code] on`, also a new function inside a function, and a new line with the type `Any`. A file larger than 1 MB is data: the rules of the code and of the team do not read it, and a note of the check names it, on the computer and in the server check |
| `ops` | A new line of a migration removes or renames a table or a column, two migrations have one number, a new line reads a setting that the file of the settings does not name, calls another system without a time limit, catches an error and does nothing with it, or turns the check of a TLS certificate off (`[ops]`) |
| `size` | A function that the change makes or makes longer is over the limit (Python), a file over the limit grows, or the task changes more lines of code than the limit (`[size]`). A move of a file counts as no change |
| `integration` | The change touches a file of `[preview] data`, the team has a check with `kind = "integration"`, and none of them ran |
| `consistency` | A new public name is there already: see below |

Nobody marks a step of a plan as done. Akasha sees it: a step is done when the change touches each of its files and
each of its tests is there. `akasha status <task> --brief` names the next step, so a new session, or another agent
engine, goes on at the right place.

The check `ops` reads only the lines of the change, and is no proof that the product runs: Akasha cannot see a
server. The command of `[deploy] verify` examines the product after the deployment.

One file can answer the rules of `rules`, of `code`, of `ops`, and of `size` for a function and a file. Akasha asks
them a first time right after each edit of a file of a task, of that file only, and tells the agent engine what the
edit broke. The AI repairs it then, with the file still in its context, and not after the tests of the team ran.
`akasha check` asks the same rules again of the whole change, so an engine without hooks meets them too.

A new session knows nothing of what the team learned. A rule of `[rules]` is how the team tells it: when a problem
came back, an administrator writes one table, with the pattern of the wrong line and what to do in its place. Each
session after it, of each person and each agent engine, meets the rule at the edit. `akasha retro` counts the rules
that edits broke: a rule that many edits break belongs in the guides too, so that the AI knows it before it writes.

## The two reviews

Another AI reviews a task twice, in place of a person who reads it: its plan before the build, and its result after
the build. A machine examined what a machine can see; the reviewer judges the rest.

- The agent engine writes `plan.md`, and asks the akasha-reviewer agent for a review, with the plan digest from
  `akasha status`. This AI reads the preview, the plan, the code, and the rules of the team (`[guides]`). It judges
  four written items, one row each with its evidence, and ends its answer with `AKASHA-REVIEW: <task> <digest> PASS`
  or `CHANGES`. If a PASS or N/A row has no evidence, or only a placeholder such as a dash, Akasha records
  CHANGES. The reason names the item and distinguishes missing evidence from a missing verdict. The server and
  the watch also check the evidence in reviewer tables written by Akasha 2.3 or later. Older plan and quick
  reviews still count when their inputs match. A self-review has no table.
- After the checks passed, the agent engine asks the akasha-reviewer agent in a new context for the review of the
  result. It reads the change itself against the preview and the plan, judges five items, and ends with the same
  mark. The result digest covers the lines added and removed, the new content of changed binary files, and the
  inputs to the plan review listed below. Changing any of these requires a new review. A merge of the default
  branch that only moves those lines preserves the digest.
  If the checks fail on the same work in a full rerun, Akasha waits for a full run to pass before it requests or
  records another result review. Running a single check with `--only` leaves the previous decision in place.
  A task that changes `[team] version` from below 2.3 to 2.3 or later, or back, uses the 2.2 digest so the older
  Akasha can read it. That digest covers the changed lines and the names of binary files that changed.
- The hook at the end of a subagent (`SubagentStop`) reads the mark and records it for that version. In Claude Code
  only the akasha-reviewer agent counts: a mark in the answer of another subagent does nothing.
- An answer of the akasha-reviewer agent that records nothing (no mark, or a mark for another version) while a task
  of the session waits for its review does not end the agent: the hook asks it once for its whole answer again, the
  table and the mark. The hook names no digest: the reviewer names the version that it read. The two stops count as
  one round of the review. Until a verdict of that version comes, `akasha status <task> --brief` has a line
  `reviewer:` that tells why no review is recorded and what to ask the same agent, also when the agent ended a
  second time without its mark. When several tasks waited and the answer named none, the line says that Akasha does
  not know which task the agent read.
- A PASS mark counts only when each item has a row that is PASS, or N/A where it may be. Else Akasha records CHANGES
  and the next step tells why. The whole answer goes into `review.md` (the plan) or `result.md` (the result) in the
  records, and the pull request shows the verdict, so each change keeps why it passed.
- After a repair, the reviewer agent can reuse earlier judgments on the plan. Akasha keeps the last reviewer's
  rows and the plan it read. `akasha status <task> --review` names the items to judge again and shows the
  change of `plan.md` since then. The reviewer judges those items again, and each item whose part of the plan changed,
  and answers `KEPT` for each other item. When in doubt, it judges the item again. To count toward a pass, a
  KEPT row must come from a PASS or N/A with evidence in the last review. The team reviewer command, result
  reviews and quick reviews require a fresh verdict for every item.
- The plan review digest covers `plan.md` alone for a task without a screen. It also covers `preview.html` for a
  full task or `request.md` for an agent task. Even a typo in one of these inputs requires a new review.
- A new public name that the repository has already needs an answer (the check `consistency` of `akasha check`
  and of the server): the same body under another name (Python), the same name in another file of the same area,
  or the same name as code that other areas use. The AI uses the existing code, or adds one row to the table
  `## Public changes` of `plan.md` (`different`, `wraps`, or `replaces`, the `path::name`, and the reason) and asks
  the reviewer again, who judges the reason (R3). A quick task has no plan: it uses the existing code, or
  `akasha upgrade` makes it a full task. All else is advice in `note —` lines and never stops a task: the same
  name in another area, and a name whose first word differs from the usual word of nearby code (a question, with
  the count from the code before the change).
- Akasha writes the frame of each record when the AI needs it: `preview.html` at the start, `plan.md` at the
  approval (at the start for a task without a preview), `impact.md` for a quick task. Each form tells how to fill
  it. Its first line is a mark, and a file that still has it counts as not written. `notes.md` has a frame without
  a mark: each step adds its part.
- A task belongs to the session of the agent engine that works on it. The start notice of another session names
  the task without a next step, and the guard stops edits from that other session. When the person asks to
  continue there, `akasha status <task> --resume` transfers the task. Show any pending preview in the receiving
  session. A valid recorded approval still holds. A session after `/clear` is another session. A subagent shares
  the session of its main agent.
- In Claude Code the work of a task runs in two agents, each in a context of its own. akasha-worker writes the
  draft of the preview, the plan, and the build, one step at each request, and each step in a new context: see
  [The notes between the steps](records.md#the-notes-between-the-steps). akasha-reviewer reviews the plan and the result. The main session talks
  with the person, takes the approvals, runs the landing, and chooses the next step from `akasha status <task>
  --brief`. Only a message that the person types approves: a report of a subagent arrives as a prompt too, and
  Akasha never keeps it as the words of the person.
- The evidence is in the records, so the server reads it: `akasha approve` writes `approval.json` (what the person
  approved by its digest, who, and when; never their words), `review.md` holds the verdict of the plan, and
  `result.md` the verdict of the result. The check `evidence` of the server fails a pull request that changes
  product files without a task, without them, or with evidence of an older version. It stops evidence that is
  missing or old; it does not prove who the person was. The approval of the result of an agent task is not in the
  records: the landing and the watch examine it.

The plan:

| Item | It passes when |
|:--|:--|
| R1 Real | Each file, function, table, and caller that the plan names is in the code as the plan tells, each source of the values is real and gives the value by its formula, and each step tells enough to build it without the conversation: no "TBD", "later", or "as above" |
| R2 Reach | The plan names each other feature, table, API, and caller that the change touches, and keeps each one working |
| R3 Reuse | The plan uses the code that exists: for each new function, class, component, or query, it names what the search found, and calls or extends that code, or tells why it cannot. To extend is to serve one more case of the same responsibility. Code that other areas use is not copied. N/A when the plan makes no new code |
| R4 Undo | When a revert of the squash commit does not undo the change (a database, data, a setting of a server, an outside service, a notice that was sent), the plan tells the order to undo it. N/A when a revert is enough |

The result:

| Item | It passes when |
|:--|:--|
| V1 Rules | Each rule and each value of the preview is built as the person approved it, and its test proves it: the expected value is the example of the preview, not what the new code gives (an agent task: what `request.md` asks, with the cause repaired and not only the symptom) |
| V2 Decisions | The result keeps each decision of the person, and builds nothing that the person did not see |
| V3 Place | The new code is in the area that keeps that work, no other area already keeps it, each new name tells what the code does, and each description tells what it gives |
| V4 One | No second code for the same work, under another name or with another body. N/A when the change makes no new function, class, component, or query |
| V5 Team | The change follows the rules of the team (`[guides] build`, `[guides] review`): a call to another system has a time limit, a failure is visible, and input from outside is checked where it comes in |

An item fails when the result is wrong or would be wrong, a feature breaks, a behavior is missing, the code is in
the wrong place, or the plan alone is not enough to build it. A point that does not change the result (a name, a
sentence, a better way) is a note, and fails nothing. A quick task has three items in place of these: Q1 Title (it
does what the title says, and nothing more), Q2 Reach (it reaches no other screen), and Q3 Safe (it breaks nothing).
- Where the agent engine has no akasha-reviewer agent (Codex), `akasha review <task>` runs the reviewer command of
  the team (`[review] command`) in a process of its own, for the plan and then for the result. Without that command
  the agent engine reviews itself and runs `akasha review <task> --verdict pass`: the pull request tells that it was
  a self-review. Akasha refuses it in Claude Code, and a self-review never replaces a CHANGES of the
  akasha-reviewer agent for the same version.
