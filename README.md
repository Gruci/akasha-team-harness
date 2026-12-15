**English** | [한국어](README.ko.md)

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha lets your whole team build one product with AI: sales, operations, finance, and developers.">

<h3>Your whole team can build with AI,<br>without the product drifting.</h3>

Every AI session can find the team's decisions and use existing code.<br>
Small fixes stay short. Changes that affect other features get a closer review.

<img src="https://img.shields.io/badge/version-2.4.0-7c3aed" alt="Version 2.4.0">
<a href="#license"><img src="https://img.shields.io/badge/license-MIT-22c55e" alt="MIT license"></a>
<img src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white" alt="Python 3.11 or later">
<img src="https://img.shields.io/badge/engines-Claude%20Code%20%C2%B7%20Codex-111827" alt="Engines: Claude Code and Codex">

[How It Works](#how-it-works) · [How You Use It](#how-you-use-it) · [Quick Start](#quick-start) · [Many People](#many-people-at-the-same-time) · [Docs](docs/README.md)

</div>

```
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

* * *

## How It Works

<img src="docs/readme/with-and-without.svg" width="900" alt="Same request, same AI, different result. Without Akasha, the AI builds what it guessed, changes other screens on its own, breaks something that used to work, and goes live with nobody checking. With Akasha, the person approves exactly what they will get, only that gets built, changes to shared parts wait for a developer, and it goes live only when the team's checks pass.">

Many people can do this at the same time without stepping on each other: [see how](#many-people-at-the-same-time).

* * *

## How You Use It

| 1 · Say what you want | 2 · Check the preview | 3 · It goes live |
|:--|:--|:--|
| In Claude Code or Codex, in your own words | It opens in your browser: the screen, and where each number comes from | When your team's checks pass. You get a short note of what changed |
| *"Add a monthly fee total to the board."* | *"Build it like this."* | *"Live. Monthly fee total added."* |

* * *

## Quick Start

**1. The administrator — once per repository**

Install the plugin, open the repository, and say **"Set up Akasha"**. Then the AI

- asks for the administrators, the risky parts, the check commands, what each computer needs, and the team documents
- lines up the own agent rules of the repository with Akasha
- sets up GitHub, and opens a pull request with the files. Merge it after its checks pass.

For a repository that starts now, say **"Set up Akasha for a new repository"**. The standard comes before the
first code: a structure guide with fixed rules and your answers, one list of the meanings that several screens
share, and the tests and the lint of each language as required checks.

**2. Each teammate — once**

Install the plugin, log in with `gh auth login`, and open the repository.<br>
The repository already registers the plugin. If something is missing, the AI tells you.

**3. Ask for a change**

```
Add a button that downloads the order list as a CSV file.
```

The AI asks until it is clear, then opens a preview in the browser.<br>
Approve it in your own words, in any language, or tell what to change.<br>
The AI does the rest, and tells you when the change is merged and when it is live.

> **NOTE:** Python 3.11 or later (the hooks find it as `py -3`, `python3`, or `python`), git, GitHub, and the GitHub
> CLI `gh`. Codex also needs `pip install "git+https://github.com/Gruci/akasha-team-harness@v2.4.0"` in that Python
> once (on Windows `py -3 -m pip install …`). After that a session start of Codex installs the version of the team by itself.

* * *

## Under the Hood

### Starting a change in 2.4.0

`akasha start` surfaces relevant rules, business definitions, public entries, importers and tests.
Reuse an existing entry first. Extend it when the new case serves the same responsibility. Add local code when
the behavior really differs. For example, a monthly fee display can call the existing fee calculation and check
its examples before rendering a value.

```sh
akasha context "monthly fee" --scope domains/billing/fee.py
akasha find fee
akasha start "Fix a typo" --scope docs/help.md
```

| Actual change | Workflow |
|:--|:--|
| Small change covered by the team's `[quick] routine` policy | Build → check → land. No personal approval is recorded |
| Local fix in one area | Build → check → review and approve the diff → land. Human-readable documentation alone skips the review |
| Screen, business rule, shared entry, new structure or uncertain impact | Use the full workflow below |

The routine list starts empty. Small changes have at most five files and 120 added plus deleted lines.
A matching regression test can accompany the fix. If `check` detects wider impact, an automatically classified
task switches to the full process and keeps the edits. Select `--full` up front for a new decision. Every path
keeps the isolated work copy, checks on the latest branch and the merge queue.

### Full workflow

| Step | Who | Gate |
|:--|:--|:--|
| 1.&nbsp;Request | The person says what they want | — |
| 2.&nbsp;Preview | The AI makes a preview: the look, the values, the rules. The person checks it | The person approves it in the chat |
| 3.&nbsp;Plan | The AI looks at the map and the code that exists, then writes the plan as a work order: steps with their files, rules, and tests | A second AI checks it until it passes. A later change of the plan or the preview needs the check again |
| 4.&nbsp;Build | The AI builds the steps in its own copy | No code before steps 2 and 3 |
| 5.&nbsp;Check | The checks of the team run, then the checks of the product: a test for each rule, the steps of the plan, the map, the rules of operation, and the sizes. Then the second AI reads the result | Each check passes, and the second AI passes the change itself |
| 6.&nbsp;Land | The pull request comes up to date and merges, in the order in which the tasks came | The checks pass on GitHub, and the records of the task hold the approval and the reviews of this version |

The hooks hold the AI on these steps.

- They keep the message of the person for the approval, and record the verdict of the second AI.
- They stop a change of the code before the gates.
- They stop a change in the main checkout, or in a work copy outside Akasha.
- They stop a force push, a push to the default branch, and a merge by hand.
- The same rules hold for a session in another folder that changes this repository or uses `git -C`.

One worker handles a small change. Full tasks use a fresh worker for preview, plan and build, including when a
quick task grows. Each stage hands off facts, decisions and next actions. Large builds can use `split` for
independent blocks with disjoint files, then `join` for combined checks. Both `--full` and `--staged` request
the full workflow.
`akasha status <task> --resume` refreshes the context. Keep a choice and its reason in the optional `decisions`
list of the existing `area.toml`. `akasha retro` proposes lessons for team review when mistakes repeat.

The rules are outside the agent engine: in the commands, in two hooks of git, and on the server. An engine that
reads no instruction of Akasha still meets them, and so does a person in a terminal.

[How it works](docs/how-it-works.md) tells each detail.

* * *

## The Map of the Product

An AI starts each task without a memory. Without a map, new code goes into the nearest folder, and the same work
appears in two places. So each area of the product has a sheet, `area.toml`, in its own folder:

```toml
purpose = "Takes an order and changes its state"    # one line: what the area keeps
uses = ["catalog", "payments"]                      # the areas that its code calls
tables = ["orders", "order_items"]                  # the tables that only this area writes
```

`akasha map` joins the sheets with the code, on any computer and for any agent engine:

```
domains/orders — Takes an order and changes its state
  entry domains/orders/api.py · uses catalog, payments · 42 files · 18 public names · writes orders, order_items
domains/catalog — Keeps the products and their prices
  entry domains/catalog/api.py · uses none · 27 files · 11 public names
```

| A change | What happens |
|:--|:--|
| New code inside an area | Free |
| Code in a new folder outside each area | The check fails: it goes into the area that keeps that work |
| A new area, or one area starts to use another | The sheet changes, and an administrator approves it at the landing |
| A new public name of an entry | It needs one line that tells what it gives: the map shows that line |
| Code of one area writes a table of another | The check fails |

The check looks only at what a change makes new, so a repository with old code draws its map at any time:
`akasha map --draft` writes the first sheets from the code. Akasha reads the names and the imports of Python,
JavaScript, TypeScript, Java, Kotlin, and Go; in another language the sheets and the folders still make the map.

* * *

## Many People at the Same Time

<img src="docs/readme/how-it-works.svg" width="1000" alt="Several teams and an agent ask at the same time. Each person only approves a preview; the person who asked the agent approves its result before the merge. For each task an AI plans, a second AI checks the plan, the AI builds and tests, and the second AI checks the result. When two tasks plan the same file, each AI reads the other's change first. The tasks merge into one product one by one, and each later one is first updated from main and checked again.">

Each person, from any team, works on their own task at the same time as the others.

| Situation | What happens |
|:--|:--|
| A new task plans the files of open tasks | The board shows those tasks and who holds them, and the AI reads what they change before it plans |
| Tasks change the same file | Each AI hears of it. Each task keeps its own pull request: the later one takes the change, and its AI resolves a conflict and checks again |
| Several tasks are ready at once | They merge one by one, in the order in which they came. Only the first one comes up to date, so a merge does not start the checks of each other task again |
| Several sessions on one computer | A task belongs to the session that works on it. Another session cannot edit it, and takes it only when the person asks |
| The records of many tasks pile up | The records of a merged task move to an archive that no work copy holds. Old records are no input of a new task, however many there are |
| A person stops, and another continues | `handoff` frees the task, `resume` continues it anywhere |
| A task name is in use | The start refuses it, and the AI picks another |
| Several sessions start on one computer | A new session asks the person about an open task that nobody works on: continue it, cancel it, or leave it |
| A task needs what only an administrator can do | The AI asks the administrators on the pull request. A question about the business goes to the person who asked |

* * *

## Who Does What

A team has three roles: the administrators, the teammates, and the agent accounts.

| Who | Does | Does not have to |
|:--|:--|:--|
| **Administrator** | Keeps the rules: Akasha, the map, the database, and the deployment. Approves a change of the structure | Review any task, or answer how to build one |
| **Teammate** | Says what to make, and approves the preview | Read code or review plans |
| **Agent account** | A program runs it, for example an operations agent: it works from the request of a person, and that person approves the result before the merge | Make a preview |

Each person keeps their own agent settings (`.claude/settings.local.json`, `CLAUDE.local.md`) out of git, so each
person can tune the harness freely.

* * *

## Server Rules

| Repository | What stops a bad merge |
|:--|:--|
| Public, or private on a paid GitHub plan | **GitHub**: branch protection and the required checks |
| Private on GitHub Free | **Akasha**: merges only after the checks pass |

- On GitHub Free, a watch workflow also reports each change that went around the rules, and each commit that breaks a rule of the code.
- The setup tries GitHub first, and records which one applies.
- Before each landing Akasha asks GitHub again, and merges itself where the protection is weak.
- The merge comes from the account of the person, so the workflows after it start, for example a deployment.
- With `[deploy] workflow`, Akasha waits for the deployment and tells when the change is live.

* * *

## What Akasha Guarantees, and What It Does Not

| Guarantees | How |
|:--|:--|
| An approval comes from the person | Only words typed in the session that showed the preview |
| The person approves a specification, not only a picture | Akasha refuses a preview without rules, or with a value from data that has no source, formula, value, and check |
| The code waits for the approval and the plan check | The guard stops each edit of the code before both |
| A change that failed the checks does not merge | The required checks must really run and pass on GitHub |
| A change without a task, or with old evidence, does not pass | The check on GitHub reads the approval and the two reviews from the records of the task. A preview that changed after the approval fails, and so does a plan that changed after its review, or code that changed after the review of the result |
| Each rule that the person approved has a test | The check fails for a rule or a value of the preview without a test that carries its mark |
| New code is in its place | The check fails for code in a new folder outside each area, and for a new use of another area that the map does not name |
| A change stays small | The check fails for a task over the limit of size, a function over its limit, and a long file that grows |
| A copy of existing code needs a reason | A new public name with the same name or the same body as existing code fails the check, until the plan tells why it is there |
| Only an administrator changes the risky parts | A teammate's task stops at the database or the deployment |
| Each change can be found and undone | One squash commit with its summary and records |

| Does not guarantee | Know this |
|:--|:--|
| A sandbox | The hooks keep a cooperative AI on the steps |
| The meaning of an approval | The AI judges it. The pull request names who approved and when; the exact words stay on the computer of the session (`.docs/state`) |
| Who typed | The records stop evidence that is missing or old. They do not prove who the person was |
| Good design | Akasha shows the map, the code that exists, and the standard of the team, and checks what a machine can see. It does not make an AI design well |
| A product that runs | Akasha sees the lines of a change, not a server. It stops a migration that removes a column, a setting that no file names, a call without a time limit, and a silent error; the deployment, the monitoring, and the capacity are of the team |
| Protection before a merge on GitHub Free | A person can merge by hand. The watch reports it |
| The business logic | The preview, the plan check, and the checks examine it |
| The data | Undoing code does not undo data. Mark the database risky |

* * *

## More

| | |
|:--|:--|
| [How it works](docs/how-it-works.md) | The steps, the gates, the landing, and where Akasha keeps its data |
| [Set up a team](docs/admin.md) | The setup, the server rules, a team with its own CI, the retro |
| [Team config](docs/team-config.md) | Each key of `akasha.toml` |
| [Commands](docs/commands.md) | Each command of Akasha |

* * *

## Changelog

**[v2.4.0](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.4.0)** · Focused context, reuse guidance, impact-based workflows, short handoffs between stages and lessons for review

<details>
<summary>Previous versions</summary>

| Version | Changes |
|:--|:--|
| **v2.3.0** | A pass of the checks holds for exactly the files of its commit, and a review for exactly what it read |
| **v2.2.0** | The rules of one file right after each edit, and the rules of a team as tables of `akasha.toml` |
| **v2.1.1** | Minor bug fixes of 2.1.0 |
| **v2.1.0** | A test step before the commit |
| **v2.0.0** | The product stays consistent while many people build it at the same time |

<details>
<summary>What v2.3.0 repairs, and what changes for a team that raises its version</summary>

What it repairs:

- A file that changed while the checks ran went into the commit with their pass. The commit holds exactly the files that the checks read now. A change during the checks fails the new check `unchanged`, and Akasha makes no commit
- A change of only `plan.md` or the preview after the checks passed counted as a change of the records, and no check ran again
- The review of a result held only the lines of the change. A plan or a preview that changed after it kept the pass, and so did a binary file with new content. The digest of a result holds the plan, what the plan answers, and the content of each changed binary file now
- A file named `latest.py` or `inspector.js` counted as a test for the check `proof`. Akasha reads the words of the name now
- Two rows of a preview with one key passed, and only the last one counted
- A PASS or N/A row of a reviewer without evidence counted. The server and the watch ask the same of each review that this version writes
- `akasha check` and `akasha land` wrote their copy of the task over what another command saved while they ran: the notes of a step, a verdict. A save writes only what its command changed now
- A merge request that GitHub only took (a merge queue) ended the task and deleted its branch, which closes the open pull request. The task ends only when the pull request says that it is merged
- After the checks passed and then failed again on the same code, the pass stayed, and the landing went on. That pass does not count any more, and `akasha status` names the failed checks of the last run
- `akasha review` printed the verdict of the plan after it reviewed a result
- A quick task that waited for the person showed the stage of the build
- `akasha retro` could not tell which version made the tasks slower. It tells the time from the first approval to the merge for each version now

What changes for a team:

- Before upgrading, check the open pull requests and land those that are nearly ready. Open tasks whose results passed review under 2.2 need a new result review because the digest format changed. Plan and quick reviews still count if their inputs match. A task that raises the team version from below 2.3 to 2.3 or later, or lowers it back, uses the older digest
- Run formatters in report-only mode (`--check`). If a team check leaves a tracked source file changed, the full `akasha check` run fails at `unchanged`
- Rename any team check called `unchanged`. Akasha now reserves that name
- Outside `test/`, `tests/` and `__tests__/`, `proof` looks for a whole word (`test`, `tests`, `spec` or `specs`) in the filename before the final extension. It accepts `order_test.go`, `OrderTest.java`, `OrderTests.cs` and `order.spec.ts`. It skips `smoketest.py` and `conftest.py` outside those folders
- Each key must be unique within its table of rules or values. If an approved preview repeats a key in one table, fix it and get approval again
- Once the plan passes review, `akasha review <task> --verdict` can only review the result. Wait for `akasha check <task>` to pass and keep the work copy clean

</details>

<details>
<summary>What v2.2.0 repairs in the rules of the code</summary>

- A file of 800 lines did not pass the limit 800: Akasha counted one line too many. A team that set `[size] file` one higher for that sets the real number now
- A function inside an `if`, a `try`, or a `with` at the top of a file or of a class had no limit
- Of two functions with one name, a getter and its setter, only the last one had a limit
- A file with a byte that is not UTF-8 parsed for Akasha, and no Python imports it
- The rule `undefined` asked nothing of a file that calls `vars(x)`
- The rule `header` read only a first line that ends with the path, and took an address for a path
- A second class got the function inside a function of an old one, and the rule `nested` said nothing
- The rule `tls` and the rules of the team took a line for a comment by its start. So a line of Python that starts with a star (`*args, verify=False,`), a line that starts with `#` inside a text of more lines of Python (a prompt), the code after `/* … */` on the same line, and the heading of a document passed. Akasha reads where a comment starts and ends in the language of the file
- A file larger than 1 MB passed the rules of the code and of the team without a word. A note names it now, also in the server check
- The limit of a function did not hold in a Python file that names another encoding than UTF-8
- A commit that came to the default branch without the answer of the check of its pull request kept what it broke, and no later check named it. The watch asks the rules of the code of each commit, and reports what it breaks
- The watch said "reported" also when GitHub made no issue. The run fails now, and its log holds the report
</details>

<details>
<summary>What v2.1.1 repairs</summary>

- The hook at the end of a turn stopped a turn at each new stage. It stops a turn only when the task waits for the person
- After the review of the result, a task showed the build again, and the first landing asked for a check again
- A `summary.md` that was written while a check ran went into `.git/info/exclude`
- A landing that started in its work copy could not remove that folder after the merge
- The branch of a cancelled task stayed on the server
- Akasha did not tell why GitHub did not take an update of a pull request. This occurs with a gh before 2.73, and `akasha doctor` tells it
- A task that was resumed came back before its plan, and nothing told it
- After a handoff, the next session start could remove the work copy on the computer that resumed the task
- The usage counted the agents of Claude Code itself as agents that Akasha did not read, and an agent with a name as "other"
- The worker could not write `summary.md`. The main session writes it
</details>

[All releases](https://github.com/Gruci/akasha-team-harness/releases)

</details>

* * *

<div align="center">

*People decide what to make, once, on what they can see. The AI decides how. Each change keeps one clear record.*

## License

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · MIT License

</div>
