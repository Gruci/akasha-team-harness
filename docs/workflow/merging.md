# Merging and parallel work

[All guides](../README.md) · [How it works](../how-it-works.md)

[Many people at the same time](#many-people-at-the-same-time) · [The landing](#the-landing) · [Workers at the same time: the parts of a task](#workers-at-the-same-time-the-parts-of-a-task)

[Full diagram in English](../readme/how-it-works.svg) · [한국어 상세 그림](../readme/how-it-works.ko.svg)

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
| A required check runs | Waits. A check that a draft skipped is not a pass: one run must really run and pass. When a check ran more than once on the head, the latest run that ended decides. A run that passed does not wait for a second run of the same commit (see `[ci]` in [team config](../team-config.md)) |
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
[The core](checks.md#the-core)). The preview approval of the person, the plan check of the second AI, and the checks of the team guard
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
