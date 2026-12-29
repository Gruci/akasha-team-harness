# How it works

## The principle

People decide business outcomes. The agent extracts the lasting rule and tests the case, even if it came
up once. Personal preferences stay personal, one-off exceptions expire and screen-specific behavior stays
on that screen. Verify duration, reach, impact, consistency and an independent example before sharing.
Repeat requests alone do not set policy. Keep an uncertain decision within the scope the evidence supports.

Ask only when a result depends on an unresolved policy conflict, a boundary across teams or a new policy.
Show the difference in outcomes and keep registration, classification and storage with the agent. Explain
the applied rule briefly when it affects the result. Required approvals still cover the agreed change.

Start from the code and decisions the team already has. `akasha context` and `akasha start` share a bounded
view of rules, definitions, decisions, entries and tests. `akasha find` expands that view. A matching name
is a lead. Check the contract, actual usage and a test before extending code. Search includes test descriptions,
imports and optional [team knowledge](team-knowledge.md). The index is disposable. An import by a test is a
search hint and never makes a file core. A reviewer uses `akasha context --task <task> --review` to start from
the plan, approved subject and changed files without seeing the worker’s handoff.

The default CLI chooses the workflow from the proposed files. A new screen, structure or business decision needs
the full workflow. Use `--full` for semantic changes that the paths cannot reveal. Only an explicit policy can
waive both the individual approval and review. The following approval and review details describe full tasks.

One question decides each rule of Akasha: may this change go into the default branch? A person cannot read each
change, and an AI cannot vouch for its own work, so a machine answers it, in four parts and in this order of weight.

| The question | What answers it |
|:--|:--|
| 1. Does it work as the person approved it? | A test for each rule and each value of the preview (the check `proof`), a check against a real store for a change of data, and the review of the result |
| 2. Does it break no other part? | The entries of the areas (`[boundaries]`), the approval of a change of code that other areas use, and the checks again on the newest default branch at the landing |
| 3. Is it in its place, and can the next person read it? | The map of the product (the check `map`), the check of names that exist (`consistency`), and the limits of size (`size`) |
| 4. Is it cheap to undo? | One task is one commit of the default branch, a task has a limit of size, and a change of the database adds before it removes (the check `ops`) |

The rules are outside the agent engine: in the commands, in the hooks of git, and on the server. An engine that
reads no instruction of Akasha still meets them.

A team has three roles. A teammate asks for changes and approves their previews, and never reads code. An
administrator sets up and maintains Akasha and the few risky parts (the database, the deployment), and does what
only they can do when a task needs it. An agent account works from the requests of people that a program gives it, for example the diagnosis
of a failed job: the person approves its result before the merge (see "An agent task"). An administrator is a
developer. For a change without a screen, the AI shows the administrator the scope of the reviewed plan
(see "A task without a screen"). An administrator keeps the rules, and is no
reviewer and no answerer of the other tasks. Nobody reviews a task, except a change of the structure: when a task
changes existing lines of the core (code that other areas use) or the sheet of an area (the map), an administrator
approves it on GitHub before it lands.

| Step | Who | What happens |
|:--|:--|:--|
| 1. Request | The person | Says what they want, in their own words. The AI asks until it is clear |
| 2. Preview | The person | Looks at the preview in the browser: the look, the values, and the rules. Says "approve", or what to change |
| 3. Plan | The AI | The AI writes the plan as a work order: its steps name the files, the rules, and the tests. A second AI (the akasha-reviewer agent) checks the plan until it passes |
| 4. Build | The AI | Builds the steps in its own work copy, with a test for each rule and each value of the preview |
| 5. Check | The AI and the checks | Runs the checks of the team and of the product until they pass. Then the second AI reviews the result, the change itself |
| 6. Land | The AI and GitHub | Makes the pull request ready, brings it up to date, and merges it when the checks pass on GitHub |

## One task

A task is one change of one person.

| Part | Where |
|:--|:--|
| The work copy | A git worktree in `.claude/worktrees/<task>`, on the branch `akasha/<task>` (`[work]` changes both). Claude Code moves a session into it without asking |
| The board entry | A draft pull request with the label `akasha`, from the first minute. The open pull requests with the label are the board of the team |
| What the start shows | `akasha start` prints what to follow first, then the code as it is now: the guides of the team (`[guides]`), the rules for names of the languages of the scope, the usual word of nearby code for each kind of work (only where one word is usual; else the count as a fact, and no verdict), the public names of the areas of the scope (the map: names, signatures, and the first line of each description, in at most 12,000 characters), and the components that more than one area uses. The map is what the code is now, not a model |
| The records | `.docs/tasks/<task>/` in the branch while the task is in work (`[work] records`): `preview.html`, `plan.md`, `notes.md`, `review.md`, `result.md`, `summary.md`. The landing moves them to `.docs/archive/YYYY/MM/YYYY-MM-DD-<task>/` (`[work] archive`), and they merge with the change, so each change keeps why it looks as it does. No work copy holds the archive of other tasks |
| The state on this computer | `.docs/state/tasks/<task>.json`. Git ignores it |
| The state for the other computers | A hidden block at the end of the body of the pull request |

## The approval of the person

The person approves what to build. After approval, the AI handles reviews, repairs, checks and landing.
An administrator also approves a change of the core (see "The core").

- The agent engine runs `akasha preview <task>`. Akasha opens the preview and keeps its digest and, when
  available, the session that showed it.
- The person answers in the chat, in their own words and in any language. The hook of the prompt
  (`UserPromptSubmit`) keeps the message, and only that hook writes it: the agent engine cannot make one up.
- The agent engine reads the message. When it approves the preview as it is, without asking for a change, the agent
  engine runs `akasha approve <task>`. Akasha records the approval with the exact words of the person on this
  computer (`.docs/state`). The pull request and the squash commit name who approved and when. A request for
  clarification gets an answer. A request for a change gets a revised preview. Neither counts as approval.
- `akasha approve` refuses without a message of the person after the preview was shown, in the session that showed
  it, within a day. The hook also runs for prompts that the person did not type, for example the notice of a
  background task: Akasha does not keep those. Where the agent engine gives no session, the work copy of the
  session decides, and only when one preview waits.
- In a [task without a screen](#a-task-without-a-screen), the person approves the scope of the reviewed plan.
- A choice in a tool such as AskUserQuestion is not a message of the person: the AI asks for the approval in plain
  chat. The questions before the preview (who uses it, where, what) can use such a tool: they are not the approval.
- At the top of the preview, a box (`<section id="akasha-decisions">`) shows each question that the AI asked and the
  answer of the person. `akasha preview` refuses a preview without it. The digest covers the box, so the approval is
  also the record of the answers.
- The approval holds the digest of the preview that the person saw. When the preview changes after the approval, the
  task needs a new approval. The digest ignores the line ends, so an approval stays valid on another computer. A
  person who continues a task with `akasha resume` before its approval sees the preview again first.

### Selecting the tasks a question covers

When several tasks wait for approval in one session, the AI names the exact tasks before asking in chat.
Akasha does not guess from the order the previews opened. For example, a server change and a batch change
are ready. A third task about notifications also needs a decision.

1. Run `akasha preview server` and `akasha preview batch` once for their current versions.
2. Run `akasha ask server batch`. Show the two changes together and ask one question covering both. Use
   `akasha ask server` instead when the question covers only the server change.
3. If the person agrees to both, run `akasha approve server batch`. Each task gets its own approval record.
   The notifications task stays pending. A partial reply cannot approve the group. To ask about a different set,
   select that set with `ask` and wait for its own reply.

The `ask` command selects tasks. It never approves a change. Keep the selected versions in the same session
and within the usual one-day limit. Never attach a reply to tasks added later. If the target is unclear,
resolve which changes the person means. A single waiting task still supports `akasha approve <task>` after
its preview. If Akasha cannot identify the session, show and approve one task at a time. Agent results and
terminal approvals (`--here`) also stay separate and cover one task at a time.

## The preview specifies the change

The task builds the approved preview as it is, words included. So the preview is short, in the words of the screens
of the team (`[guides] preview` first), and drawn with the parts that the app already has. Below the look it has two
boxes. They are the specification, not the screen: the task never builds them.

| Box | One row for | Cells (`data-akasha-field`) |
|:--|:--|:--|
| The values `<section id="akasha-data">` | each value of the look that comes from data, marked `data-akasha-value="<key>"`, in the row `<tr data-akasha-key="<key>">` | `source` (the table and field, the API, the file), `formula`, `value` (its value now, read from the source), `check` (the query or command that gives it again) |
| The rules `<section id="akasha-rules">` | each behavior that the person can notice, in the row `<tr data-akasha-rule="<key>" data-akasha-from="person\|ai">` | `when`, `then`, `example` (one real case that a test checks as it is) |

`data-akasha-from` tells who decided a rule: `person` in an answer, or `ai` as a proposal. The person checks the
proposals; the approval makes them decisions as well.

```html
<p>Orders last month: <a href="#akasha-key-orders" data-akasha-value="orders">312</a></p>
<section id="akasha-data"><table>
  <tr id="akasha-key-orders" data-akasha-key="orders">
    <td>Orders last month</td>
    <td data-akasha-field="source">orders.id, orders.status</td>
    <td data-akasha-field="formula">orders of last month that are not cancelled</td>
    <td data-akasha-field="value">312 (2026-11-05 09:00)</td>
    <td data-akasha-field="check"><details><summary>SQL</summary>SELECT COUNT(*) FROM orders WHERE …</details></td>
  </tr>
</table></section>
<section id="akasha-rules"><table>
  <tr data-akasha-rule="empty" data-akasha-from="ai">
    <td>Proposed</td>
    <td data-akasha-field="when">a month without orders</td>
    <td data-akasha-field="then">0 and "No orders"</td>
    <td data-akasha-field="example">February 2026 → 0 · No orders</td>
  </tr>
</table></section>
```

| Akasha refuses | When |
|:--|:--|
| `akasha preview` | A preview of a full task without a rule, a rule without its three cells or without `data-akasha-from`, or a marked value without its row and its four cells |
| `akasha preview` | A task that plans a file of `[preview] data`, with a preview that marks no value |
| `akasha check` (`data`) | A change of a file of `[preview] data`, while the preview defines no value |

A quick task and an agent task have no such boxes: the preview of a quick task is the change itself, and an agent
task has no preview. Whether a source is real and a formula is right, the reviewer judges (R1), and whether the
test of a value proves it (V1). The person can run the check again.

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
| `scope` | The plan has no steps, a rule of the preview is in no step, or the task changes a file of code that no step names. A test, the sheet of an area, and the records need no step. A rule is its key in `- rules:`, with a comma between two keys: when a rule has no step, the check names each piece of those lines that it did not read as a key (`csv-filter;`). Akasha asks the first two before the review of the plan too (see "The notes between the steps") |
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
  "The notes between the steps". akasha-reviewer reviews the plan and the result. The main session talks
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

## The notes between the steps

Small changes stay with one worker until the change requires the full workflow. A full task starts a fresh
worker for each stage, including after an upgrade. Plan-only workflows skip the preview stage. Reuse the same
worker for repairs within a stage. The agent engine starts workers following the instructions in the skill
or repository. Akasha checks the handoffs and gates. The session that talks to the person keeps the approvals.

For a large build, work in the order of the reviewed plan. Give each independent block its own worker.
`akasha split` isolates disjoint scopes. The main session runs `akasha join` before the combined checks,
Build handoff and review. `akasha context --task <task>` focuses on the next unfinished step of the build.
An explicit `--scope` selects the files of an assigned block. Verify the step against the plan and its tests.

`akasha handoff` keeps the current commit and check status with the task. Both `akasha resume` and
`akasha status <task> --resume` refresh the context. The latest checked part contributes at most 600 of
the 2,000 characters in the context view. It points back to the record when more detail is needed.

Each stage adds a short part under `## Preview`, `## Plan` or `## Build`. Older seven-field notes still work.

| Required field | What to hand off |
|:--|:--|
| Facts | Evidence with file and line (`path:line`) or a source URL |
| Decisions | The choice and its reason |
| Next | Next action or test, including anything still unverified |

- `akasha notes <task>` examines the part of the step that ends: each field is there (`none` for a field with
  nothing), each fact names a file with a line, and each `path:line` of the part is in the work copy. A reference to
  a file that is not there, or to a line after its end, fails. Akasha keeps the digest of the part that passed.
- At the end of the step of the plan, `akasha notes <task>` also examines `plan.md`: it has steps, each step names
  its files, and each rule of the preview is in a step. That is what the check `scope` asks of the plan alone, with
  the same answer, so the worker repairs it in the context that wrote the plan. The status asks for no review of a
  plan that fails it: a repair after the review changes the digest of the plan, and asks for the review again.
- Akasha does not go on to the next step without the part: `akasha preview` shows no preview without the part
  Preview, no code changes without the part Plan (the gate of the build), and the status asks for the part Build
  before the review of the result. Akasha examines a part once, at the end of its step: the build moves the lines
  that the part Plan names, and that stops nothing.
- The next step starts from `akasha status <task> --brief` and the notes. It opens the lines that the notes name
  and the files that it changes, and does not explore the code again. Inside one step the same agent goes on: for
  a repair after a review, or with an answer of the person.
- The reviewer never reads the notes. They hold what the worker believes, and a mistake of the worker must not reach
  the review through them: the reviewer reads the code itself.
- A quick task has no steps and keeps no notes. A task that an Akasha before 2.0.1 started keeps none either, and
  nothing stops it. The notes are no evidence: the server does not read them.

## The progress of a task

`akasha status <task> --brief` shows the stage, the part done, the time left and where the task works.
The main session reports meaningful changes and gives the four lines on request. The pull request shows
the same information at the top, and the board has one line for each task.

An approval question needs no progress bar or percentage. The Claude Code Stop hook lets the turn end.
While a question is pending, worker reports, background events and progress updates carry no request to
approve it again. Once the person agrees, the session continues through checks and landing.

| Line | What it tells | How Akasha knows it |
|:--|:--|:--|
| The stage | Its number and name: `stage 5/8 build`. "The person's turn" when the task waits for an answer of the person, "repair N" while a repair runs | The state of the task, and the phase of the record of the usage for a repair |
| The part done | A percent and a bar, with a mark for each stage | Each stage has a fixed part. The build grows with each step of the plan that is done (it touches the files of the step, and its tests are there), and the last 5 when the checks pass. A repair moves nothing; a preview that changed after its approval moves the task back |
| The time left | About how many minutes the stages still to do take | The defaults of Akasha, or the medians of the merged tasks of the same kind on this computer once it has five of them. The wait for the person counts no minutes |
| Where it works | The areas of the files of the plan, and the step of the plan that the build does now | The steps of `plan.md` and the areas of the team (`akasha map`). Changed files of code that no step names are counted apart |

The parts of each kind of task:

| Kind | Stages and their parts |
|:--|:--|
| With a screen | preview 15 · approval 5 · plan 10 · review 10 · build 40 · result 10 · merge 5 · deploy 5 |
| Without a screen | plan 25 · review 15 · approval 5 · build 40 · result 5 · merge 5 · deploy 5 |
| Quick | build 50 · review 20 · approval 10 · merge 10 · deploy 10 |
| Agent | plan 15 · review 10 · build 40 · result 15 · approval 10 · merge 5 · deploy 5 |

The pull request and the board of another person cannot read this work copy: each write of the pull request puts
a snapshot of the progress into the stats of the task, and they show that one.

## The usage of a task

Akasha records how many tokens each phase of a task used, and who used them: the main session, the worker, the
reviewer, or another agent. It stops nothing: the record tells where a task is expensive, so that the team changes a
step after it measured it.

- Each call counts in one phase only, so the phases add up to the task. A phase that ends in `-fix` is a repair,
  and each time that it starts has its own number and its own price:

  | Phase | From | Until |
  |:--|:--|:--|
  | `preview` | The start | The person sees the preview for the first time |
  | `preview-fix` | The person sees a new version of the preview (a task without a screen: of the plan) | The next version, or the approval |
  | `plan` | The approval of the preview (a task without a screen: its start) | The verdict of the review of the plan |
  | `review` | The rounds of the reviewer of the plan | Its verdict |
  | `plan-fix` | A CHANGES of the review of the plan | The next verdict of that review |
  | `build` | The plan passed review (for a task without a screen, the person approved its scope) | The first failed check, or the review of the result |
  | `check-fix` | A failed check in the build | The checks pass |
  | `result` | The rounds of the reviewer of the result | Its verdict |
  | `result-fix` | A CHANGES of the review of the result | The next verdict of that review. A failed check in it stays in it |
  | `land` | Akasha recorded the start of the landing | The merge, a new local full check, or a return to the build |
  | `land-fix` | The landing went back, or the changed work was checked again during the landing | The next landing |

- Claude Code writes each call of a model with its tokens into a transcript file: one for a session, and one for
  each subagent. Akasha adds what tells the tasks and the phases apart, in `.docs/state/usage.jsonl` on each
  computer. A command writes an event after it moved a task: the start, a preview that the person sees (with its
  digest: the same version again starts no repair), the approval, a verdict of a review, the checks of the build
  (each run of all checks; one check alone writes none), the start of the landing, a landing that went back, the
  merge, a cancel, a handoff, and a session that takes the task. The hook at the stop of a subagent writes the
  tokens of that agent so far, and the step of its round.
- An agent that is asked again keeps its transcript, so each stop ends one round, and the calls after its last stop
  are one more round. The step of a round of a worker comes from what it ran in that round, because one worker can
  get the preview, the plan, and the build. A stop that the agent engine gives twice counts once, also its review.
- The events of the task tell the phase at each moment, each call by its own time. A reviewer always counts in
  its review (`review` or `result`), also while a repair runs. A worker counts in the phase of the task when that
  phase is a part of the step that the worker ran (a build round in a `result-fix` is that repair); else it counts
  in its own step, for example a repair of the preview after the approval. The main session and another agent
  count in the phase of the task.
- A quick task stays in the build after its change passes review and until its preview is shown. Passing a
  review does not start the landing.
- In a shared Claude session a direct Akasha shell command naming one active task counts for that task. Other
  main calls use the last recorded task event or agent round. The total shows how many main calls used that
  estimate and how many unread sources were excluded. An unread agent with no recorded owner is matched to the
  task active at its stop. The table reports agents that stopped outside a task separately.
- One answer can be in several files: a session that continues another one copies its answers, and an agent that
  starts with the talk of its session holds them too. It counts once, for the main session first.
- `akasha usage <task>` shows the table: each phase, who, and model with its rounds, its calls, its tokens, and
  an estimate in dollars at the list prices of the API, then the price of each time of each repair. The record
  itself holds tokens and the name of the model, never money. The prices are in one table of Akasha with their day,
  a cache read costs another part of the input for each model, and a model that the table does not have is shown
  with its tokens and without a price. A plan with a fixed price does not pay these dollars: they tell the size of
  each part.
- The landing writes the sums into the stats of the task when it starts, and again when it sees the merge; a
  handoff writes them too, with the phase of the task and the number of each repair so far, so that the next
  computer counts in the same phase and goes on with the next numbers. The pull request carries the sums, one part
  for each session, so that a second computer adds its own and removes nothing. The write after the merge changes
  only the usage in the block of the pull request: its title and its text stay as a person left them. `akasha retro` reads the sums from the merged pull requests. A merge that only a later session start sees leaves the sums of the
  start of the landing, and the retro tells how many tasks are so. A handoff whose pull request does not take the
  update stops, and the task stays on the computer: the next computer cannot read the record of this one.
- Claude Code removes old transcripts (after 30 days by default). Each count keeps what each source gave: the main
  session, and each agent. A source whose transcript is gone keeps what an earlier count read, and the table says
  so. Without an earlier count, the sums of the stop lines of an agent stand in, as an estimate that the table
  names: they cannot tell a copy of an answer, nor the time of each call. What Akasha cannot read at all is "not
  read" in the table, never 0.
- Codex counts too. It keeps a file for each thread of a session (`$CODEX_HOME/sessions/…/rollout-….jsonl`, by
  default in `~/.codex`) with the tokens of each answer and the model of its turn. Akasha reads the file of the
  session, and the file of each subagent whose session is that one. Each turn of a subagent is one round. A
  subagent whose own answer holds the mark of a review of Akasha is the reviewer; else it is another agent, and the
  phase of the task tells where it counts. A model that the table of prices does not have, as a model of OpenAI, is
  shown with its tokens and without a price.

## The hooks of git

The hooks of an agent engine stop a wrong command before it runs, where the engine has hooks. Git itself runs two
more, whatever started the command: an engine without hooks and a person in a terminal meet them too.

| Hook | It refuses |
|:--|:--|
| `pre-commit` | A commit on the default branch. Each change is a task on a branch of its own. A person of `[team] own_procedure` can commit there |
| `pre-push` | A push to the default branch, and a push that deletes it. Akasha lands each task |

Akasha writes the two files into the hooks folder of the repository on each computer, at `akasha setup` and at each
session start. It never replaces a hook of the team: `akasha doctor` tells which line to add to it. A hook that
cannot run Akasha lets git go on. `git commit --no-verify` goes around a hook of git, so the server check and the
watch still examine each change.

## A quick task

When a specific scope names a small local change, the CLI starts a quick task. It can include one or more
matching regression tests, for example `src/date.py` and `tests/test_date.py`. A wildcard, unknown scope or
unclassified file takes the full route. The [quick settings](team-config.md#quick) govern extra file types
and explicit preauthorization. Passing `--quick` keeps the manual report workflow.

1. Use the mapped entry and test the change. A quick change can touch up to five files and 120 added plus
   deleted lines. It cannot delete files or add product files. Protected paths, migrations, registered business
   implementations and tests, declared screens and data, contracts, public entries and files imported across areas need
   a full task. A changed mapped public signature, route or new internal dependency also needs a plan.
2. Run `akasha check`. For automatically selected tasks it writes `impact.md` and `summary.md` from the diff and
   static import graph. If the change has wider impact it preserves the edits, upgrades to full and stops for
   the required steps. For manual tasks use `akasha upgrade`. A new untracked test is included in the digest
   and preview without staging it in the user's index.
3. For a reviewed quick task the reviewer checks the diff, impact and indirect uses. Only documentation for
   people skips review. The person approves the exact diff shown by `akasha preview`. Any later edit invalidates
   the corresponding evidence.
4. For an explicitly preauthorized routine change the generated report identifies the policy and change digest.
   The personal approval and review fields stay empty. The local landing, server and watch verify the actual
   change against the trusted rules. The task still uses its own branch, product checks, CI and the merge queue.

`akasha retro` groups repeated edit failures by path and rule. A proposal needs review before the team adds a
test, decision or rule. For newer tasks it reports changed files, review rounds, duplicate candidates, declared
wrappers and median context length. The start-to-merge median appears from three samples per workflow.

## An agent task

An agent account (`[team] agents`) has no person in its session. A program, the relay, runs the session: it gives the
request of a person as a prompt, for example the diagnosis of a failed job and what to change, and it sends the answers
of the session to that person. The request decides what to make, so an agent task has no preview. The person decides
once, at the end, on the result.

| Part | How it works |
|:--|:--|
| Who | The GitHub name decides. Each task of an agent account is an agent task; a person cannot make one, and an agent account makes no other kind |
| The request | The hook of the prompt keeps each prompt of an agent session. `akasha start` writes the last prompt of the session, of the last ten minutes, into `request.md` in the records, word for word. The agent engine cannot make one up |
| The plan | As for each task: the plan, and the akasha-reviewer agent, which reads `request.md` in place of a preview. No code changes before the review passes, and the reviewer reads the result after the checks |
| The summary | `summary.md` tells the problem, the cause, what changed, what other areas it reaches, and how to undo it when a revert is not enough |
| The landing | When the checks of GitHub passed and the branch is up to date, `akasha land` stops with ASK (exit code 4) and does not merge. Where GitHub merges with its auto-merge, Akasha turns it on only after the approval |
| The result | `akasha result <task>` gives the text for the person: the summary, a link to the change between two fixed commits, and the changed files. It writes nothing into the work copy, so the checks do not run again |
| The approval | The answer of the person is the next prompt. When it approves the result, `akasha approve <task>` records it with the digest of the change and of `summary.md`. The relay can name the person on the first line: `[akasha-from: <name>]` |
| A later change | A change of the code or of `summary.md` after the approval needs a new one. A merge of the default branch keeps it: the change starts where the task meets the default branch |
| The rules | As for a teammate: the locked files and the core approval of an administrator hold |
| On GitHub | The watch reports an agent task of a person, a task of an agent account that is not an agent task, and an agent task without an approved result |

Akasha trusts the relay to give only the words of a person as prompts. The relay keeps the GitHub key and the last
word on the merge; the hooks keep a cooperative agent engine on the procedure.

## A task without a screen

For a batch job, an API or another change with no screen, an administrator can approve the scope in
`plan.md`. The AI reviewer checks the entire file. A teammate continues to use a preview.

In 2.4.1, keep `## Decisions` above `## Approach`. Describe the intended behavior and examples, changes to
data or public behavior, permissions and transfers to external systems. Keep the approved commitments there
and in the sections for public changes, risks, rollback and administrator actions. Reserve `## Approach` and
`## Steps` for implementation details. The reviewer must flag any new effect or risk buried in those details.

For example, splitting one private helper into two changes the implementation. Have the AI review the
revised plan, then continue. Sending data to a new destination changes the decision. Explain that difference
and get approval before implementing it. Name each administrator-only path explicitly in the `files` or
`tests` field of a step. Adding a protected file requires approval even if a pattern already covers it.

| Part | How it works |
|:--|:--|
| Who | Only an administrator (`[team] admins`). The session start notice identifies the account and tells the AI to handle implementation choices |
| What has no screen | `[preview] screens` names the files that make a screen. `akasha start --no-screen` refuses a start without `--scope`, a scope that holds one of them, a team without `[preview] screens`, and `--quick` with it |
| The order | Write the plan, review it until PASS, get approval for the scope, build, run checks and review the result |
| The plan | The specification: at its top each question and the answer of the person, then each value from data with its source, formula, value now, and check, and each behavior with an example. The reviewer judges the plan against the code (R1 to R4), and the result against the plan (V1, V2) |
| The approval | After review, run `akasha preview <task>` and present the scope. `akasha approve <task>` records the person's approval of the plan excluding the implementation details in `## Approach` and `## Steps`. The set of planned administrator-only paths still counts toward approval |
| A later change | Every plan edit requires AI review. The person approves again only if the approved content or protected paths change. Edits and landing require both a valid approval and a current review |
| Compatibility | Older tasks keep whole-plan approval. New plans also use it if `## Decisions` is missing, empty or repeated. Teams pinned to 2.4.0 or earlier keep that rule even with a 2.4.1 client. Update the team version and clients to use scope approval |
| The check `screen` | `akasha check` fails it when the change touches a file of `[preview] screens`. The check `data` does not run: the plan defines the values, and the reviewer judges them |
| On GitHub | The server check (`akasha check --ci`) runs the same rule for each pull request whose records hold `plan.md` without `preview.html`, `request.md`, or `impact.md`. The watch reports such a task of a person who is not an administrator, without a valid approval, or with a change of a screen file |

## What Akasha stops

| Before | Akasha stops | Why |
|:--|:--|:--|
| An edit | A change of the repository in the main checkout, or in a git worktree that is not a task, after the setup merged | Each change is a task, in its own work copy |
| An edit | A change of the code of a task before the approval and the passed review (a task without a screen requires review before scope approval) | The person decides first, and the plan is right first |
| A preview | A preview of a full task without its rules, or with a value from data that it does not define (see "The preview specifies the change") | The person approves what to make, with a way to check it |
| An edit | A change of `.env` and of `.docs/state` | Secret values, and the records of Akasha |
| An edit | In a teammate's task, a change of `akasha.toml`, `.github/`, CODEOWNERS, or a path of `[risk]` | The administrators maintain them. The AI asks with `akasha help`, and the check `admin_only` also fails on such a change |
| A command | A force push, a push to the default branch (also a plain `git push` on it), a delete of the default branch | They go around the pull request, or cannot be undone |
| A command | `git worktree add` | Akasha makes the work copy of each task, and of each part of a task (`akasha split`) |
| A command | `gh pr merge` and an approval of a pull request by the agent engine | Akasha lands each task, and needs no approval of a pull request |
| A command | A recursive delete outside the project | It deletes what Akasha cannot restore |
| After an edit | A secret key in the file | It must not go into git |
| After an edit | In a task: a rule of `rules`, `code`, `ops`, or `size` that the edited file breaks (see "The checks of the product"). The edit stays, and the message goes to the agent engine | The AI repairs it at once, and not after the checks ran |

The hooks examine the repository that a tool acts on, not only the folder of the session: a session that started in
another folder meets the same rules when it edits the repository or runs `git -C <repository>`.

The people of `[team] own_procedure` keep the own procedure of the repository: Akasha does not stop their work outside
its tasks (their own work copies, edits in the main checkout, their merges). For everyone else, Akasha's procedure
comes first, and the session start and each prompt say so. The rules on pushes, force pushes, `.env`, and
`.docs/state` hold for everyone.

Before a start, `akasha board --scope <patterns>` names each open task that plans or already changes the same files,
and the AI reads what it changes before it plans. Nobody waits, and the person decides nothing more. After an edit,
Akasha also tells the agent engine when another open task plans or changes the same file. It does not stop the work:
each task keeps its own pull request, and the task that lands later takes the earlier change.

Where no Python 3.11 or higher is on the computer, the hooks cannot run. Then the session start and each prompt tell
it to the agent engine, and each edit in a repository that uses Akasha stops, so that no step goes around Akasha
without notice.

> **CAUTION:** The hooks keep a cooperative agent engine on the procedure. They are not a sandbox.

## The core

A teammate's task can add anything. Only one kind of change waits for an administrator: a change or a delete of
existing lines of a core file. Other screens use that code, and nobody of them saw the change.

| Part | How it works |
|:--|:--|
| A core file | A file that `[core] used_by` or more other areas import (the default is 2), or a file of `[core] paths`. An area is a folder of `[core] areas`, else the first two folders of the path. Imports by tests do not count |
| Free | A new file, and new lines in a core file. `git diff --numstat` decides: a file without deleted lines is free |
| The edit | Akasha never stops it. `akasha start` names the core files of the scope, and `akasha check` names the core files whose existing lines changed, so that the AI uses that code and extends it, and does not copy it into a new function |
| The landing | Waits with BLOCKED until an administrator approves the pull request on GitHub (Review changes → Approve). Akasha asks the administrators once for each version of the work. A later change of the core files needs a new approval, and a later "Request changes" of the same administrator takes it back |
| Who is free of it | The administrators and the people of `[team] own_procedure` |

Akasha finds the users of a file in the imports of Python, JavaScript, and TypeScript. It does not see a call of an
API by its address, a table name in the text of SQL, or code in another language: for those, list the files in
`[core] paths`. The akasha-reviewer agent and the check after the deployment (`[deploy] verify`) also guard them.

## The checks

`akasha check <task>` adds the new files to the index of git, so that a check that lists the files with git sees them,
and runs the required checks of `[checks]` in the work copy. When each check passes, Akasha saves the work as a commit
and pushes it. A file that a check makes, for example `__pycache__`, never goes into a commit: Akasha tells the agent
engine to add its pattern to `.gitignore`.

The commit holds exactly the files that the checks read. Akasha notes the files of the index before the first check
and compares them after the last one. When a file changed meanwhile, the check `unchanged` fails, and Akasha makes no
commit and records no pass: an edit during the checks, another session in the same work copy, or a check that writes
a file that git tracks (a formatter that repairs: let it only report). The records that no check reads may come
meanwhile, for example `summary.md` or the answer of a review: Akasha reads them for secrets before the commit.
`plan.md`, the preview, and the request are no such records, because checks read them. The commit takes the index
alone, so a file that changes after the comparison stays out of it. A hook of git that changes the files at the
commit fails the check too, and Akasha pushes nothing.

When the checks run again on the same code and fail, the pass before it does not count any more: `akasha status`
names the failed checks of the last run, the landing stops, and the review of the result waits, until the checks pass
again. A failed run on an edit that is gone again takes no pass away.

A command that runs for minutes (`akasha check`, `akasha land`) writes only what it changed into the state of the
task. What another command saved meanwhile stays: the notes of a step, a verdict, the time of the session. A save
holds the file of the task from its read to its write, so two saves at the same moment lose nothing. When the task
ended meanwhile, or another session took it, or it went to another step, the checks record nothing, and a landing
that waits stops. A task that another command removed does not come back with a late save.

The same rules run on GitHub: the check of Akasha (`.github/workflows/akasha.yml`) runs `[checks]` with the rules of
the default branch, and the CI of the team runs its own checks (`[ci] required`). They run once for each task, at the
landing. Each commit of a task before the landing carries `[skip ci]`: the preview, the checked code, and the records.
The server asks for the review of the result, which comes after the push of the checked code, and the merge reads
only the run of the landing: an earlier run could not pass, and nothing would read it.

A check with `server = false` runs on the computers only: the CI of the team runs the same command on GitHub, and the
check of Akasha there leaves it out. For such a check, a file that a merge of the default branch brought into the
work copy since the checks passed last counts for `only_when`, as a changed file of the task does: the check never
ran on it.

## The landing

`akasha land <task> --wait 540` needs the approval, the passed review, passed checks on the current work, and
`summary.md`. Then it merges the latest default branch into the task. When that merge brought commits, it runs the
checks with `server = false` on the merged work: nothing else runs them before the CI of the team. A check that
fails there pushes nothing: the result is FAILED with the output of the check, and the merge stays in the work copy
for the repair. The same checks run when the fetch brought other rules for them and the work is the same commit. Then the landing makes the pull request ready, pushes it, and
follows the pull request. That push starts the run of the CI that the merge reads: its head commit carries no
`[skip ci]`. When the merge and the move of the records made no commit (a second landing after a repair), the landing
makes an empty one for it:

| What Akasha sees | What it does |
|:--|:--|
| A required check runs | Waits. A check that a draft skipped is not a pass: one run must really run and pass. When a check ran more than once on the head, the latest run that ended decides. A run that passed does not wait for a second run of the same commit (see `[ci]` in [team config](team-config.md)) |
| A required check failed | Stops with FAILED. The agent engine repairs, checks, and lands again |
| A required check was cancelled | Starts it again once. Cancelled again: stops with FAILED and asks for an administrator |
| A required check never ran, or waits for a runner | Waits; at the end of the wait it names the check, so that an administrator can correct `[ci] required` or the runner |
| The branch is behind the default branch | When the task is the first of the line of the landings, asks GitHub to bring it up to date. The checks run again. When GitHub does not answer, it does not merge |
| Another task came to the landing first | Waits with WAITING behind it, and does not come up to date: the task that came first merges first, so the checks of each task run again once, not at each merge of another task. Nothing wakes a task that waits: when the command ends, `akasha land <task> --wait 540` again goes on from the same place of the line |
| The first task of the line cannot go on | The landing that waits behind it goes on without it: a failed check, a conflict, a wait for a person, or no step for three minutes after its turn came. A comment on that pull request tells it (and the label `akasha-skipped`), and its auto-merge goes off. Its next `akasha land` puts it at the end of the line |
| A conflict | Stops with CONFLICT. The next landing brings the latest default branch into the work copy and names the files |
| The work copy changed during the landing | Stops with BLOCKED: the change needs its checks first |
| The task changes existing lines of the core, and no administrator approved it | Stops with BLOCKED, and asks the administrators on the pull request once for each version of the work. The AI tells the person and lands again later |
| A rule of the repository on GitHub asks for a review | Follow the PR link, obtain the required review and run `akasha land <task>` again |
| The team uses GitHub rules and protection cannot be confirmed | Wait without requesting a new merge. Run `akasha land <task>` after access recovers. A team explicitly using Akasha rules keeps its existing checks and watch |
| Everything passed | Asks GitHub to merge the pull request as one squash commit, with the summary as its body. The task ends only when the pull request says that it is merged: until then Akasha deletes no branch and no work copy, sends no second request, brings no branch up to date, and says WAITING at the end of the wait with what it sees (a merge queue, or a GitHub that merges a moment later). Another head, a conflict, a draft, a failed check, or a change of the work copy ends that wait, and the landing judges the pull request anew. When no queue holds the pull request and it stays open, `akasha check <task>` and a new landing ask GitHub again |
| `[deploy] workflow` is set | After the merge, waits for the deployment and says DEPLOYED, DEPLOY_FAILED, or DEPLOYING, or VERIFY_FAILED with `verify` (next row) |
| `[deploy] verify` is set, and the deployment passed | Runs the command at the top of the main checkout. It passes: DEPLOYED. It fails: VERIFY_FAILED, and the AI asks an administrator and offers to undo the change |

No person reviews the pull request, except a change of existing lines of the core: an administrator approves it (see
"The core"). The preview approval of the person, the plan check of the second AI, and the checks of the team guard
each task. The parts that only an administrator changes never reach the landing from a teammate's
task: the guard stops the edit, and the check `admin_only` fails.

Who merges depends on GitHub. Before each landing, Akasha asks GitHub whether its protection of the default branch
requires each check of the team:

| Repository | Who merges |
|:--|:--|
| The protection requires the checks of the team (public, or private on GitHub Pro, Team, or Enterprise, after `akasha setup --apply`) | GitHub, with its auto-merge and branch protection, as the person who landed |
| No protection, or one without these checks (a private repository on GitHub Free, or before `--apply`) | Akasha, on the computer of the person, after the same examination. A watch workflow reports each change that went around the rules, and asks the rules of the code (`rules`, `code`, `ops`, `size`) of each commit again: a commit can come without the answer of the check of its pull request, and each later check looks only at what its own change makes new. It reads no file in the folders of the records of the tasks, and the limit of the lines of one task is off there |

In both cases the merge comes from the account of the person, so the workflows after a merge start, for example a
deployment. Where Akasha merges, a merge happens only while `akasha land` runs: a change that waits for its checks
merges when the AI of the person who holds it lands it again, in the same session or when the person asks it to
continue in a later one.

Akasha never removes work that did not reach GitHub: when a pull request merged or closed, or another person took the
task, while the work copy has an edit or a commit that GitHub lacks, Akasha keeps the work copy and says so, with
what GitHub lacks: the files without a commit, or the commit of the work copy and the head of the pull request. A
commit that the default branch holds is on GitHub. A work copy that the session works in stays until `akasha tidy`:
the landing recorded the merge, so the next session start removes it and asks GitHub nothing, also when GitHub is
slow. A task that waits for its deployment stays until the landing sees the end of the deployment, also across a new
session.

## Many people at the same time

Each person, from any team, holds their own tasks. Any number of tasks can be open at once.

| Situation | What happens |
|:--|:--|
| A new task plans files that open tasks already plan | `akasha start` and the board show those tasks and their holders |
| Tasks change the same file | Before the start, the AI reads what the other task changes. The hook tells each task after the edit. Each keeps its own pull request: a task that lands later takes the earlier changes, or stops with CONFLICT, and its AI keeps the changes of both sides, checks again, and lands |
| Several tasks are ready at once | They merge one by one, in the order in which they came to the landing. Only the first one comes up to date with the default branch; the others wait for their turn, so no merge starts the checks of each other task again. The line is no lock: each computer reads the pull requests and counts in the same way |
| A person stops, and another person or computer continues | `akasha handoff <task>` saves the work and frees the task. `akasha resume <task>` continues it anywhere |
| Another person took a task with `akasha resume --force` | The old computer stops pushing, landing, and closing it, and removes its copy at the next session start |
| A task name is already in use | The start refuses the name: on the board, on the server, and in the records of an earlier task |
| A task needs what only an administrator can do | `akasha help <task> "<text>"` asks the administrators on the pull request: a file that only they change, a check or a deployment that is broken for each task, a step on the server. A question about the business goes to the person who asked for the change |

## Workers at the same time: the parts of a task

A large task can go to several workers (AI agents) at the same time, for example one for the server and one for the
screen. The person approves one preview and the reviewer passes one plan for the whole task; the parts share them.

| Part | How it works |
|:--|:--|
| When | After the approval and the review: `akasha split <task> <part> --scope <patterns>` refuses a task that is not ready to build, and a quick task |
| The work copy | `<work folder>/<task>--<part>`, on the local branch `<branch of the task>--<part>` from the work of the task so far. It never goes to GitHub and never shows on the board |
| The files | Each part has a scope, and no two parts have the same files: a scope that holds a file or a pattern of another part is refused. An edit outside the scope stops, so that the parts do not conflict. The records of the task change only in its own work copy |
| The rules | The rules of the task hold in each part: the files of the administrators, and the build only after the approval and the review |
| The join | `akasha join <task>` saves each part, merges it into the work copy of the task, and removes it. A conflict with the work copy of the task stops the join with the files, and the work copy stays as before that part |
| The landing | Waits until each part joined, then runs as for each task: one pull request |
| Cancel and hand off | `akasha cancel` removes the parts; a part with work that did not join needs `--force`. `akasha handoff` needs the join first, because the parts are only on this computer |

## Where Akasha keeps its data

| Data | Where | In git |
|:--|:--|:--|
| Team rules | `akasha.toml` | Yes |
| Records of a task in work | `.docs/tasks/<task>/` | In the branch of the task only |
| Records of each merged task | `.docs/archive/YYYY/MM/YYYY-MM-DD-<task>/` | Yes, with the change |
| The board | Open pull requests with the label `akasha` | GitHub |
| Task state | `.docs/state/` on each computer, and the block in the pull request | No |
| Problems for the retro | `.docs/state/trace.jsonl`, and the stats in the merged pull requests | No |
| The usage of each task | `.docs/state/usage.jsonl`, and its sums in the stats of the pull request | No |
