**English** · [한국어](README.ko.md)

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha · a team harness for Claude Code and Codex">

<img src="https://img.shields.io/badge/version-2.5.0-7c3aed" alt="Version 2.5.0">
<img src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white" alt="Python 3.11 or newer">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e" alt="MIT license"></a>

[Get started](#get-started) · [Approvals](#what-needs-approval) · [Team knowledge](#where-do-team-decisions-live) · [Documentation](docs/README.md) · [Releases](https://github.com/Gruci/akasha-team-harness/releases)

</div>

**Akasha helps teams using Claude Code and Codex propose, review and merge changes in one GitHub repository.** Each task gets its own branch and workspace. A teammate starting a new conversation can trace earlier decisions to the code and tests that implement them.

> Add the progress percentage from the learner dashboard to the CSV export.

Suppose a learner has finished two out of three lessons. The dashboard shows **66%** and an older report shows **67%**. Searching for “progress” finds both. Which value belongs in the CSV?

1. The agent locates both calculations, their callers and the tests that exercise them.
2. A dashboard test confirms that the display drops the fractional part. The agent shows a sample CSV row and explains what will happen to the existing report.
3. After approval, the agent reuses the dashboard calculation and checks that the CSV shows 66% and the older report still shows 67%.

If the team has never decided how a suspended enrollment affects progress, the agent shows how the options change the result and asks about that decision.

## Get started

Install Git, GitHub CLI (`gh`), Python 3.11 or newer, and Claude Code or Codex. Run `gh auth login` with an account that can write to the product repository. On Windows, use `py -3` in place of `python3`.

### Join a team that already uses Akasha

Pull the latest default branch. Install the version your team selected from the root of the product repository.

| Tool | Instructions |
|---|---|
| Claude Code | Run `claude plugin marketplace add ./.github/akasha` followed by `claude plugin install akasha@akasha` in a terminal. |
| Codex | Run the install command in the repository’s `AGENTS.md`. In a new session, run `python3 -m akasha doctor` to check readiness. |

Open a new conversation and describe the change you want. A teammate forwarding a request works under their own account. To take requests directly from chat, the team can configure a [relay and an agent account](docs/admin.md#agent-accounts).

### Set up a repository for the first time

One repository administrator chooses a version from the [available releases](https://github.com/Gruci/akasha-team-harness/releases) and handles setup.

In **Claude Code**, install the plugin.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

For **Codex**, install 2.5.0 in the Python environment used by the hooks. [Download the wheel](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0) or run the following command.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.0"
```

Then open the **product repository** and ask the agent to preview setup.

> Show me what Akasha would change. Check where CI runs the tests, list the files that would change and explain which GitHub permissions we need.

You can also run `python3 -m akasha setup --dry-run`. It reads existing settings and suggests recognizable CI commands without executing them or writing configuration. Choose the required checks, branch protection and record location. Follow the [administrator guide](docs/admin.md) to merge the setup PR. Add area descriptions when they become useful.

Teams moving to 2.5.0 should follow the [upgrade procedure](docs/admin.md#change-the-rules-or-update-akasha). A 2.4.x client and a 2.5.x team pin are incompatible when starting or resuming tasks.

## What needs approval?

<img src="docs/readme/how-it-works.svg" width="1120" alt="People work independently, check against the latest changes and merge in order. The next task starts with the merged code and tests.">

| Change | What people review |
|---|---|
| A [preauthorized routine edit](docs/team-config.md#quick) | No individual approval within the allowed scope. The list starts empty. |
| A small change in one area | Compare the before and after versions. |
| A new feature or business rule | Approve the behavior and exceptions in a preview. A separate agent reviews the plan and result. |
| An administrator’s [task without a screen](docs/how-it-works.md#a-task-without-a-screen) | Approve the behavior and risks. |
| A task submitted through a relay | The requester approves the finished result before merge. |

Questions and requests for changes never count as approval. You can [approve selected tasks together](docs/how-it-works.md#selecting-the-tasks-a-question-covers) in one conversation. A wider change can require additional review.

[Concurrent tasks](docs/how-it-works.md#many-people-at-the-same-time) merge one at a time. Later tasks take in earlier changes, resolve conflicts and run checks again. Required GitHub reviews and [administrator approval for core changes](docs/admin.md#approve-a-core-change) still apply.

## Where do team decisions live?

Start with merged code and tests. When the team needs to keep aliases, scope, exceptions and reasons together, it can review a [team knowledge record](docs/team-knowledge.md) alongside the change. Terms with a [shared definition](docs/team-config.md#definitions) refer back to that definition.

- An administrator handles changes to an existing outcome or scope. A teammate can add a condition when Akasha can establish that it does not overlap earlier conditions.
- A change to a record or a linked file needs a passing run of the referenced test in a required check. Skipped cases do not count.
- An independent reviewer checks whether the assertions cover the intended behavior. Search results tell the reviewer where to look.

```sh
python3 -m akasha context "Export dashboard progress to CSV"
python3 -m akasha find "progress"
python3 -m akasha map --knowledge --json
```

`context` summarizes relevant policies, code and tests in up to 2,000 characters. Use `find` for a wider search. The JSON export reads the remote default branch and reports the state of references. It contains no history of past test runs.

## Before you rely on the workflow

- Previews, plans and result summaries enter [Git history](docs/how-it-works.md#where-akasha-keeps-its-data). Relay tasks also store the original request. Keep personal information and secrets out. An approval record cannot establish who typed a message. The team manages access and environment isolation.
- If Akasha cannot verify configured [branch protection](docs/admin.md#server-rules), it holds new merge requests. Where protection is unavailable, the watch can flag manual merges only after they happen.
- Connect a [deployment workflow](docs/team-config.md#deploy) to track what reaches production. Reverting code does not restore data.

[Task workflow](docs/how-it-works.md) · [Team settings](docs/team-config.md) · [Commands](docs/commands.md) · [Upgrades and recovery](docs/admin.md#change-the-rules-or-update-akasha)

## Changelog

| Version | Highlights |
|---|---|
| [2.5.0](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0) | Record the scope and evidence behind team decisions and verify that linked tests ran. Reviewer context excludes worker notes. Setup previews now identify existing CI steps. |

## License

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · [MIT License](LICENSE)
