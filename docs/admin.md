# Set up a team

The administrator sets up a repository, maintains team policy and reviews protected changes. This includes
edits to existing core lines and changes to the meaning or scope of [team knowledge](team-knowledge.md).
Ask the agent to set up Akasha in your language. The steps below explain the choices it will present.

## What the administrator decides

The agent reads the repository first and groups unresolved policy decisions into one request. This table
is a checklist for the agent. People working on features do not maintain a separate knowledge base.

| Question | Where it goes |
|:--|:--|
| Who are the administrators? Each other person with write access is a teammate | `[team] admins` |
| Does a program run an agent that changes the code for people? Its GitHub account | `[team] agents` |
| Which parts are risky, for example the database and the deployment? Only an administrator changes them | `[risk] paths` |
| Which folders hold one feature each? The AI proposes them from the folders of the repository. A file that two or more other areas import is core | `[core] areas`, `[core] used_by` |
| Which files must an administrator approve before a change of their existing lines, for example the definitions of the database? | `[core] paths` |
| Which commands check a change? Does the team have its own CI? | `[checks]`, `[ci] required` |
| What must each computer install to run the checks? | `[checks] setup`, `ready` of each check, `[guides] join` |
| Which documents must the AI read before the preview, the plan, and the review? | `[guides]` |
| How does a teammate read the data, so that the preview shows each value now (a copy of the database, a read-only account, an API)? | a file of `[guides] preview` and `[guides] join` |
| Which files make data that people see, for example queries and calculations? Their previews define each value | `[preview] data` |
| Which folder do the checkers of the team skip, for the records of the tasks? | `[work] records` |
| Which workflow deploys each merge? | `[deploy] workflow` |
| Which command shows that the live service works after a deployment? | `[deploy] verify` |

Start with the checks that the team already has. Add a check when the same problem comes back (see the retro below):
a long list of rules on the first day stops each task.

## The steps

1. Start with `akasha setup --dry-run`. Include any intended `--new` options. Review the file list, GitHub
   settings and conflicts before making changes. The preview does not fetch, install hooks or execute team scripts.
   Use `akasha doctor` afterwards for computer readiness.
   If GitHub has no branches yet, `akasha setup --new` can prepare the files locally. Initialize the default
   branch before applying GitHub settings, then repeat the preview. A failed connection or a missing default
   branch in a repository with other branches stops first setup.
2. `akasha setup` writes the files:

   | File | Function |
   |:--|:--|
   | `akasha.toml` | The rules of the team, with the usual commands of the main language |
   | `.gitignore` | Ignores `.docs/state/`, the work folder, the own agent settings of each person (`.claude/settings.local.json`, `CLAUDE.local.md`), and the files that tests and builds make |
   | `.github/workflows/akasha.yml` | The check of Akasha, when the team has no CI of its own |
   | `.github/workflows/akasha-watch.yml` | The watch, where GitHub does not protect the default branch |
   | `.claude/settings.json` | Registers the marketplace of Akasha and turns the plugin on for each teammate. Allows the git and gh commands that only read, and lets edits pass without a prompt (`acceptEdits`) when the team set no mode: Akasha still stops each edit that a task must not make. The other keys stay |
   | `CLAUDE.md` | The Akasha block for Claude Code: use the akasha-build skill, and this procedure comes first. The other text stays |
   | `AGENTS.md`, `.codex/hooks.json` | The rules and the hooks of Akasha for Codex. The other text and hooks stay |
   | `pre-commit`, `pre-push` in the hooks folder of git | The two rules that hold for each agent engine and for a person in a terminal: no commit on the default branch, and no push to it. Each session start writes them on its computer. A hook of the team stays, and `akasha doctor` tells which line to add to it |

   Where GitHub does not protect the default branch now, `akasha setup` records `rules = "akasha"` and writes the
   watch, so that nothing merges before the checks even before `--apply`.
3. Review the repository diagnosis. It lists observed languages, simple GitHub Actions test steps and their
   working directories, and identifies inactive boundaries. Complex or dynamic commands need manual inspection.
   The suggestions do not run during the preview and never become policy automatically. An existing repository
   can start without area sheets. If you choose to enforce a product map, set `[core] areas`, review the public
   entries and use `akasha map --draft` in the task that introduces the sheets.
4. The AI keeps the team's existing rules and records the agreed settings in `akasha.toml`. Run `akasha setup` again.
5. Review `akasha setup --dry-run` with the final settings. An administrator runs `akasha setup --apply`.
   It can enable squash and auto-merge, create missing labels, and add required checks where safe. It preserves
   existing labels and branch deletion preferences. If the policy cannot be read or preserved, stop and resolve
   the reported issue. If GitHub declines a change, check the verified and pending steps before retrying.
   Earlier remote changes may remain. Repeat the preview to see what still needs to change.
6. Commit the files on a branch, open a pull request, wait for the required checks of the team, and merge it. Before
   this merge, the main checkout is free to change. After it, each change is a task.

## A repository with its own harness

A repository that an AI already works in often has its own procedure in `CLAUDE.md`, `AGENTS.md`, skills, hooks, and
gates: a scope interview, a plan that a person approves, plan files in a folder, worktrees in a folder, a task board, a
merge by the AI. Akasha works next to it; the hooks and gates of the repository stay.

| Decision | Where |
|:--|:--|
| Who keeps the own procedure (often the administrator who built it). Akasha does not stop their work outside its tasks, and the watch accepts their pull requests when the checks passed | `[team] own_procedure` |
| Everyone else follows Akasha. Its block in `CLAUDE.md` and `AGENTS.md` says that its procedure comes first, and keeps the records where Akasha puts them | written by `akasha setup` |
| A checker that allows only listed files at the top | put the rules at `.github/akasha.toml` |
| A checker that examines files by their folder, for example Markdown files: the records of each task go into git | `[work] records`: a folder that the checker skips |
| A folder that the repository already ignores for work copies, and that its gates know | `[work] folder`, for example `worktrees` |
| Files that the hooks or tools of the repository write in each work copy, for example caches | `.gitignore` lines with `**/` in front |
| A personal settings file in git, for example `.claude/settings.local.json` with wide permissions | remove it from git. Each person tunes their own harness there, and the edits never need a task |
| Hooks that start each session with maintenance or audits | do what is due before teammates join; Akasha tells the sessions of teammates to skip them |
| Shared files that many features change (routes, menus, generated indexes) | a short document in `[guides] build` that tells how to merge each |
| The programs that the hooks of the repository run, for example `python` | `ready` of the checks with the same name; `akasha doctor` also runs them |

The own save-time hooks of the repository see the work copy of a task when the session moves into it (Claude Code:
`EnterWorktree` with its path). The akasha-build skill does it when the build starts. Exact Akasha commands run without
a permission prompt: the hook of Akasha allows them, so a teammate does not need wide permissions.

## Server rules

| Repository | What stops a bad merge |
|:--|:--|
| Public, or private on GitHub Pro, Team, or Enterprise | GitHub: the required checks on an up-to-date branch, no force push |
| Private on GitHub Free | Akasha on each computer merges only after its examination: the required checks passed on the current head, and the branch is up to date. The watch examines each push to the default branch and opens an issue for the administrators when a change went around the rules: no Akasha task, no approved preview, no passed plan review, no passed checks, a teammate's change of a part that only an administrator changes, or a teammate's change of existing lines of the core without an approval of an administrator. It also asks the rules of the code (`rules`, `code`, `ops`, `size`) of each commit again, with the team rules of the commit before it, and names what the commit breaks: a push without a pull request, a merge before the checks passed, and a merge of a pull request that was behind the default branch bring code that no check examined as it is now. There it reads no file in the folders of the records of the tasks, and the limit of the lines of one task is off: a push is no task. When GitHub makes no issue, the run of the watch fails, and its log holds the report. It changes no code |

GitHub review requirements remain in force alongside Akasha's core review. Obtain the review on the pull
request and run `akasha land <task>` again. When a team using GitHub protection cannot confirm the current
protection, the landing waits before making a new merge request. Retry after connectivity or access recovers.

On GitHub Free, a person with write access can still merge by hand on GitHub. The watch tells it after the push. For
protection before each merge, move to GitHub Pro or Team, or make the repository public, then run
`akasha setup --apply` again.

## Approve a core change

A teammate's task adds code freely. When it changes or deletes existing lines of a core file (`[core]`), its landing
waits, and Akasha asks the administrators on the pull request. The comment names the files and why each one is core.

1. Open the pull request on GitHub.
2. Examine the change of the named files: do the other areas that use them still work?
3. Click Review changes → Approve. The next landing of the task merges it.

The approval holds for the core files as they are in the approved commit. A later change of those files needs a new
approval. A later Request changes of the same administrator takes the approval back. Only an approval of an
administrator counts. The changes of the administrators and of the people of `[team] own_procedure` need no approval.

## A team that has its own CI

Write the names of its required checks in `[ci] required`, as GitHub shows the jobs (for example `checks`, not the name
of the workflow). Akasha waits for these checks on GitHub, together with its own check (`akasha`), which it
installs in each case. The CI of the team need not run a command of Akasha: when it ran
`python -m akasha check --ci`, remove that step. The CI needs no other change:

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened]
```

The CI runs once for each task, at the landing: each commit that Akasha pushes before it carries `[skip ci]`, and the
push of the landing does not. See `[ci]` in [team-config.md](team-config.md#ci).

So a test that fails shows first on GitHub, as a failed run. To see it on the computer before the push, name the same
command as a required check of `[checks]` and give it `server = false`:

```toml
[checks]
required = ["secrets", "tests"]

[checks.tests]
command = "python -m pytest -q"
server = false                     # the CI of the team runs it on GitHub: the check of Akasha there leaves it out
```

`akasha check` then runs the tests before each commit, and the landing runs them again on the merged work when the
default branch moved. The command is written in two places, here and in the workflow of the CI: keep them the same.

## Teammates

For Windows, you can distribute the [Akasha Join helper](join-windows.md#administrator-notes) with the GitHub URL of the team repository. The following steps cover manual installation.

Each teammate installs the plugin once, logs in with `gh auth login`, and opens the repository. In the top folder
of the repository:

```
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

The first command registers the marketplace file of the team, which fixes the version of Akasha (see "Change the
rules, or update Akasha"). The committed `.claude/settings.json` turns the plugin on. The akasha-join skill reads
`[guides] join` and checks the rest with `akasha doctor`: Python 3.11 or higher for the hooks (they try `py -3`,
`python3`, and `python`), the name of git, the GitHub CLI and its login for git, write access, and each check of the
team (its `ready` command, else its program).

Codex needs Akasha as a package in the Python of its hooks: on Windows
`py -3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.1"`, elsewhere `python3 -m pip install …`.
Codex runs Akasha as `py -3 -X utf8 -m akasha` on Windows and `python3 -m akasha` elsewhere. This install is the
only one by hand: from Akasha 2.0.7 on, a session start of Codex installs the version of the team by itself (see
"Change the rules, or update Akasha").

## Agent accounts

An agent account is a GitHub account that a program, the relay, runs: for example an operations agent that diagnoses
a failed job and fixes it when a person asks. Its tasks have no preview, and the person approves the result before the
merge (see [An agent task](workflow/task-types.md#an-agent-task)).

1. Make a GitHub account for the agent, invite it to this repository only, and give the relay its key. A change of the
   agent then shows under its own name, and a removal from the collaborators stops it.
2. Add its name to `[team] agents` with a task of an administrator.
3. The relay runs the agent engine with the plugin of Akasha, and keeps these duties:
   - Each prompt carries the words of a person, as they wrote them: first the request, later their answer to the
     result. It can name the person on the first line: `[akasha-from: <name>]`.
   - After `akasha land` says ASK (exit code 4), the session ends its turn with the text of `akasha result`. The relay
     sends that text to the person, and gives their answer as the next prompt.
   - The relay keeps the last word on the merge. The hooks keep a cooperative agent engine on the procedure; they are
     not a sandbox. A relay that holds the GitHub key outside the session and examines each merge stops an agent
     engine that does not cooperate.

## The retro: grow the rules from the problems

`akasha retro` shows the checks that failed most, the checks that passed on a computer and failed on GitHub, and the
review rounds of the plans of the last merged tasks of the team, and the actions that Akasha stopped on the computer
that runs it. It also shows what those tasks used, as an estimate at the list prices of the API: each phase on
average, the three tasks that used most, the part of the main session, what one repair of each kind costs, and the
rounds of the reviews of the result (see [The usage of a task](workflow/records.md#the-usage-of-a-task)).
One line tells the time from the first approval of the person to the merge, as a median for each kind of task and
each version of Akasha that landed it, so that a version that made the tasks slower shows. It counts a task only
when one version started and landed it, as the kind that it has now; it names how many tasks it left out and why, and
gives no median for fewer than three tasks.

For approvals, compare two local counts. One counts duplicate `ask` requests that Akasha suppressed.
The other counts repeated closing questions observed by the Claude Code Stop hook for the same pending
versions in one session. A question about an explicit group counts once. Matching ignores formatting
and spacing. A reworded question can be missed. These counts store no conversation text.
The report separates reasons for actual reapprovals on this computer from those in the team's merged
pull requests. A changed preview, decision, risk, quick diff or agent result can explain a fresh approval.

The akasha-retro skill turns a repeated problem into a new check of the team, as an Akasha task. When a new
check finds problems in the existing code, keep a list of the existing problems that it accepts, and let the
list only get shorter.

## Change the rules, or update Akasha

After the first setup, a change of the rules is a task of an administrator like each other change: `akasha start
"<title>"`, change `akasha.toml` in the work copy of the task, run `akasha setup` there (it writes the workflows into
the work copy), then check and land it. The same holds for the database and the deployment: when a teammate's task
needs a change there, the AI asks with `akasha help`, and an administrator makes it in a task of their own.

Each release of Akasha has its own tag. `[team] version` in `akasha.toml` holds the version of the team, and an
administrator fixes it, as the team fixes its version of Python. The CI and the watch run that version itself: the
server is the judge of each change. Each computer runs it too. An Akasha of another minor version, older or newer,
also of an administrator, starts no task, takes over no task, and hands no task over to the merge. A different patch
triggers an update notice, and `akasha doctor` fails until the versions match.

### Updating from 2.5.0 to 2.5.1

Use the version change steps below and refresh the agent instructions. A failed check now leaves a
[local excerpt](workflow/checks.md#the-checks) for the next worker. Existing checks and approval rules still
apply. Teams already using 2.5.0 can keep their existing records.

### Moving from 2.4.2 to 2.5.1

The 2.5.1 checks protect [team knowledge](team-knowledge.md) and its linked files. Review open work before
moving the version pin. Use the release tag once it is published. Follow the version change steps below, then
refresh both clients and run `akasha setup --dry-run` with 2.5.1. Resolve customized files before applying
the updated instructions. Run `akasha doctor` and check a representative task. There is no required data
migration or change to `[definitions] on`. Specifying the team version alone creates no records.

To roll back, use the same procedure with the prior released version. Preserve the project settings and the
records in Git. A 2.4.2 client cannot enforce the new record checks. Pause changes to records and linked files
until the team restores 2.5.1. A change of version does not revoke earlier approvals by itself. Check active
tasks against the rules of the selected version before resuming.

Since 2.4.1, advance the team version and update clients before using [scope approval](workflow/task-types.md#a-task-without-a-screen).
A team still pinned to 2.4.0 keeps whole-plan approval even with a 2.4.1 client. After updating, run
`akasha setup` with the team version to refresh the agent instructions, including the commands for parallel approvals.

No computer takes a version that the team did not fix. `akasha setup` writes the version into two files beside
`akasha.toml`:

| File | What it names | Who reads it |
|:--|:--|:--|
| `.github/akasha/.claude-plugin/marketplace.json` | The release tag of the version, as the source of the plugin | Claude Code, on each computer |
| `AGENTS.md` | The pip line with the tag (`@v2.5.1`) | Codex |

The workflows name no version: their install step reads `[team] version` of the checkout when it runs. The shared
settings and `CLAUDE.md` name none either.

The marketplace file is a marketplace of Claude Code with one plugin, in a folder of the repository. Each computer
registers the folder once. Claude Code reads the file where it is, so after a pull `/plugin update akasha@akasha`
takes the version that the file names, newer or older. Without a change of the file, the command changes nothing.

`akasha setup` writes this Akasha into `[team] version` only when the setting is empty. To raise the version:

1. Start a task. The computer runs the version of the team now: it needs no newer Akasha for this.
2. In its work copy, change `[team] version` in `akasha.toml` to the new version, and run `akasha setup` there. It
   refuses a version without a release tag in the public repository. It changes the marketplace file and the pip line
   in `AGENTS.md`. The agent instructions still come from the Akasha that ran, and the setup says so.
3. Check and land it. Its own server check runs the new version.
4. After the merge, each computer pulls the default branch. From Akasha 2.0.5 on, the next session start of Claude
   Code updates the plugin by itself: it runs `claude plugin update akasha@akasha` in the background for the folder
   of the session and for the person, and tells the person to restart the session. Claude Code keeps one install
   for each folder, also for each work copy of a task, so a session that starts in another folder updates that one
   too. An older Akasha says to run `/plugin update akasha@akasha` and restart the agent app. From Akasha 2.0.7 on, the
   next session start of Codex installs the version too: it runs `pip install` of the release tag in the background,
   into the Python of the hooks, with `--user` when Akasha is in the folder of the person. Codex starts that Python
   for each hook and each command, so the next one runs the new version, without a restart. What pip said is in
   `.docs/state/pip-install.log`. Akasha does not replace a checkout or an install in edit mode. A computer that runs
   an Akasha before 2.0.7 in Codex runs the pip line once by hand:
   `pip install "git+https://github.com/Gruci/akasha-team-harness@v<version>"`.
5. When `akasha doctor` of the new version names old server rules, or the agent instructions changed in the new
   version, run `akasha setup` again in a task.

Review the [release notes](https://github.com/Gruci/akasha-team-harness/releases) before changing the minor version.
Before such a task:

- Count the open pull requests of the tasks in work (`akasha board`): those whose result passed its review, those in
  their landing, and those that wait for an auto-merge of GitHub. Land the ones that are close first. After the
  merge of the version task, each other task merges the default branch and meets the new rules: from 2.2 to 2.3, its
  result needs its review again, because the digest of a result has another form.
- Put no other change into the version task. It is the one task that the older form of the evidence still holds for,
  on both sides: the computer that writes it runs the old version, and the server that reads it runs the new one.
- To go back, land a task that sets `[team] version` to the old version, in the same way. The tasks in work then
  need the review of their result once more.

A computer that still takes Akasha from the public repository registers the folder first, once: an Akasha before
2.0.2 told each person to run `/plugin marketplace add Gruci/akasha-team-harness#v2.0.1`, and a tag never moves. The
session start notice names the command with the path of the main checkout:

```
claude plugin marketplace add "<the main checkout>/.github/akasha"
claude plugin update akasha@akasha
```

The first command replaces the declaration of the person and keeps the plugin. Do not run `claude plugin marketplace
remove akasha` for this: without `--scope user` it also removes the plugin from `.claude/settings.json` of the
repository, and outside the repository it removes the plugin from the computer.

When the server check or the watch fails with "The server runs Akasha …", the Akasha on the server differs from
`[team] version`: remove the repository variable `AKASHA_SOURCE` or set it to the same version. Workflows that an
Akasha before 2.0.2 wrote name the version themselves: run `akasha setup` again in a task.

### From 1.x to 2.0

A new major version can give a setting another meaning, so the task that raises it does more than change a number.
End or cancel each open task first: a task of 1.x has no steps in its plan and no review of its result.

1. `[work] records` and `[work] archive`. In 1.x the records of the merged tasks stayed in the records folder. In 2.0
   the records folder holds only the task in work, on its own branch, and the landing moves the records into the
   archive, which no work copy holds. The task that raises the major version sets both folders once more: Akasha
   refuses a change of them in any other task. Move the old records into the archive in the same task, as
   `<archive>/YYYY/MM/YYYY-MM-DD-<task>/`, and correct each document, hook, and ignore rule of the repository that
   names the old folder. How the old records lie is the history of the repository, so Akasha has no command for it.
2. A CI of the team that ran `python -m akasha check --ci` removes that step, and the Akasha that its image
   installed. Akasha installs its own check (`.github/workflows/akasha.yml`), and the landing waits for it by the
   name `akasha`. `[ci] runs-on` names its machine, also a runner of the team.
3. Each other place of the repository that names the version of Akasha: a document for new teammates, an image of
   an agent. `git grep -n <old version>` lists them.
4. Draw the map of the product (step 3 of "The steps"), in this task or in the next one.
