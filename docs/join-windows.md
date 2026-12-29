# Windows에서 팀에 합류하기

관리자가 제공한 **Akasha-Join.exe**를 사용합니다. Git, GitHub CLI, Python 3.11 이상(Windows `py` 런처와 Tcl/Tk 포함), 사용할 도구의 CLI가 필요합니다. 프로그램이 없으면 설치 안내를 확인하고 다시 여세요.

1. **GitHub 로그인 · 목록 가져오기**를 누릅니다. 처음에는 GitHub에서 직접 로그인하고 권한을 승인하세요.
2. 팀 저장소를 선택합니다. 목록에 없으면 관리자가 보낸 GitHub 주소를 붙여 넣습니다.
3. 저장할 상위 폴더와 Codex 또는 Claude Code를 선택하고 **내려받고 설정 확인**을 누릅니다.
4. 저장소, 커밋, 설치 경로와 팀 버전을 확인합니다. 신뢰하는 팀의 저장소에만 설치를 허용하세요. 환경 점검 중 팀에서 지정한 프로그램이 실행될 수 있습니다.
5. 점검을 통과하면 **프로젝트 열기**를 누르세요. 도구에서 추가 로그인이나 프로젝트 신뢰 확인을 요청하면 직접 진행합니다.

저장소 쓰기 권한이 없으면 관리자에게 요청하세요. 같은 폴더에 작업 중인 변경이 있거나 기본 브랜치와 다르면 새 상위 폴더를 선택하세요. 기존 작업은 덮어쓰지 않습니다. 점검이 실패하면 표시된 내용을 해결한 뒤 같은 저장소로 다시 시도할 수 있습니다.

설치 도우미는 팀이 지정한 **공개 GitHub 태그**를 사용합니다. 같은 버전 번호의 로컬 개발 빌드로 바꿔 설치하지 않습니다. 별도 중앙 서버는 사용하지 않습니다.

## English

Use **Akasha-Join.exe** supplied by your administrator. Install Git, GitHub CLI, Python 3.11 or newer with the Windows `py` launcher and Tcl/Tk, and the CLI for the selected agent.

1. Select **Sign in to GitHub and list projects**. Complete browser login and approve permissions yourself.
2. Select a repository or paste the GitHub URL your administrator provided.
3. Choose a parent folder and either Claude Code or Codex. Select **Download and review setup**.
4. Check the repository, commit, directory and version. Continue only for a trusted project. The readiness check can execute team-configured commands.
5. After `doctor` passes, select **Open project**. Complete any agent sign-in or trust prompts yourself.

Ask the administrator for write access if needed. A conflicting or modified checkout stays untouched. Choose a different parent folder. When a prerequisite is missing or a check fails, resolve the displayed issue and retry.

## Administrator notes

Build on Windows from the source checkout with `py -3 installer/build.py`. The build uses the .NET Framework C# compiler and tests the embedded Python UI without opening a project. Distribute the resulting `Akasha-Join.exe` through your team's trusted channel. The executable is unsigned.

The helper supports github.com and HTTPS. It reads the team pin from the default commit and installs the public release for the current Windows user. A local build with the same version number is separate. Codex uses the committed hooks and instructions. Claude Code also registers the team's local marketplace and checks the installed plugin version. A conflicting marketplace requires administrator help.

Missing Git identity fields are set only for this repository using the GitHub login and no-reply email. The helper leaves the team's setup and existing identity settings intact. GitHub CLI handles authentication. Akasha Join does not request a token or store passwords. For other platforms, see [manual installation](../README.md#join-a-team).
