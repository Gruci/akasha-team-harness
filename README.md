<p align="center">
  <img src="docs/readme/team-flow.svg" width="100%" alt="Akasha — Team harness for Claude Code and Codex">
</p>

**English** · [한국어](README.ko.md)

**Akasha** is an open-source harness that helps domain experts and developers build features around the same business rules. Describe a feature in Claude Code or Codex and approve the preview. The agent writes and tests the code in your GitHub repository.

- **Shared team ontology** — Link a rule and its exceptions to code and tests in Claude Code. A teammate can find and reuse that rule in Codex without the original chat.
- **Minimal guardrails** — Both tools run the same required checks. Small edits get a focused review. Teammates need administrator approval to merge changes to existing shared code.

## Get started

Install Git, the GitHub CLI, Python 3.11 or later and either Claude Code or Codex. Run `gh auth login` with an account that has write access to your repository. On Windows, use `py -3` instead of `python3`.

### Set up a repository

An administrator sets up Akasha once per repository. If your team already uses it, skip to “Join a team” below.

In **Claude Code**, install the plugin and ask the agent to preview the Akasha setup.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

For **Codex**, install Akasha in the Python environment your hooks use and preview setup from the repository root.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.0"
python3 -m akasha setup --dry-run
```

The preview leaves the repository untouched. Choose the required checks and approvals, then ask the agent to apply the settings. Review and merge the setup pull request so teammates can join.

### Join a team

Update your local copy of the default branch, then install from the repository root.

For **Claude Code**, run these commands in your terminal.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

For **Codex**, run the installation command in your team’s `AGENTS.md`, then verify the installation with `python3 -m akasha doctor`.

Start a new chat in the repository and request your first feature. Git stores previews and task records, so leave out personal data and secrets.

If your team runs a separate relay and agent account, you skip the preview and approve the finished result.

---

[How to use Akasha](docs/how-it-works.md) · [Documentation](docs/README.md)

Akasha 2.5.0 · MIT License · Daehyun Kim
