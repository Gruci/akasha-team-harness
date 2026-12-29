[English](README.md) · **한국어**

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code와 Codex를 위한 팀 하네스">

[팀원으로 시작하기](#팀원으로-시작하기) · [관리자 설정](#관리자-설정) · [문서](docs/README.md) · [v2.5.0 릴리스](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)

</div>

**Akasha는 Claude Code와 Codex에 팀의 승인 절차와 테스트 기준을 적용하는 오픈소스 도구입니다.**

원하는 기능을 설명하고 브라우저에서 시안을 확인한 뒤 채팅으로 승인하세요. 에이전트가 구현과 테스트를 맡고, 팀은 GitHub에서 작업별 진행 상황과 검토 결과를 확인할 수 있습니다.

## 요청부터 병합까지

| 단계 | 진행 방식 |
|---|---|
| 작업 시작 | Akasha가 작업마다 별도 브랜치와 작업 폴더를 만들고 GitHub에 초안 풀 리퀘스트(PR)를 엽니다. 다른 작업과 수정할 파일이 겹치면 알려 줍니다. |
| 시안 승인 | 요청자가 화면과 동작, 데이터의 출처와 계산 기준을 확인합니다. 수정을 요청하면 에이전트가 시안을 고쳐 다시 승인을 받습니다. |
| 구현과 검토 | 별도의 검토 에이전트가 구현 전에 계획을 검토하고, 테스트를 통과한 뒤에는 구현 결과를 승인된 시안과 대조합니다. |
| 병합 | 필수 검사와 검토를 통과한 PR을 하나씩 병합합니다. 그사이 기본 브랜치가 바뀌면 최신 변경을 반영하고 다시 검사합니다. |

작은 수정은 변경 전후를 비교해 승인할 수 있습니다. 팀이 [미리 허용한 반복 작업](docs/team-config.md#quick)은 건별 승인을 생략할 수 있습니다.

<details>
<summary>여러 팀이 동시에 작업하는 과정 보기</summary>

<img src="docs/readme/how-it-works.ko.svg" width="1120" alt="각 팀의 작업이 차례로 병합되고 다음 작업에서 기존 구현과 테스트를 확인하는 과정">

</details>

## 팀의 결정 기록

승인한 시안과 계획, 검토 결과는 [코드와 함께 Git에 남습니다](docs/how-it-works.md#where-akasha-keeps-its-data). 다른 팀원이 새 대화에서 관련 기능을 요청하면 에이전트가 기존 구현과 사용처, 테스트를 찾아 어떤 기준을 다시 적용할 수 있는지 확인합니다.

여러 기능에서 쓰는 업무 규칙은 적용 범위와 예외를 [팀 지식](docs/team-knowledge.md)으로 기록하고 관련 코드와 테스트에 연결할 수 있습니다. 규칙이나 연결된 코드가 바뀌면 Akasha는 각 테스트가 실행돼 통과했는지 확인합니다.

## 시작하기

Git, GitHub CLI(`gh`), Python 3.11 이상과 Claude Code 또는 Codex를 준비하세요. **작업할 저장소**에 쓰기 권한이 있는 계정으로 `gh auth login`을 실행하세요. Windows에서는 아래의 `python3`을 `py -3`으로 바꿔 실행하세요.

### 팀원으로 시작하기

기본 브랜치의 최신 변경을 받은 뒤 팀 저장소의 루트에서 설치를 진행하세요.

**Claude Code** 사용자는 터미널에서 팀이 지정한 버전의 플러그인을 설치하세요.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

**Codex** 사용자는 팀 저장소의 `AGENTS.md`에 적힌 설치 명령을 실행한 뒤 `python3 -m akasha doctor`로 설치 상태와 권한을 확인하세요.

설치가 끝나면 팀 저장소에서 새 대화를 열고 원하는 변경을 설명하세요.

### 관리자 설정

저장소에 처음 도입할 때는 관리자 한 명이 아래 두 방법 중 하나를 선택합니다.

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

미리보기에서는 파일이나 GitHub 설정을 바꾸지 않습니다. 변경할 파일과 기존 CI 명령을 확인하고, 필수 검사와 브랜치 보호 규칙을 정한 뒤 [관리자 가이드](docs/admin.md#the-steps)에 따라 설정을 적용하고 PR을 병합하세요.

## 운영 시 확인할 사항

- 시안과 작업 기록은 Git에 저장됩니다. [중계 프로그램](docs/admin.md#agent-accounts)으로 받은 요청은 원문도 남으므로 개인정보와 비밀값은 제외하세요.
- GitHub에서 필수 검사를 통과해야만 병합할 수 있도록 [브랜치 보호](docs/admin.md#server-rules)를 설정하세요. 서비스 배포를 추적하려면 [배포 워크플로](docs/team-config.md#deploy)를 연결하세요.

[작업 절차](docs/how-it-works.md) · [팀 설정](docs/team-config.md) · [명령어](docs/commands.md) · [버전 업데이트](docs/admin.md#change-the-rules-or-update-akasha)

---

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · [MIT License](LICENSE)
