**English** · [한국어](README.ko.md)

<div align="center">
<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code and Codex">
</div>

### Shared business knowledge, consistent development standards

**Akasha** is an open-source development harness that lets business teams and developers build one product in the same GitHub repository using Claude Code or Codex.

<img src="docs/readme/team-flow.svg" width="860" alt="Finance records a commission rule with Claude Code. Sales checks its scope and exceptions in Codex and adds a test if the rule applies to a new report. Both teams follow the same checks and review policy.">

**Build a team ontology together.** When Finance links a commission rule and its exceptions to code and tests, Sales can find the evidence without the original conversation. If the rule fits, Sales can reuse the code and [link the new report and its test](docs/how-it-works.md#use-a-decision-again).

**Keep development consistent with minimal guardrails.** Both tools run your team’s required checks. Reviews of [small edits](docs/workflow/task-types.md#a-quick-task) focus on what changed. A teammate’s [edits to existing shared code](docs/workflow/checks.md#the-core) need administrator approval before merge.

[How it works](docs/how-it-works.md) · [Install](#get-started) · [All guides](docs/README.md) · [v2.5.0](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)

## Get started

**In Claude Code or Codex**, describe a feature and approve its preview. To work directly in the repository, install Git, the GitHub CLI and Python 3.11 or later. Run `gh auth login` with an account that has write access. On Windows, use `py -3` instead of `python3`.

**Through a relay**, you skip the preview and approve the finished result before it merges. Your team must provide the [relay and agent account](docs/admin.md#agent-accounts).

### Set up a repository

A repository administrator sets up Akasha once. If your team already uses it, [join the team](#join-a-team).

In **Claude Code**, install the plugin, then ask in chat, “Show me what setting up Akasha would change in this repository.”

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

For **Codex**, install Akasha in the Python environment your hooks use and preview setup from the repository root.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.0"
python3 -m akasha setup --dry-run
```

The preview leaves the repository untouched. Follow the [administrator guide](docs/admin.md#the-steps) to choose required checks and approvals, apply settings and merge the setup pull request.

### Join a team

Update your local copy of the default branch. Follow the instructions for your tool in the repository root.

For **Claude Code**, run these commands in your terminal.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

For **Codex**, run the installation command in your team’s `AGENTS.md`, then verify the installation with `python3 -m akasha doctor`.

Open a new conversation and [request your first feature](docs/how-it-works.md#build-your-first-feature). Git stores previews and task records, so leave out personal data and secrets.

---

[Configuration](docs/team-config.md) · [Commands](docs/commands.md) · [Upgrades](docs/admin.md#change-the-rules-or-update-akasha) · [MIT License](LICENSE) · [Daehyun Kim](https://www.linkedin.com/in/daehyun-kim-b00365176/)
