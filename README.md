**English** · [한국어](README.ko.md)

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code and Codex">

### Build features alongside your developers, even if you don’t write code

</div>

**Akasha is an open-source collaboration tool for teams using Claude Code and Codex in the same GitHub repository.**

Describe a feature in either tool and review the design in your browser. Once you approve it, the AI writes the code and tests. Developers can keep working in the same project and decide which changes need their review.

[Get started](#get-started) · [Join a team](#join-a-team) · [Documentation](docs/README.md) · [v2.5.0 release](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)

<img src="docs/readme/how-it-works.svg" width="1120" alt="Teams work in parallel in Claude Code and Codex. Akasha merges changes one at a time and checks each against the latest code. The next task can reuse earlier work and tests.">

## Why use Akasha with your team?

- **Work on different features at the same time.** Akasha gives each task [its own workspace](docs/how-it-works.md#many-people-at-the-same-time), flags overlapping edits and reruns checks when a teammate’s changes land first.
- **Reuse team decisions across tools.** Codex can find the code and tests for a rule your team implemented with Claude Code. You can also record its scope and exceptions as [team knowledge](docs/team-knowledge.md).
- **Protect shared code.** Developers can [require approval](docs/admin.md#approve-a-core-change) for changes that affect multiple features. The same required tests apply to both tools.

## Get started

Install Git, the GitHub CLI (`gh`), Python 3.11 or later and either Claude Code or Codex. Run `gh auth login` with an account that has write access to **your project repository**. On Windows, use `py -3` in place of `python3` below.

### Set up a repository

An administrator can preview what Akasha would change in your repository before applying any settings. Choose either tool.

In **Claude Code**, run the following commands, then ask the agent to preview the Akasha setup in your project repository.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

For **Codex**, install Akasha in the Python environment your hooks use. Run the setup preview from the root of your project repository.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.0"
python3 -m akasha setup --dry-run
```

The preview leaves project files and GitHub settings untouched. Review the proposed changes, then follow the [administrator guide](docs/admin.md#the-steps) to choose required checks, apply settings and merge the setup pull request.

### Join a team

Update your local copy of the team’s default branch. In the repository root, follow the instructions for your tool.

For **Claude Code**, install the plugin version your team selected. Run these commands in your terminal.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

For **Codex**, run the install command in your team’s `AGENTS.md` to get the correct version. Run `python3 -m akasha doctor` to check the installation and your permissions.

Open a new session in the project repository and describe the change you want.

## Operating Akasha

- Git keeps previews and task records, including the original text of requests from a [relay](docs/admin.md#agent-accounts). Keep personal data and secrets out of these records.
- Configure [branch protection](docs/admin.md#server-rules) to enforce required checks on GitHub. To track deployments after a merge, connect your [deployment workflow](docs/team-config.md#deploy).

[Workflow](docs/how-it-works.md) · [Team configuration](docs/team-config.md) · [Commands](docs/commands.md) · [Upgrades](docs/admin.md#change-the-rules-or-update-akasha)

---

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · [MIT License](LICENSE)
