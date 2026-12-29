"""Standalone Windows team onboarding. Requires Python 3.11 with Tk, not an installed Akasha."""

from __future__ import annotations

import json
import locale
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import tomllib
from dataclasses import dataclass
from pathlib import Path

if __name__ == "__main__":
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

KOREAN = (locale.getlocale()[0] or "").lower().startswith("ko")
REPO = "Gruci/akasha-team-harness"
PLUGIN = "akasha@akasha"
MARKET = ".github/akasha"
NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def tr(ko, en):
    return ko if KOREAN else en


def slug(value):
    name = value.strip().removeprefix("https://github.com/").rstrip("/").removesuffix(".git")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}", name) or \
            name.endswith(("/.git", ".")) or re.fullmatch(
                r"(?i)(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", name.split("/")[1]):
        raise ValueError(tr("팀이 제공한 GitHub 주소를 입력하세요.", "Enter the team's GitHub URL or owner/repository."))
    return name


def tool(name):
    # Resolve tools outside the selected project. A checkout must never supply an installer executable.
    search = os.pathsep.join(p for p in os.get_exec_path() if os.path.isabs(p))
    program = shutil.which(name, path=search)
    if not program:
        providers = {"gh": "https://cli.github.com", "git": "https://git-scm.com/download/win",
                     "claude": "Claude Code CLI", "codex": "Codex CLI"}
        raise ValueError(tr(f"{name} 설치 후 다시 여세요. ", f"Install {name}, then reopen this app. ") + providers[name])
    return program


def run(args, cwd=None, *, optional=False, timeout=120):
    result = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=timeout, creationflags=HIDDEN, check=False)
    if result.returncode:
        if optional:
            return None
        if args[-1] == "doctor":
            fixes = [s[4:] for s in result.stdout.splitlines() if s.startswith("FIX ")]
            if fixes:
                raise ValueError(tr("아래 항목을 해결한 후 다시 확인하세요.\n", "Resolve these items and retry.\n")
                                 + "\n".join(fixes))
        # Do not print authentication output, command lines or repository data.
        raise ValueError(tr("실패했습니다. 로그인, 쓰기 권한, 네트워크와 팀 설정을 확인하세요.",
                            "Step failed. Check sign-in, write access, network and team configuration."))
    return result.stdout.strip()


def repositories():
    gh = tool("gh")
    if run([gh, "auth", "status", "--hostname", "github.com"], optional=True) is None:
        # The interactive GitHub CLI owns the browser flow. Never capture or persist a token.
        login = subprocess.run([gh, "auth", "login", "--hostname", "github.com", "--web", "--git-protocol", "https"],
                               creationflags=NEW_CONSOLE, check=False, timeout=900)
        if login.returncode:
            raise ValueError(tr("GitHub 로그인 취소 또는 실패", "GitHub sign-in cancelled or failed."))
    entries = run([gh, "api", "--hostname", "github.com", "user/repos?per_page=100&sort=pushed",
                   "--jq", ".[].full_name"])
    return entries.splitlines()


def tracked(folder, path):
    # Read the committed file without following links outside the checkout.
    target = folder / path
    if target.resolve() != target or not target.is_file():
        raise ValueError(tr("팀 설정 파일을 확인하세요. ", "Check the team's setup file. ") + path)
    content = run([tool("git"), "show", f"HEAD:{path}"], folder)
    if target.read_text(encoding="utf-8").strip() != content:
        raise ValueError(tr("팀 설정이 기본 브랜치와 다릅니다.", "Team setup differs from the checked commit."))
    return content


def pin(folder, agent):
    config = next((p for p in ("akasha.toml", ".github/akasha.toml") if (folder / p).is_file()), None)
    if not config:
        raise ValueError(tr("이 저장소는 관리자의 Akasha 설정이 필요합니다.", "Ask an administrator to set up Akasha first."))
    version = tomllib.loads(tracked(folder, config)).get("team", {}).get("version", "")
    if not isinstance(version, str) or not re.fullmatch(r"v?[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(tr("팀 버전이 없거나 잘못되었습니다.", "Missing or invalid team version."))
    version = version.removeprefix("v")
    if agent == "claude":
        market = json.loads(tracked(folder, MARKET + "/.claude-plugin/marketplace.json"))
        entries = market.get("plugins", [])
        source = {"source": "url", "url": f"https://github.com/{REPO}.git", "ref": f"v{version}"}
        if (market.get("name") != "akasha" or len(entries) != 1 or entries[0].get("name") != "akasha"
                or entries[0].get("version") != version or entries[0].get("source") != source):
            raise ValueError(tr("팀 버전과 Claude Code 설치 설정이 다릅니다.", "Claude Code marketplace and team pin differ."))
        enabled = json.loads(tracked(folder, ".claude/settings.json")).get("enabledPlugins", {}).get(PLUGIN)
        if enabled is not True:
            raise ValueError(tr("팀 플러그인이 꺼져 있습니다.", "The team plugin is disabled."))
    elif agent == "codex":
        if "-m akasha hook" not in tracked(folder, ".codex/hooks.json") or "akasha:start" not in tracked(folder, "AGENTS.md"):
            raise ValueError(tr("팀의 Codex 설정이 필요합니다.", "The team needs to set up Codex hooks and instructions."))
    else:
        raise ValueError("Claude Code / Codex")
    return version


@dataclass(frozen=True)
class Project:
    name: str
    folder: Path
    agent: str
    version: str
    commit: str


def verified_head(folder, name):
    git = tool("git")
    problem = tr("기존 폴더를 변경하지 않았습니다. 새 상위 폴더를 선택하세요.",
                 "Existing files were preserved. Choose a new parent folder.")
    if folder.resolve() != folder or not (folder / ".git").is_dir() or (folder / ".git").resolve() != folder / ".git":
        raise ValueError(problem)
    origin = run([git, "remote", "get-url", "origin"], folder)
    if not origin.startswith("https://github.com/") or slug(origin).casefold() != name.casefold():
        raise ValueError(problem)
    head = run([git, "rev-parse", "HEAD"], folder)
    remote = run([git, "ls-remote", "origin", "HEAD"], folder)
    if not remote or remote.split()[0] != head or run([git, "status", "--porcelain"], folder):
        raise ValueError(problem)
    return head


def prepare(name, parent, agent, step):
    name = slug(name)
    tool("git")
    gh = tool("gh")
    tool(agent)
    if not parent.strip() or not Path(parent).is_dir():
        raise ValueError(tr("저장할 상위 폴더를 선택하세요.", "Choose an existing parent folder."))
    folder = Path(parent).resolve() / name.split("/")[1]
    step(tr("GitHub 쓰기 권한 확인", "Checking GitHub write access"))
    url = f"https://github.com/{name}"
    access = run([gh, "repo", "view", url, "--json", "viewerPermission", "--jq", ".viewerPermission"])
    if access not in {"ADMIN", "MAINTAIN", "WRITE"}:
        raise ValueError(tr("관리자에게 저장소 쓰기 권한을 요청하세요.", "Ask an administrator for repository write access."))
    if not folder.exists() and not folder.is_symlink():
        step(tr("프로젝트 내려받기", "Downloading the project"))
        run([gh, "repo", "clone", url, str(folder)], timeout=900)
    step(tr("기본 브랜치와 팀 설정 확인", "Checking the default branch and team settings"))
    head = verified_head(folder, name)
    return Project(name, folder, agent, pin(folder, agent), head)


def install(project, step):
    folder, version = project.folder, project.version
    if verified_head(folder, project.name) != project.commit or pin(folder, project.agent) != version:
        raise ValueError(tr("설정이 변경되었습니다. 다시 확인하세요.", "Project changed. Review setup again."))
    git = tool("git")
    missing = [key for key in ("user.name", "user.email") if not run([git, "config", "--get", key], folder, optional=True)]
    if missing:
        step(tr("이 프로젝트의 Git 작성자 설정", "Setting the Git author for this project"))
        user = json.loads(run([tool("gh"), "api", "--hostname", "github.com", "user",
                               "--jq", "{login: .login, id: .id}"]))
        login = user["login"]
        identity = {"user.name": login, "user.email": f"{int(user['id'])}+{login}@users.noreply.github.com"}
        for key in missing:
            run([git, "config", "--local", key, identity[key]], folder)
    step(tr("팀 지정 버전 설치", "Installing the team version") + f" · Akasha {version}")
    python = [sys.executable, "-E", "-P", "-X", "utf8"]
    run([*python, "-m", "pip", "install", "--user", "--disable-pip-version-check", "--no-input",
         f"git+https://github.com/{REPO}@v{version}"], timeout=900)
    actual = run([*python, "-m", "akasha", "version"])
    if actual != version:
        raise ValueError(tr("설치된 버전과 팀 버전이 다릅니다.", "Installed version does not match the team version."))
    if project.agent == "claude":
        step(tr("Claude Code 플러그인 설치", "Installing the Claude Code plugin"))
        cmd = [tool("claude"), "plugin"]
        places = json.loads(run([*cmd, "marketplace", "list", "--json"], folder))
        registered = next((item for item in places if item.get("name") == "akasha"), None)
        if registered is None:
            run([*cmd, "marketplace", "add", "./" + MARKET], folder)
        elif not registered.get("path") or Path(registered["path"]).resolve() != folder / MARKET:
            raise ValueError(tr("다른 Akasha 설치 경로가 등록되어 있습니다. 팀 관리자에게 확인하세요.",
                                "Another Akasha marketplace is registered. Check with your administrator."))
        previous = json.loads(run([*cmd, "list", "--json"], folder))
        operation = "update" if any(p.get("id") == PLUGIN for p in previous) else "install"
        run([*cmd, operation, PLUGIN], folder, timeout=600)
        plugins = json.loads(run([*cmd, "list", "--json"], folder))
        if not any(p.get("id") == PLUGIN and p.get("version") == version for p in plugins):
            raise ValueError(tr("Claude Code 플러그인 버전을 확인하세요.", "Check the installed Claude Code version."))
    step(tr("환경 점검", "Checking readiness") + " · akasha doctor")
    run([*python, "-m", "akasha", "doctor"], folder, timeout=1800)


def launch(project):
    subprocess.Popen([tool(project.agent)], cwd=project.folder, creationflags=NEW_CONSOLE)


class Window:
    """The UI thread alone handles dialogs. No clock-based approval or automatic project launch."""

    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.busy = False
        self.project = None
        root.title("Akasha  ·  " + tr("팀 합류", "Join a team"))
        root.minsize(610, 480)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        box = ttk.Frame(root, padding=(28, 24))
        box.grid(sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(10, weight=1)
        ttk.Label(box, text=tr("팀 프로젝트 열기", "Join a team project"),
                  font=("Segoe UI", 18, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        self.connect = ttk.Button(box, text=tr("GitHub 로그인 · 목록 가져오기", "Sign in to GitHub and list projects"),
                                  command=self.login)
        self.connect.grid(row=1, column=0, columnspan=2, sticky="w", pady=(17, 12))
        ttk.Label(box, text=tr("팀 저장소 선택 또는 GitHub 주소 입력", "Choose a repository or enter its GitHub URL")
                  ).grid(row=2, column=0, columnspan=2, sticky="w")
        self.repo = ttk.Combobox(box)
        self.repo.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(5, 14))
        ttk.Label(box, text=tr("저장할 상위 폴더", "Parent folder")).grid(row=4, column=0, sticky="w")
        self.parent = ttk.Entry(box)
        self.parent.insert(0, str(Path.home()))
        self.parent.grid(row=5, column=0, sticky="ew", pady=(5, 14))
        self.browse = ttk.Button(box, text=tr("찾아보기", "Browse"), command=self.choose)
        self.browse.grid(row=5, column=1, padx=(8, 0), pady=(5, 14))
        self.agent = tk.StringVar(value="codex")
        agents = ttk.Frame(box)
        agents.grid(row=6, column=0, sticky="w")
        self.choices = []
        for key, name in (("codex", "Codex"), ("claude", "Claude Code")):
            button = ttk.Radiobutton(agents, text=name, variable=self.agent, value=key)
            button.pack(side="left", padx=(0, 22))
            self.choices.append(button)
        self.start = ttk.Button(box, text=tr("내려받고 설정 확인", "Download and review setup"), command=self.review)
        self.start.grid(row=7, column=0, sticky="w", pady=16)
        self.open = ttk.Button(box, text=tr("프로젝트 열기", "Open project"), command=self.open_project, state="disabled")
        self.open.grid(row=7, column=1, sticky="e")
        self.bar = ttk.Progressbar(box, mode="indeterminate")
        self.bar.grid(row=8, column=0, columnspan=2, sticky="ew")
        self.step = tk.StringVar(value=tr("준비", "Ready"))
        ttk.Label(box, textvariable=self.step).grid(row=9, column=0, columnspan=2, sticky="w", pady=(12, 4))
        self.detail = tk.Text(box, height=6, width=62, wrap="word", relief="flat", padx=8, pady=8,
                              font=("Segoe UI", 10), background="#eaf1f7", foreground="#17364d")
        self.detail.grid(row=10, column=0, columnspan=2, sticky="nsew")
        self.show(tr("Git, GitHub CLI와 선택한 도구의 CLI가 필요합니다. 로그인과 권한 승인은 직접 진행하세요.",
                     "You need Git, GitHub CLI and the selected agent CLI. Complete sign-in and permissions yourself."))
        root.after(100, self.poll)

    def show(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    def choose(self):
        if path := filedialog.askdirectory(parent=self.root, mustexist=True):
            self.parent.delete(0, "end")
            self.parent.insert(0, path)

    def post(self, text):
        self.events.put(("step", text))

    def work(self, fn, done):
        if self.busy:
            return
        self.busy = True
        self.open.configure(state="disabled")
        for control in (self.connect, self.start, self.parent, self.browse, self.repo, *self.choices):
            control.configure(state="disabled")
        self.bar.start(15)

        def worker():
            try:
                self.events.put((done, fn()))
            except ValueError as error:
                self.events.put(("error", str(error)))
            except (OSError, subprocess.SubprocessError, KeyError, TypeError, AttributeError):
                self.events.put(("error", tr("프로그램과 팀 설정, 네트워크를 확인한 후 다시 시도하세요.",
                                             "Check programs, team setup and the network, then retry.")))
        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        while not self.events.empty():
            action, result = self.events.get()
            if action == "step":
                self.step.set(result)
                continue
            self.busy = False
            self.bar.stop()
            for control in (self.connect, self.start, self.parent, self.browse, self.repo, *self.choices):
                control.configure(state="normal")
            if action == "error":
                self.show(result)
            else:
                action(result)
        self.root.after(100, self.poll)

    def login(self):
        self.step.set("GitHub")
        self.show(tr("GitHub 창에서 안내에 따라 로그인하세요.", "Follow GitHub's sign-in instructions."))
        self.work(repositories, self.listed)

    def listed(self, names):
        self.repo.configure(values=names)
        self.show(tr("최근 저장소 100개까지 표시합니다. 목록에 없으면 팀 주소를 붙여 넣으세요.",
                     "Up to 100 recent projects are shown. You can also paste your team's URL."))

    def review(self):
        name, parent, agent = self.repo.get(), self.parent.get(), self.agent.get()
        self.step.set(tr("필수 프로그램 확인", "Checking prerequisites"))
        self.show(name)
        self.work(lambda: prepare(name, parent, agent, self.post), self.confirm)

    def confirm(self, project):
        info = f"{project.name}  ·  {project.commit[:10]}\n{project.folder}\nAkasha {project.version}  ·  {project.agent}"
        self.show(info)
        warning = tr("이 저장소를 신뢰하고 설치하시겠습니까?\n\n사용자 계정에 팀이 지정한 공개 버전을 설치합니다. "
                     "Git 작성자 정보가 없으면 이 프로젝트에만 GitHub 이름과 비공개 이메일 주소를 설정합니다. "
                     "Claude Code는 팀 플러그인을 설치합니다. 환경 점검 중 팀이 설정한 명령이 실행될 수 있습니다.",
                     "Trust this repository and continue?\n\nInstall the team's public release for your account. "
                     "Fill missing Git author details locally with your GitHub login and no-reply email. "
                     "Claude Code also installs the team plugin. Readiness checks can run team commands.")
        if messagebox.askyesno("Akasha", info + "\n\n" + warning, default="no", parent=self.root):
            self.work(lambda: install(project, self.post), lambda _: self.ready(project))

    def ready(self, project):
        self.project = project
        self.step.set(tr("환경 점검 통과", "Readiness checks passed"))
        self.show(f"{project.folder}\nAkasha {project.version}  ·  {project.agent}")
        self.open.configure(state="normal")

    def open_project(self):
        try:
            launch(self.project)
        except (ValueError, OSError):
            self.show(tr("선택한 도구의 설치 상태를 확인하세요.", "Check the installation of the selected agent."))


if __name__ == "__main__":
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    app = tk.Tk()
    app.withdraw()
    window = Window(app)
    if sys.argv[1:] == ["--self-test"]:
        app.update_idletasks()
        app.destroy()
    else:
        app.deiconify()
        app.mainloop()
