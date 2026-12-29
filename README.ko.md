[English](README.md) · **한국어**

<div align="center">
<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code와 Codex">
</div>

### 함께 쌓는 업무 지식, 일관된 개발 기준

**Akasha**는 현업과 개발자가 Claude Code나 Codex로 같은 GitHub 저장소에서 하나의 제품을 함께 만드는 오픈소스 팀 하네스입니다.

<img src="docs/readme/team-flow.ko.svg" width="860" alt="재무팀이 Claude Code로 수수료 조정 규칙을 남깁니다. 영업팀은 Codex로 적용 범위와 예외를 확인하고 같은 규칙을 쓰는 보고서에 테스트를 추가합니다. 두 팀은 필수 검사와 변경 범위별 검토 기준을 공유합니다.">

**팀 온톨로지를 함께 만듭니다.** 재무팀이 수수료 규칙과 예외를 코드·테스트에 연결해 두면 영업팀도 이전 대화 없이 그 근거를 찾을 수 있습니다. 새 보고서에도 같은 기준이 맞으면 기존 코드를 재사용하고 [새 사용처와 테스트를 연결](docs/how-it-works.ko.md#다음-사람이-같은-기준을-쓰려면)할 수 있습니다.

**최소한의 가드레일로 개발 기준을 맞춥니다.** 어떤 AI를 쓰든 팀이 정한 필수 검사를 실행합니다. [작은 수정](docs/workflow/task-types.md#a-quick-task)은 변경분 위주로 검토하고, 팀원이 [기존 공용 코드를 고치면](docs/workflow/checks.md#the-core) 병합 전에 관리자 승인을 받습니다.

[처음 쓰는 법](docs/how-it-works.ko.md) · [설치](#시작하기) · [상세 문서](docs/README.md) · [v2.5.0](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)

## 시작하기

**직접 사용할 때는** Claude Code나 Codex에서 원하는 기능을 설명하고 시안을 승인합니다. Git, GitHub CLI, Python 3.11 이상이 필요합니다. 팀 저장소에 쓰기 권한이 있는 계정으로 `gh auth login`을 실행하세요. Windows에서는 `python3` 대신 `py -3`을 씁니다.

**중계로 요청할 때는** 시안 단계 없이 병합 전에 완성된 결과를 승인합니다. 팀이 [중계 프로그램과 에이전트 계정](docs/admin.md#agent-accounts)을 별도로 운영해야 합니다.

### 관리자 설정

저장소 관리자가 한 번만 설정합니다. 이미 도입했다면 [팀원 설치](#팀원-설치)로 이동하세요.

**Claude Code**에서 플러그인을 설치한 뒤 채팅으로 “이 저장소에 Akasha를 설정하면 무엇이 바뀌는지 먼저 보여 줘”라고 요청하세요.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

**Codex**를 쓰면 훅이 사용하는 Python 환경에 설치하고 저장소 루트에서 설정을 미리 확인하세요.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.0"
python3 -m akasha setup --dry-run
```

미리보기는 저장소를 변경하지 않습니다. [관리자 가이드](docs/admin.md#the-steps)에 따라 필수 검사와 승인 범위를 정하고 설정을 적용한 뒤 설정 PR을 병합하세요.

### 팀원 설치

팀 저장소의 기본 브랜치를 최신 상태로 업데이트하고 최상위 폴더에서 설치하세요.

**Claude Code** 사용자는 터미널에서 아래 명령을 실행하세요.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

**Codex** 사용자는 팀 저장소의 `AGENTS.md`에 적힌 설치 명령을 실행한 뒤 `python3 -m akasha doctor`로 확인하세요.

설치가 끝나면 새 대화를 열고 [첫 기능을 요청하세요](docs/how-it-works.ko.md#첫-기능-만들기). 시안과 작업 기록이 Git에 남으므로 개인정보와 비밀값은 제외하세요.

---

[팀 설정](docs/team-config.md) · [명령어](docs/commands.md) · [업데이트](docs/admin.md#change-the-rules-or-update-akasha) · [MIT License](LICENSE) · [Daehyun Kim](https://www.linkedin.com/in/daehyun-kim-b00365176/)
