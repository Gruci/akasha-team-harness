<p align="center">
  <img src="docs/readme/team-flow.ko.svg" width="100%" alt="Akasha — Claude Code와 Codex를 위한 팀 하네스">
</p>

[English](README.md) · **한국어**

**Akasha**는 현업과 개발자가 같은 업무 기준으로 기능을 만드는 오픈소스 팀 하네스입니다. 팀의 GitHub 저장소에서 Claude Code나 Codex에 원하는 기능을 설명하고 시안을 승인하면 AI가 구현과 테스트를 맡습니다.

- **함께 쌓는 팀 온톨로지** — 한 사람이 Claude Code에서 업무 규칙과 예외를 코드와 테스트에 연결해 두면, 다음 팀원은 이전 대화 없이도 Codex에서 같은 기준을 찾아 쓸 수 있습니다.
- **최소한의 가드레일** — 두 도구 모두 팀이 정한 필수 검사를 실행합니다. 작은 수정은 변경분 위주로 검토하고, 팀원이 기존 공용 코드를 고치면 병합 전에 관리자 승인을 받습니다.

## 시작하기

Git, GitHub CLI, Python 3.11 이상과 Claude Code 또는 Codex를 준비하세요. 팀 저장소에 쓰기 권한이 있는 계정으로 `gh auth login`을 실행합니다. Windows에서는 `python3` 대신 `py -3`을 쓰세요.

### 관리자 설정

저장소 관리자가 한 번만 설정합니다. 이미 Akasha를 쓰는 팀이라면 아래 팀원 설치부터 시작하세요.

**Claude Code** 안에서 플러그인을 설치하고 채팅으로 Akasha 설정을 미리 보여 달라고 하세요.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

**Codex**를 쓰면 훅이 사용하는 Python 환경에 설치한 뒤 팀 저장소의 최상위 폴더에서 설정을 미리 확인하세요.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.0"
python3 -m akasha setup --dry-run
```

미리보기에서는 저장소가 바뀌지 않습니다. 필수 검사와 승인 범위를 정한 뒤 AI에게 설정을 적용해 달라고 하세요. 설정 PR을 검토하고 병합하면 팀원이 참여할 수 있습니다.

### 팀원 설치

기본 브랜치를 최신 상태로 받은 뒤 팀 저장소의 최상위 폴더에서 설치하세요.

**Claude Code** 사용자는 터미널에서 다음 두 명령을 실행합니다.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

**Codex** 사용자는 팀 저장소의 `AGENTS.md`에 적힌 설치 명령을 실행한 뒤 `python3 -m akasha doctor`로 확인합니다.

이제 팀 저장소에서 새 대화를 열고 원하는 기능을 요청하세요. 시안과 작업 기록이 Git에 남으므로 개인정보와 비밀값은 제외하세요.

팀이 별도 중계 프로그램과 에이전트 계정을 운영하면 시안 단계 없이 완성된 결과를 승인합니다.

---

[처음 쓰는 법](docs/how-it-works.ko.md) · [전체 문서](docs/README.md)

Akasha 2.5.0 · MIT License · Daehyun Kim
