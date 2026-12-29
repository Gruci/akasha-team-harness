# Small edits, delegated work and tasks without a screen

[All guides](../README.md) · [How it works](../how-it-works.md)

[A quick task](#a-quick-task) · [An agent task](#an-agent-task) · [A task without a screen](#a-task-without-a-screen)

## A quick task

When a specific scope names a small local change, the CLI starts a quick task. It can include one or more
matching regression tests, for example `src/date.py` and `tests/test_date.py`. A wildcard, unknown scope or
unclassified file takes the full route. The [quick settings](../team-config.md#quick) govern extra file types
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
