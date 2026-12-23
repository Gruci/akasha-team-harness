**English** | [한국어](README.ko.md)

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha · A team harness for Claude Code and Codex">

<h3>Your team’s knowledge grows with the product you build together.</h3>

<img src="https://img.shields.io/badge/version-2.4.2-7c3aed" alt="Version 2.4.2">
<a href="#license"><img src="https://img.shields.io/badge/license-MIT-22c55e" alt="MIT license"></a>
<img src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white" alt="Python 3.11 or later">
<img src="https://img.shields.io/badge/engines-Claude%20Code%20%C2%B7%20Codex-111827" alt="Engines: Claude Code and Codex">

[How teams work](#how-teams-work) · [Quick start](#quick-start) · [Operating Akasha](#operating-akasha) · [Docs](docs/README.md) · [Releases](https://github.com/Gruci/akasha-team-harness/releases)

</div>

**Akasha is an open-source AI harness for teams building one product together with Claude Code and Codex.**

When a teammate spots an exception in a preview, the agent implements the agreed behavior and writes a test for it. The next person can pick up that decision in a fresh session, even with a different agent. Nobody needs to pass along a chat transcript or register a rule by hand.

<img src="docs/readme/how-it-works.svg" width="1120" alt="Two teams and an agent work in parallel. Changes merge one at a time after checks against the latest product. The next team uses the merged code and tests to reuse matching rules, keep different rules separate, or ask when an unresolved decision affects the result.">

## How teams work

### Describe the outcome you want

Start in your own words. The agent checks related features and tests first. For a new screen or business rule, it shows you what would change. Point out any missing conditions as you review the preview. Asking a question or requesting a revision leaves the task open for approval.

| Work requested | What you review |
|---|---|
| A [preauthorized routine edit](docs/team-config.md#quick) | No individual sign-off while the change stays within the agreed limits. |
| A small fix in one area | Compare the before and after, then approve the change. |
| A new screen or business rule | Review the behavior and expected results in the preview before approving. |
| An administrator’s [task without a screen](docs/how-it-works.md#a-task-without-a-screen) | The administrator approves the behavior and risks. An agent reviews the implementation plan. |
| A request sent through a relay to an agent account | The requester approves the finished result before it merges. |

When several tasks are ready in the same session, you can [approve selected tasks together](docs/how-it-works.md#selecting-the-tasks-a-question-covers). Progress updates need no reply while the approved scope stays the same.

### Work in parallel on one product

Akasha gives each task its own workspace and pull request in the same GitHub repository. When [tasks overlap](docs/how-it-works.md#many-people-at-the-same-time), the agents check each other’s changes to shared files. For new features, a second agent reviews the plan and the result. Each change goes through the team’s checks and product tests.

Changes merge one at a time. Each later task picks up earlier changes, resolves conflicts and runs the checks again.

### Carry the decision into the next task

The agent uses the [product map](docs/how-it-works.md#the-map-of-the-product) to find related features, then reads the merged code and tests to see which conditions affect the result. When two features use the same rule, it reuses the implementation and tests both features. If the same term means different things, it keeps the behaviors separate.

**An important condition deserves a test even if someone mentions it only once.** An exception requested for a single task stays with that task. On teams that use [shared definitions](docs/team-config.md#definitions), the agent links each shared rule to its implementation and tests.

Sometimes a request conflicts with an existing rule, the result depends on which teams it covers, or the team needs a new policy. The agent first looks for a decision the team has already made. Only if the evidence leaves the choice open does it show **how the outcomes differ** and ask you to decide.

## Quick start

One GitHub repository administrator sets up Akasha. If your team already uses it, check the prerequisites below and [join the existing team](#join-an-existing-team).

To work directly in the repository, install Git, the GitHub CLI (`gh`), Python 3.11 or later, and Claude Code or Codex. Run `gh auth login` with an account that has write access. Start in the repository root. On Windows, replace `python3` with `py -3` in the commands below.

### Set up a team

Follow the instructions for the tool you use.

**Claude Code** users install the plugin in Claude Code.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

**Codex** users install the package in the Python environment used by their hooks and preview the changes.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.4.2"
python3 -m akasha setup --dry-run
```

Then ask your agent to prepare the repository.

> Set up Akasha for this repository. Show me which files and GitHub settings would change. Flag conflicts with existing team rules and decisions you need me to make.

The administrator follows the [setup guide](docs/admin.md) to check required tests, branch protection and where records are stored. Once the administrator applies the settings and merges the setup pull request, teammates can join.

### Join an existing team

Pull the default branch after setup merges. Install the version your team selected.

- **Claude Code** users run `claude plugin marketplace add ./.github/akasha` followed by `claude plugin install akasha@akasha` in a terminal.
- **Codex** users run the installation command in the repository’s `AGENTS.md`. In a new session, run `python3 -m akasha doctor` to check readiness.

Open a new conversation and describe the change you want. If you lack repository access, you can remove sensitive details and pass the request to a teammate. They work under their own account. Forwarding your request does not count as your approval. Requests from workplace chat require a [relay and an agent account](docs/admin.md#agent-accounts) operated by your team.

## Operating Akasha

- **Approvals and reviews** · The list of preauthorized edits starts empty. A small fix moves to full review if its impact grows. Changing or expanding existing policy requires an administrator. [Core code review](docs/admin.md#approve-a-core-change) and required GitHub reviews still apply.
- **Checks and merges** · Akasha checks that [approved rules link to tests](docs/how-it-works.md#the-preview-specifies-the-change) and that the reviewed work is current. Review the preview and run the tests to verify business results. If Akasha cannot confirm configured [branch protection](docs/admin.md#server-rules), it holds new merge requests. Where protection is unavailable, a watch can report a manual merge only after it happens.
- **Records and access** · Previews, plans and result summaries enter [Git history](docs/how-it-works.md#where-akasha-keeps-its-data). Relay tasks also store the original request. Keep personal information and secrets out. Approval records cannot prove who typed a message. The team manages access and environment isolation.
- **Deployment and recovery** · Connect a [deployment workflow](docs/team-config.md#deploy) to track what goes live after a merge. Reverting code does not restore data.

[Task workflow](docs/how-it-works.md) · [Team settings](docs/team-config.md) · [Commands](docs/commands.md) · [Upgrade guide](docs/admin.md#change-the-rules-or-update-akasha) · [2.4.2 downloads and release notes](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.4.2)

## License

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · [MIT License](LICENSE)
