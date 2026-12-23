"""The GitHub side of the team: branch protection, the repository settings, the labels, and the workflow files of
Akasha. Only an administrator of the repository changes them."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from akasha import config, repo, source
from akasha.config import CONFIG_FILE, HELP_LABEL, LABEL, Team

TEMPLATES = Path(__file__).parent / "templates"
NO_PLAN = "Upgrade to GitHub Pro"            # GitHub Free has no branch protection for a private repository
CHECK_FILE = ".github/workflows/akasha.yml"
WATCH_FILE = ".github/workflows/akasha-watch.yml"
RUNS_ON_MARK, PYTHON_MARK, SOURCE_MARK = "@@AKASHA_RUNS_ON@@", "@@AKASHA_PYTHON@@", "@@AKASHA_SOURCE@@"
PLAIN_LABEL = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9.]+)+")
LABELS = {LABEL: ("6d28d9", "A task of Akasha"), HELP_LABEL: ("d93f0b", "Waits for an administrator")}


def protection(team: Team) -> dict:
    """The branch protection of the default branch: each change comes through a pull request, the checks of the team
    pass on an up-to-date branch, and nobody forces a push or deletes the branch. GitHub asks for no review: an
    administrator approves only a change of existing lines of core code, and Akasha waits for that approval."""
    return {
        "required_status_checks": {"strict": True, "contexts": list(team.status_checks)},
        "enforce_admins": False,
        "required_pull_request_reviews": {"required_approving_review_count": 0},
        "restrictions": None,
        "allow_force_pushes": False,
        "allow_deletions": False,
    }


def runs_on(labels: tuple[str, ...]) -> str:
    if len(labels) == 1 and PLAIN_LABEL.fullmatch(labels[0]):
        return labels[0]
    quoted = [json.dumps(label) for label in labels]
    return quoted[0] if len(quoted) == 1 else f"[{', '.join(quoted)}]"


def _template(name: str, team: Team) -> str:
    """A workflow file of the team. It names no version: its install step reads [team] version when it runs, so a
    raise of the version does not change the file."""
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for mark, value in ((RUNS_ON_MARK, runs_on(team.runs_on)), (PYTHON_MARK, team.python),
                        (SOURCE_MARK, source(""))):
        text = text.replace(mark, value)
    return text


def workflows(team: Team) -> dict[str, str]:
    """The workflow files that the team needs: the check of Akasha, also beside the CI of the team, and the watch
    where GitHub cannot protect the default branch."""
    files = {CHECK_FILE: _template("akasha.yml", team)}
    if team.server_rules == "akasha":
        files[WATCH_FILE] = _template("akasha-watch.yml", team)
    return files


def leftovers(team: Team) -> list[str]:
    """The workflow files of Akasha that the team does not need now."""
    return [path for path in (CHECK_FILE, WATCH_FILE) if path not in workflows(team)]


def _server_file(root: Path, branch: str, path: str) -> str | None:
    shown = repo.git(root, "show", f"origin/{branch}:{path}")
    return shown.stdout.replace("\r\n", "\n") if shown.returncode == 0 else None


def repository(root: Path) -> dict:
    slug = repo.origin(root)
    return (repo.gh_json(root, "api", f"repos/{slug}") or {}) if slug else {}


def is_admin(root: Path) -> bool:
    return bool((repository(root).get("permissions") or {}).get("admin"))


def _names(required: object) -> set[str] | None:
    """An empty list means no checks. An incomplete response is not evidence of that."""
    if not isinstance(required, dict) or not ("contexts" in required or "checks" in required):
        return None
    contexts, checks = required.get("contexts", []), required.get("checks", [])
    if not isinstance(contexts, list) or not isinstance(checks, list):
        return None
    names = contexts + [item.get("context") if isinstance(item, dict) else None for item in checks]
    return set(names) if all(isinstance(name, str) and name for name in names) else None


def _branch_checks(branch: dict) -> set[str] | None:
    protection = branch.get("protection")
    if branch.get("protected") is not True or not isinstance(protection, dict):
        return None
    return _names(protection.get("required_status_checks"))


def guards_checks(branch: dict, team: Team) -> bool:
    """True when the protection of a branch (as `repos/{slug}/branches/{name}` tells it) requires each check of the
    team: only then GitHub stops a merge before the checks pass."""
    names = _branch_checks(branch)
    return names is not None and set(team.status_checks) <= names


def protected(root: Path, team: Team) -> bool | None:
    """True when GitHub protects the default branch now with the checks of the team, None when GitHub does not
    answer. Any collaborator can ask."""
    base, branch = f"repos/{repo.origin(root)}", quote(repo.default_branch(root), safe="")
    found = repo.gh_json(root, "api", f"{base}/branches/{branch}")
    if not isinstance(found, dict) or not isinstance(found.get("protected"), bool):
        return None
    if not found["protected"]:
        return False
    names = _branch_checks(found)
    wanted = set(team.status_checks)
    if names is not None and wanted <= names:
        return True
    # GitHub can omit checks imposed by rulesets from the branch summary. Apply, setup and landing
    # must agree even when some checks come from the organization and others from classic protection.
    path = f"{base}/rules/branches/{branch}"
    try:
        pages = repo.gh_json(root, "api", path, "--paginate", "--slurp")
        extra = _ruleset_checks(_pages(pages, path), branch)
    except RuntimeError:
        return None
    if wanted <= (names or set()) | extra:
        return True
    return None if names is None else False


def _pages(data: object, path: str) -> list:
    if isinstance(data, list) and data and all(isinstance(page, list) for page in data):
        return [item for page in data for item in page]
    raise RuntimeError(f"GitHub returned incomplete data for {path}")


def _read(root: Path, path: str, *, pages: bool = False) -> dict | list:
    """Read all pages before planning any writes. A failed read never counts as an empty list."""
    flags = ("--paginate", "--slurp") if pages else ()
    done = repo.gh(root, "api", path, *flags)
    if done.returncode:
        raise RuntimeError(f"GitHub could not read {path}: {repo.said(done)}")
    try:
        data = json.loads(done.stdout)
    except ValueError:
        data = None
    if pages:
        return _pages(data, path)
    if isinstance(data, dict) and data:
        return data
    raise RuntimeError(f"GitHub returned incomplete data for {path}")


def _protection(root: Path, path: str) -> dict | None:
    """The classic protection, {} when absent, None only when the plan does not offer it."""
    done = repo.gh(root, "api", path)
    if done.returncode:
        message = done.stdout + done.stderr
        if "403" in message and NO_PLAN in message:
            return None
        if "404" in message and "branch not protected" in message.lower():
            return {}
        raise RuntimeError(f"GitHub could not read protection for {path}: {repo.said(done)}")
    try:
        data = json.loads(done.stdout)
    except ValueError:
        data = None
    if not isinstance(data, dict) or not data:
        raise RuntimeError(f"GitHub returned incomplete protection for {path}")
    return data


def status(root: Path) -> list[str]:
    """What is not as the team config on the default branch needs. Empty when the server side is ready."""
    slug = repo.origin(root)
    if not slug:
        return ["origin is not a GitHub repository"]
    branch = repo.default_branch(root)
    repo.fetch(root, branch)
    if not config.on_server(root, branch):
        return [f"{branch} on the server has no {CONFIG_FILE} yet: merge the setup pull request"]
    team = config.shared(root, branch)
    problems = []
    for path, text in workflows(team).items():
        if _server_file(root, branch, path) != text:
            problems.append(f"{path} on {branch} is missing or old: an administrator runs `akasha setup` and merges it")
    if team.server_rules == "github":
        found = protected(root, team)
        if found is None:
            problems.append(f"GitHub did not confirm the protection of {branch}. Check access and retry")
        elif not found:
            problems.append(f"{branch} does not require all team checks. Review `akasha setup --dry-run` first")
    return problems


@dataclass
class _Policy:
    mode: str
    classic: dict
    missing: list[str]
    kept_rules: tuple[str, ...] = ()


def _ruleset_checks(active: list, branch: str) -> set[str]:
    """Only required_status_checks supplies check names. GitHub enforces other rules independently."""
    required = set()
    for rule in active:
        kind = rule.get("type") if isinstance(rule, dict) else None
        params = rule.get("parameters", {}) if isinstance(rule, dict) else None
        if not isinstance(kind, str) or not kind.strip() or not isinstance(params, dict):
            raise RuntimeError(f"Cannot interpret the {kind} rule on {branch}")
        if kind == "required_status_checks":
            contexts = _names({"checks": params.get("required_status_checks")})
            if contexts is None:
                raise RuntimeError(f"Cannot read required status checks of a ruleset on {branch}")
            required.update(contexts)
    return required


def _policy(root: Path, base: str, branch: str, team: Team) -> _Policy:
    """Read both sources of protection. Never replace a classic policy or edit any ruleset."""
    path = f"{base}/branches/{branch}"
    classic = _protection(root, path + "/protection")
    if classic is None:
        if _read(root, path).get("protected") is not False:
            raise RuntimeError(f"Cannot determine the protection of {branch} on this GitHub plan")
        return _Policy("akasha", {}, [])
    active = _read(root, f"{base}/rules/branches/{branch}", pages=True)
    checks = _names(classic.get("required_status_checks"))
    required = (checks or set()) | _ruleset_checks(active, branch)
    for rule in active:
        if rule["type"] == "pull_request":
            methods = rule.get("parameters", {}).get("allowed_merge_methods", ["squash"])
            if not isinstance(methods, list) or "squash" not in methods:
                raise RuntimeError(f"A rule on {branch} forbids squash merges. Existing policy kept")
    missing = [name for name in team.status_checks if name not in required]
    # The contexts endpoint only adds to an existing required-checks section. Creating that section with
    # PUT on an already protected branch would replace unrelated policy, including reviewers and app IDs.
    can_create = not classic and not active and _read(root, path).get("protected") is False
    if missing and checks is None and not can_create:
        raise RuntimeError(f"Keep existing protection of {branch}. Add these required checks in GitHub first: "
                           f"{', '.join(missing)}")
    return _Policy("github", classic, missing, tuple(sorted({rule["type"] for rule in active})))


@dataclass
class _Setup:
    base: str
    branch: str
    policy: _Policy
    settings: dict
    labels: list[str]

    def steps(self) -> list[str]:
        steps = []
        if self.policy.missing:
            action = "add only the missing checks" if self.policy.classic else "create protection with checks"
            steps.append(f"{self.branch}: {action} {', '.join(self.policy.missing)}")
        if self.settings:
            steps.append("enable " + ", ".join(self.settings))
        steps.extend(f"create label {name}" for name in self.labels)
        return steps


def _setup(root: Path, team: Team) -> _Setup:
    slug = repo.origin(root)
    if not slug:
        raise RuntimeError("origin is not a GitHub repository")
    base, branch = f"repos/{slug}", repo.default_branch(root)
    # repo.me caches the answer in the checkout. Setup planning must be read-only.
    if team.admins:
        login = _read(root, "user").get("login")
        if not isinstance(login, str) or login.lower() not in team.admins:
            raise PermissionError(f"{login or 'this account'} is not in [team] admins of {CONFIG_FILE}")
    info = _read(root, base)
    permissions = info.get("permissions")
    if not isinstance(permissions, dict) or permissions.get("admin") is not True:
        raise PermissionError(f"GitHub did not confirm administrator access to {slug}")
    if info.get("default_branch") != branch:
        raise RuntimeError(f"Confirm the default branch of {slug} and update origin/HEAD before setup")
    branch = quote(branch, safe="")
    listed = _read(root, f"{base}/labels", pages=True)
    if not all(isinstance(item, dict) and isinstance(item.get("name"), str) for item in listed):
        raise RuntimeError("GitHub returned incomplete labels")
    existing = {item["name"].lower() for item in listed}
    # Read protection last, immediately before apply. A dry-run is never reused to authorize a later write.
    policy = _policy(root, base, branch, team)
    wanted = ["allow_squash_merge"]
    if policy.mode == "github":
        wanted.append("allow_auto_merge")
    if any(not isinstance(info.get(key), bool) for key in wanted):
        raise RuntimeError("GitHub did not return the repository merge settings")
    return _Setup(base, branch, policy, {key: True for key in wanted if not info[key]},
                  [name for name in LABELS if name not in existing])


def preview(root: Path, team: Team | None = None) -> tuple[str, list[str]]:
    """Report the mode and the writes that a subsequent --apply would need in the current state."""
    change = _setup(root, team or config.load(root))
    mode = ("require team checks before merge" if change.policy.mode == "github" else
            "branch protection is unavailable on this plan. Akasha checks locally and watches after merge")
    steps = change.steps() or ["no settings or label changes"]
    if change.policy.kept_rules:
        steps.append(f"keep active rules unchanged: {', '.join(change.policy.kept_rules)}")
    kept = [name for name in LABELS if name not in change.labels]
    if kept:
        steps.append(f"keep existing labels {', '.join(kept)}")
    return change.policy.mode, [f"GitHub target for {change.base}: {mode}", *[f"GitHub: {s}" for s in steps]]


def plan(root: Path, team: Team | None = None) -> list[str]:
    return preview(root, team)[1]


def _write(root: Path, method: str, path: str, payload: dict) -> None:
    done = repo.gh(root, "api", "--method", method, path, "--input", "-", payload=payload)
    if done.returncode:
        raise RuntimeError(f"GitHub refused {method} {path}: {repo.said(done)}")


def _protect(root: Path, team: Team, change: _Setup) -> None:
    path = f"{change.base}/branches/{change.branch}/protection"
    old = change.policy.classic
    if old:
        _write(root, "POST", path + "/required_status_checks/contexts", {"contexts": change.policy.missing})
    else:
        # PUT is only safe when both the branch and its active rules confirm there is no protection.
        _write(root, "PUT", path, protection(team))
    actual = _policy(root, change.base, change.branch, team)
    if actual.mode != "github" or actual.missing or not actual.classic:
        raise RuntimeError(f"GitHub did not confirm the new checks on {change.branch}")
    checks = actual.classic.get("required_status_checks")
    names = _names(checks)
    if names is None or not set(change.policy.missing) <= names:
        raise RuntimeError(f"GitHub did not confirm the new checks on {change.branch}")
    if old:
        previous = old["required_status_checks"]
        other = {k: v for k, v in old.items() if k != "required_status_checks"}
        unchanged = (all(actual.classic.get(k) == v for k, v in other.items())
                     and previous.get("strict") == checks.get("strict")
                     and (_names(previous) or set()) <= names
                     and all(item in checks.get("checks", []) for item in previous.get("checks", [])))
        if not unchanged:
            raise RuntimeError(f"Protection changed during setup. Review prior rules and check sources on {change.branch}")
    elif checks.get("strict") is not True or not isinstance(actual.classic.get("required_pull_request_reviews"), dict):
        raise RuntimeError(f"GitHub did not confirm the pull request and strict check requirements on {change.branch}")
    else:
        for flag in ("allow_force_pushes", "allow_deletions"):
            value = actual.classic.get(flag)
            if (value.get("enabled") if isinstance(value, dict) else value) is not False:
                raise RuntimeError(f"GitHub did not confirm {flag} is off on {change.branch}")


def apply(root: Path, team: Team | None = None) -> tuple[str, list[str]]:
    """Only mutate remote settings. The caller writes the server mode after all writes have been checked."""
    team = team or config.load(root)
    change = _setup(root, team)
    steps = change.steps()
    completed = []
    try:
        if change.policy.missing:
            _protect(root, team, change)
            completed.append(steps.pop(0))
        if change.settings:
            _write(root, "PATCH", change.base, change.settings)
            current = _read(root, change.base)
            if any(current.get(key) is not True for key in change.settings):
                raise RuntimeError("GitHub did not confirm the repository merge settings")
            completed.append(steps.pop(0))
        for name in change.labels:
            color, text = LABELS[name]
            path = change.base + "/labels"
            _write(root, "POST", path, {"name": name, "color": color, "description": text})
            label = _read(root, f"{path}/{name}")
            if label.get("name") != name or label.get("color") != color or label.get("description") != text:
                raise RuntimeError(f"GitHub did not confirm the new label {name}")
            completed.append(steps.pop(0))
    except RuntimeError as error:
        raise RuntimeError(f"{error}. Verified: {', '.join(completed) or 'nothing'}. "
                           f"Unconfirmed or pending: {', '.join(steps)}. Check GitHub for partial changes, "
                           "then run `akasha setup --dry-run` before retrying") from error
    return change.policy.mode, []
