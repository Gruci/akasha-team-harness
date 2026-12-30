# Git hooks, protected code and required tests

[All guides](../README.md) · [How it works](../how-it-works.md)

[The hooks of git](#the-hooks-of-git) · [What Akasha stops](#what-akasha-stops) · [The core](#the-core) · [The checks](#the-checks)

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

## What Akasha stops

| Before | Akasha stops | Why |
|:--|:--|:--|
| An edit | A change of the repository in the main checkout, or in a git worktree that is not a task, after the setup merged | Each change is a task, in its own work copy |
| An edit | A change of the code of a task before the approval and the passed review (a task without a screen requires review before scope approval) | The person decides first, and the plan is right first |
| A preview | A preview of a full task without its rules, or with a value from data that it does not define (see [The preview specifies the change](approvals.md#the-preview-specifies-the-change)) | The person approves what to make, with a way to check it |
| An edit | A change of `.env` and of `.docs/state` | Secret values, and the records of Akasha |
| An edit | In a teammate's task, a change of `akasha.toml`, `.github/`, CODEOWNERS, or a path of `[risk]` | The administrators maintain them. The AI asks with `akasha help`, and the check `admin_only` also fails on such a change |
| A command | A force push, a push to the default branch (also a plain `git push` on it), a delete of the default branch | They go around the pull request, or cannot be undone |
| A command | `git worktree add` | Akasha makes the work copy of each task, and of each part of a task (`akasha split`) |
| A command | `gh pr merge` and an approval of a pull request by the agent engine | Akasha lands each task, and needs no approval of a pull request |
| A command | A recursive delete outside the project | It deletes what Akasha cannot restore |
| After an edit | A secret key in the file | It must not go into git |
| After an edit | In a task: a rule of `rules`, `code`, `ops`, or `size` that the edited file breaks (see [The checks of the product](reviews.md#the-checks-of-the-product)). The edit stays, and the message goes to the agent engine | The AI repairs it at once, and not after the checks ran |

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

After a failed full check or a local check before push, read `akasha status <task> --brief` on the same computer.
Akasha keeps a short excerpt with the failing tests, exceptions, locations and totals it can identify. The worker
context includes a shorter version. The excerpt stays out of the pull request. A run with `--only` prints its own
findings and preserves the previous handoff. A successful full check clears it. For tests run separately, pass
the relevant failure messages and locations to the next worker directly.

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
