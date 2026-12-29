# Requests, previews and approvals

[All guides](../README.md) · [How it works](../how-it-works.md)

[The principle](#the-principle) · [One task](#one-task) · [The approval of the person](#the-approval-of-the-person) · [The preview specifies the change](#the-preview-specifies-the-change)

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
imports and optional [team knowledge](../team-knowledge.md). The index is disposable. An import by a test is a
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
of a failed job: the person approves its result before the merge (see [An agent task](task-types.md#an-agent-task)). An administrator is a
developer. For a change without a screen, the AI shows the administrator the scope of the reviewed plan
(see [A task without a screen](task-types.md#a-task-without-a-screen)). An administrator keeps the rules, and is no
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
An administrator also approves a change of the core (see [The core](checks.md#the-core)).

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
- In a [task without a screen](task-types.md#a-task-without-a-screen), the person approves the scope of the reviewed plan.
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
