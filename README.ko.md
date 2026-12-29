[English](README.md) · **한국어**

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code와 Codex">

### 코드를 몰라도 개발자와 함께 우리 제품에 기능을 추가할 수 있습니다

</div>

**Akasha는 현업 담당자와 개발자가 Claude Code나 Codex로 하나의 제품을 함께 만드는 오픈소스 협업 도구입니다.**

원하는 기능을 평소 쓰는 말로 설명하고 브라우저에서 시안을 확인하세요. 승인하면 AI가 팀의 GitHub 저장소에 코드와 테스트를 작성합니다. 개발팀은 같은 저장소에서 동시에 작업하며 어떤 변경을 직접 검토할지 정합니다.

[도입하기](#시작하기) · [팀원으로 시작하기](#팀원으로-시작하기) · [문서](docs/README.md) · [v2.5.0 릴리스](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)

<img src="docs/readme/how-it-works.ko.svg" width="1120" alt="여러 팀이 Claude Code와 Codex로 동시에 작업합니다. Akasha는 최신 코드와 함께 검사한 변경을 하나씩 병합합니다. 다음 작업에서는 기존 구현과 테스트를 다시 사용할 수 있습니다.">

## 팀이 함께 쓰면 달라지는 점

- **여러 기능을 동시에 만듭니다.** 각자 [독립된 공간](docs/how-it-works.md#many-people-at-the-same-time)에서 작업하고, 수정할 파일이 겹치면 알림을 받습니다. 동료의 변경이 먼저 반영되면 Akasha가 최신 코드로 다시 검사합니다.
- **도구를 바꿔도 팀의 결정은 남습니다.** Claude Code로 구현한 업무 규칙을 Codex에서도 코드와 테스트로 확인할 수 있습니다. 적용 범위와 예외도 [팀 지식](docs/team-knowledge.md)으로 기록할 수 있습니다.
- **개발팀이 공용 코드를 관리합니다.** 여러 기능에서 쓰는 코드를 수정할 때는 [관리자 승인](docs/admin.md#approve-a-core-change)을 받도록 설정할 수 있습니다. 어느 도구를 쓰든 팀이 정한 테스트를 통과해야 합니다.

## 시작하기

Git, GitHub CLI(`gh`), Python 3.11 이상과 Claude Code 또는 Codex를 준비하세요. **작업할 저장소**에 쓰기 권한이 있는 계정으로 `gh auth login`을 실행하세요. Windows에서는 아래의 `python3`을 `py -3`으로 바꿔 실행하세요.

### 관리자 설정

저장소 관리자는 아래 두 방법 중 하나로 Akasha를 도입하면 무엇이 바뀌는지 미리 확인할 수 있습니다.

**Claude Code**에서 다음 명령을 실행하고, 작업할 저장소에서 에이전트에게 Akasha 설정을 미리 보여 달라고 요청하세요.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

**Codex**를 쓰면 훅이 사용하는 Python 환경에 설치한 뒤 작업할 저장소 루트에서 설정을 미리 확인하세요.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.0"
python3 -m akasha setup --dry-run
```

미리보기에서는 프로젝트 파일이나 GitHub 설정을 바꾸지 않습니다. 변경 내용을 검토한 뒤 [관리자 가이드](docs/admin.md#the-steps)에 따라 필수 검사를 정하고 설정을 적용하세요.

### 팀원으로 시작하기

기본 브랜치의 최신 변경을 받은 뒤 팀 저장소의 루트에서 설치를 진행하세요.

**Claude Code** 사용자는 터미널에서 팀이 지정한 버전의 플러그인을 설치하세요.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

**Codex** 사용자는 팀 저장소의 `AGENTS.md`에 적힌 설치 명령을 실행한 뒤 `python3 -m akasha doctor`로 설치 상태와 권한을 확인하세요.

설치가 끝나면 팀 저장소에서 새 대화를 열고 원하는 변경을 설명하세요.

## 운영 시 확인할 사항

- 시안과 작업 기록은 Git에 저장됩니다. [중계 프로그램](docs/admin.md#agent-accounts)으로 받은 요청은 원문도 남으므로 개인정보와 비밀값은 제외하세요.
- GitHub에서 필수 검사를 통과해야만 병합할 수 있도록 [브랜치 보호](docs/admin.md#server-rules)를 설정하세요. 서비스 배포를 추적하려면 [배포 워크플로](docs/team-config.md#deploy)를 연결하세요.

[작업 절차](docs/how-it-works.md) · [팀 설정](docs/team-config.md) · [명령어](docs/commands.md) · [버전 업데이트](docs/admin.md#change-the-rules-or-update-akasha)

---

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · [MIT License](LICENSE)
