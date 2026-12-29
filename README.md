**English** · [한국어](README.ko.md)

<div align="center">
<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code and Codex">
</div>

**Akasha is an open-source tool for business teams and developers building features together on GitHub with Claude Code or Codex.**

You can contribute without writing code. Describe a feature and check the preview in your browser. Once you approve it, the AI builds the feature and writes tests for the behavior you agreed on.

<img src="docs/readme/team-flow.svg" width="860" alt="Business teams confirm the expected behavior. Developers set required checks. The AI writes code and tests that the next teammate can reuse.">

In a new conversation, either tool can find those rules in the code and tests. When several features share a rule, the AI can link **business terms, definitions, exceptions, features and tests**. These connections form your team’s ontology.

[How it works](docs/how-it-works.md) · [Install](#get-started) · [All guides](docs/README.md) · [v2.5.0](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)

## Get started

Install Git, the GitHub CLI, Python 3.11 or later and either Claude Code or Codex. Run `gh auth login` with an account that has write access to your team’s repository. On Windows, use `py -3` instead of `python3`.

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
