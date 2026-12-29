**English** · [한국어](README.ko.md)

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha · Team harness for Claude Code and Codex">

[Join a team](#join-a-team) · [Set up a repository](#set-up-a-repository) · [Documentation](docs/README.md) · [v2.5.0 release](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)

</div>

**Akasha is an open-source tool that applies your team’s approval and testing rules across Claude Code and Codex.**

Describe the feature you want, check the proposed design in your browser and approve it in chat. The agent writes and tests the code. Your team can follow each task and see the review results on GitHub.

## From request to merge

| Stage | What happens for a new feature |
|---|---|
| Start | Akasha creates a branch, a Git worktree and a draft pull request for each task. It flags any overlap with files listed in other open tasks. |
| Approve | Check the interface, behavior, data sources and calculations in the preview. If you request changes, the agent revises the preview and asks for approval again. |
| Build and review | A second agent reviews the plan before coding begins. Once the tests pass, it compares the implementation with the approved preview. |
| Merge | Akasha merges pull requests one at a time after required checks and reviews pass. If the default branch has changed, Akasha updates the task branch and reruns the checks. |

For small changes, you can approve a before-and-after comparison. Teams can also [preapprove specific routine edits](docs/team-config.md#quick).

<details>
<summary>See how parallel tasks reach the default branch</summary>

<img src="docs/readme/how-it-works.svg" width="1120" alt="Parallel tasks merge in sequence. The next task starts from the merged code and tests.">

</details>

## How decisions carry over

The approved preview, plan and review results [stay with the code in Git](docs/how-it-works.md#where-akasha-keeps-its-data). When a teammate starts a new conversation about a related feature, the agent checks the existing implementation, its callers and its tests to see which decisions still apply.

Teams can also record [shared business rules](docs/team-knowledge.md) with their scope, exceptions and links to code and tests. When a rule or its linked code changes, Akasha checks that each referenced test ran and passed.

## Get started

Install Git, the GitHub CLI (`gh`), Python 3.11 or later and either Claude Code or Codex. Run `gh auth login` with an account that has write access to **your project repository**. On Windows, use `py -3` in place of `python3` below.

### Join a team

Update your local copy of the team’s default branch. In the repository root, follow the instructions for your tool.

For **Claude Code**, install the plugin version your team selected. Run these commands in your terminal.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

For **Codex**, run the install command in your team’s `AGENTS.md` to get the correct version. Run `python3 -m akasha doctor` to check the installation and your permissions.

Open a new session in the project repository and describe the change you want.

### Set up a repository

An administrator sets up Akasha once per repository using either tool.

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

The preview leaves files and GitHub settings untouched. Review the proposed files and detected CI commands, choose the required checks and branch protection rules, then follow the [administrator guide](docs/admin.md#the-steps) to apply the settings and merge the setup pull request.

## Operating Akasha

- Git keeps previews and task records, including the original text of requests from a [relay](docs/admin.md#agent-accounts). Keep personal data and secrets out of these records.
- Configure [branch protection](docs/admin.md#server-rules) to enforce required checks on GitHub. To track deployments after a merge, connect your [deployment workflow](docs/team-config.md#deploy).

[Workflow](docs/how-it-works.md) · [Team configuration](docs/team-config.md) · [Commands](docs/commands.md) · [Upgrades](docs/admin.md#change-the-rules-or-update-akasha)

---

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · [MIT License](LICENSE)
