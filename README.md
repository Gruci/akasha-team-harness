<p align="center">
  <img src="docs/readme/team-flow.svg" width="100%" alt="Akasha — Team harness for Claude Code and Codex">
</p>

**English** · [한국어](README.ko.md)

**Akasha** is an open-source harness that helps domain experts and developers build features around the same business rules. Describe a feature in Claude Code or Codex. The AI looks for existing rules, writes the code and runs tests in your GitHub repository.

- **Shared team ontology** — Link a rule and its exceptions to code and tests in Claude Code. A teammate using Codex can check where the rule applies and link the next feature and its tests to it.
- **Minimal guardrails** — Both tools run the same required checks. An admin approves edits to existing shared code and handles changes to a rule’s outcome or scope.

<picture>
  <source media="(max-width: 680px)" srcset="docs/readme/role-flow-mobile.svg">
  <img src="docs/readme/role-flow.svg" width="100%" alt="A user requests a feature. Akasha finds existing business rules, checks for existing code and isolates each task. The user approves the preview before implementation, and the AI builds and tests it. Changes that pass a second AI review and the required checks merge one at a time, and verified rules are recorded with links to code and tests. An admin sets the required checks and access, approves edits to existing shared code and handles changes to a rule’s outcome or scope.">
</picture>

In a direct session, you approve the **preview before implementation**. With a separate relay and agent account, you skip the preview and approve the **result before merge**.

## Get started

Install Git, the GitHub CLI, Python 3.11 or later and either Claude Code or Codex. Sign in with an account that has write access to your repository using the [Windows helper](docs/join-windows.md#english) or `gh auth login`. For manual installation on Windows, use `py -3` in place of `python3`.

### Set up a repository

An administrator sets up Akasha once per repository. If your team already uses it, skip to “Join a team” below.

In **Claude Code**, install the plugin and ask the AI to preview the Akasha setup.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

For **Codex**, install Akasha in the Python environment your hooks use and preview setup from the repository root.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.1"
python3 -m akasha setup --dry-run
```

The preview leaves the repository untouched. Choose the required checks and approvals, then ask the AI to apply the settings. Review and merge the setup pull request so teammates can join.

### Join a team

On Windows, use the [Akasha Join helper](docs/join-windows.md#english) from your administrator to sign in, choose the repository and tool, review the team version and open the project after the readiness checks.

For manual installation, update your local copy of the default branch, then install from the repository root.

For **Claude Code**, run these commands in your terminal.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

For **Codex**, run the installation command in your team’s `AGENTS.md`, then verify the installation with `python3 -m akasha doctor`.

Start a new chat in the repository and request your first feature. Git stores previews and task records, so leave out personal data and secrets.

---

[What's new in 2.5.1](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.1) · The next worker can read failing tests, error messages and source locations in `akasha status <task> --brief`.

[How to use Akasha](docs/how-it-works.md) · [Documentation](docs/README.md)

Akasha 2.5.1 · MIT License · Daehyun Kim
