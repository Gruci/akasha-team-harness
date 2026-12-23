**English** | [한국어](README.ko.md)

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha lets your whole team build one product with AI: sales, operations, finance, and developers.">

<h3>Turn the exceptions your team knows by heart into product behavior and tests.</h3>

<img src="https://img.shields.io/badge/version-2.4.2-7c3aed" alt="Version 2.4.2">
<a href="#license"><img src="https://img.shields.io/badge/license-MIT-22c55e" alt="MIT license"></a>
<img src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white" alt="Python 3.11 or later">
<img src="https://img.shields.io/badge/engines-Claude%20Code%20%C2%B7%20Codex-111827" alt="Engines: Claude Code and Codex">

[How It Works](#how-it-works) · [How You Use It](#how-you-use-it) · [Quick Start](#quick-start) · [Many People](#many-people-at-the-same-time) · [Docs](docs/README.md)

</div>

Akasha is an open-source tool for teams building one product with Claude Code or Codex. People in finance, sales and operations can spot a mistake in a familiar example. The agent turns their correction into code and tests that teammates can find in the same GitHub repository.

## “We already closed December.”

In this fictional example, a finance specialist asks Claude Code to put December’s settlement fees on a dashboard. The preview shows **₩120,000**. It excludes every cancelled payment. The specialist spots a problem.

> That payment was cancelled in January, after we closed December. Leave December alone and deduct the fee in January.

The agent shows what happens if only the cancellation date changes. December payments total ₩25 million, one ₩1 million payment is cancelled, and the fee is 0.5%.

| When the payment is cancelled | December fees | January adjustment for this payment |
|---|---:|---:|
| In December, before close | ₩120,000 | ₩0 |
| In January, after December closes | **₩125,000** | **−₩5,000** |

Once the specialist approves the revised preview, the agent applies the rule to the dashboard and adds tests for both cases. The specialist has no extra documentation to write or rules to register.

**The next month, someone in operations asks Codex to export the dashboard fees to CSV.** The first change has merged into the same repository. Codex finds the dashboard calculation, reuses it and tests both cases against the CSV. This team has enabled [shared definitions](docs/team-config.md#definitions), so the agent links the calculation and tests that both features use under “Monthly settlement fees.”

When the planning team asks for a sales performance report, the agent looks for the team's reporting rules first. If those rules settle the question, the agent follows them. If the treatment of cancellations is still open and affects the result, the agent asks about the difference.

> Deducting the January cancellation from December sales would bring December fees down to ₩120,000. Should the sales report keep December at ₩125,000 as finance does, or deduct the fee from December?

Akasha checks that tests reference the rules and values marked in a preview. Running the tests and reviewing the results establishes whether the amounts match the examples.

* * *

## How It Works

<img src="docs/readme/with-and-without.svg" width="900" alt="Same request, same AI, different result. Without Akasha, the AI builds what it guessed, changes other screens on its own, breaks something that used to work, and goes live with nobody checking. With Akasha, the person approves exactly what they will get, only that gets built, changes to shared parts wait for a developer, and it goes live only when the team's checks pass.">

Many people can do this at the same time without stepping on each other: [see how](#many-people-at-the-same-time).

* * *

## How You Use It

### Contribute an example

Start with a discrepancy you recognize. You can add exceptions as you see the result.

> When I rerun last month’s report, the total changes. Show me which payments made the difference.

- **Working directly in the repository?** [Join the team](#join-an-existing-team), describe the task and flag anything wrong in the preview. Asking for a change is separate from approving it.
- **No repository access?** Share an anonymized example with a teammate who has access. They can open their own task. Your example does not count as your approval.
- **Connecting a workplace chat tool?** Your team must provide a [relay and an agent account](docs/admin.md#agent-accounts). For this path, the person approves the result before merge.

### Who reviews what?

| Change | Requester | Akasha and the agents |
|---|---|---|
| A routine edit the team has preauthorized | No individual sign-off | Check the actual diff against the policy and run checks |
| A small fix in one area | Review the change | Assess impact, run checks and obtain code review when required |
| A new screen or business rule | Review the preview and business decision | Review the plan, implement, test and review the result |
| A teammate edits existing shared logic | Confirm business decisions as needed | Request an admin review on the PR when required |

These examples cover direct teammate requests. The routine allowlist starts empty. When a small fix grows in scope, Akasha can keep the edits and switch to the full workflow. Existing GitHub review requirements still apply.

## Quick Start

> **Installing 2.4.2** · Check that the version is listed in [public releases](https://github.com/Gruci/akasha-team-harness/releases) before using the pinned command below.

One GitHub repository admin starts setup. You need Git, GitHub CLI (`gh`), Python 3.11+ and either Claude Code or Codex. Sign in with `gh auth login` and open the root of the target repository.

**Claude Code** — Run these commands in Claude Code for the initial setup.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

**Codex** — Install Akasha in the Python environment that runs your hooks. On Windows, replace `python3` with `py -3`.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.4.2"
python3 -m akasha setup --dry-run
```

Ask your chosen agent to prepare the setup.

> Set up Akasha for this repository. First show me which files and GitHub settings would change and where our existing policies conflict. Group the decisions you cannot infer from the repository into one question.

The admin reviews the proposed changes and merges the setup PR. Before inviting teammates, check the [admin guide](docs/admin.md) for required checks, branch protection and where records are stored.

## Join an existing team

Install Git, GitHub CLI and Python 3.11+. Run `gh auth login` with a GitHub account that has write access. Pull the default branch after the setup PR merges. Follow the instructions for your tool.

- **Claude Code** — In a terminal at the repository root, run `claude plugin marketplace add ./.github/akasha` and then `claude plugin install akasha@akasha`.
- **Codex** — Use the install command in the repository's `AGENTS.md` for the version your team pinned. Open a new session and run `python3 -m akasha doctor`. On Windows use `py -3` in place of `python3`.

Start with a real task in your own words.

> Export the dashboard fees to CSV. Keep the filters and calculation rules used on screen.

## Before rollout

- Previews, plans and summaries enter Git history. Agent tasks also store the original request. Use examples without personal data or secrets.
- Hooks guide and constrain the workflow. Your team manages access control and isolation.
- Where GitHub cannot enforce checks before a merge, Akasha's watch can flag changes after a push. It cannot prevent a manual merge.
- A merged PR and a successful deployment are separate events. Connect your deployment workflow to report deployment results.

* * *

## Under the Hood

### Starting a change in 2.4.2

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

### Approving parallel tasks

If three tasks are ready and you want two of them, the AI can show those two together. It runs
`akasha ask server batch` after their previews, asks once, and runs `akasha approve server batch` after
you agree to both. The third task stays pending. A progress update or background notification needs no reply.

For a [task without a screen](docs/how-it-works.md#a-task-without-a-screen), you approve the behavior and
risks. The AI reviews the full plan again when implementation details change. If the approved scope holds,
the work continues through checks and landing. `akasha retro` reports repeated requests and reapproval reasons.
Existing teams should [update the team version and clients](docs/admin.md#change-the-rules-or-update-akasha)
and fill in `## Decisions` for new tasks. Tasks already underway keep their original approval rules.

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
- If GitHub protection cannot be confirmed, Akasha waits before requesting a new merge. If a required review is pending, the agent runs `akasha land` again after approval.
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

| Version | Changes |
|:--|:--|
| **v2.4.2** | Agents scope business rules without asking people to maintain a registry. Improved Korean lookup, new definition proposals and setup previews that preserve team settings. Akasha waits when protection is unclear. If GitHub requires a review, the agent resumes landing after approval. |
| **v2.4.1** | Target one task or approve an explicit group in chat, keep progress reports free of repeated questions, and track reapproval reasons and repeat requests in `retro`. For tasks without a screen, people approve the scope and AI reviews the implementation plan. A session start reads its tasks at the same time, limits each wait, and repeats no cleanup after a compact. |
| **v2.4.0** | Focused context, reuse guidance, impact-based workflows, short handoffs between stages and lessons for review |
| **v2.0.0** | The product stays consistent while many people build it at the same time |

[All releases](https://github.com/Gruci/akasha-team-harness/releases)

* * *

<div align="center">

*People decide what to make, once, on what they can see. The AI decides how. Each change keeps one clear record.*

## License

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · MIT License

</div>
