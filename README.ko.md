<p align="center">
  <img src="docs/readme/team-flow.ko.svg" width="100%" alt="Akasha — Claude Code와 Codex를 위한 팀 하네스">
</p>

[English](README.md) · **한국어**

**Akasha**는 현업과 개발자가 같은 업무 규칙으로 기능을 만드는 오픈소스 팀 하네스입니다. 팀의 GitHub 저장소에서 Claude Code나 Codex에 원하는 기능을 설명하면 AI가 기존 규칙을 확인하고 구현과 테스트를 맡습니다.

- **함께 쌓는 팀 온톨로지** — Claude Code에서 업무 규칙과 예외를 코드와 테스트에 연결해 두면, 다음 팀원이 Codex에서 같은 규칙을 찾아 새 기능과 테스트를 연결할 수 있습니다.
- **최소한의 가드레일** — 두 도구 모두 팀이 정한 필수 검사를 실행합니다. 팀원이 기존 공용 코드를 고치면 관리자가 승인하고, 기존 업무 규칙의 결과나 적용 범위를 바꾸는 작업은 관리자가 직접 맡습니다.

<picture>
  <source media="(max-width: 680px)" srcset="docs/readme/role-flow-mobile.ko.svg">
  <img src="docs/readme/role-flow.ko.svg" width="100%" alt="사용자가 기능을 요청하면 Akasha가 기존 업무 규칙을 검색하고, 같은 기능의 기존 코드를 확인하고, 작업별로 공간을 분리합니다. 사용자가 구현 전 시안을 승인하면 AI가 구현하고 테스트합니다. 다른 AI의 검토와 필수 검사를 통과한 변경은 하나씩 병합하고, 검증한 규칙은 코드와 테스트에 연결해 기록합니다. 관리자는 필수 검사와 권한을 설정하고, 기존 공용 코드 수정을 승인하고, 규칙의 결과나 적용 범위 변경을 맡습니다.">
</picture>

직접 사용할 때는 **구현 전 시안**을 승인합니다. 별도 중계 프로그램으로 에이전트 계정에 맡기면 시안 단계 없이 **병합 전 결과**를 승인합니다.

## 시작하기

Git, GitHub CLI, Python 3.11 이상과 Claude Code 또는 Codex를 준비하세요. 팀 저장소에 쓰기 권한이 있는 계정으로 로그인합니다. Windows 팀원은 [설치 도우미](docs/join-windows.md)에서 로그인할 수 있습니다. 직접 설치할 때는 `gh auth login`을 실행하고 Windows에서는 `python3` 대신 `py -3`을 쓰세요.

### 관리자 설정

저장소 관리자가 한 번만 설정합니다. 이미 Akasha를 쓰는 팀이라면 아래 팀원 설치부터 시작하세요.

**Claude Code** 안에서 플러그인을 설치하고 채팅으로 Akasha 설정을 미리 보여 달라고 하세요.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

**Codex**를 쓰면 훅이 사용하는 Python 환경에 설치한 뒤 팀 저장소의 최상위 폴더에서 설정을 미리 확인하세요.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.1"
python3 -m akasha setup --dry-run
```

미리보기에서는 저장소가 바뀌지 않습니다. 필수 검사와 승인 범위를 정한 뒤 AI에게 설정을 적용해 달라고 하세요. 설정 PR을 검토하고 병합하면 팀원이 참여할 수 있습니다.

### 팀원 설치

**Windows**에서는 관리자가 제공한 [Akasha-Join.exe 사용 안내](docs/join-windows.md)를 따라 GitHub에 로그인하고 팀 저장소와 사용할 도구를 선택하세요. 설치 도우미에서 팀 버전을 확인하고 환경 점검을 마친 뒤 프로젝트를 열 수 있습니다.

직접 설치하려면 기본 브랜치를 최신 상태로 받은 뒤 팀 저장소의 최상위 폴더에서 진행하세요.

**Claude Code** 사용자는 터미널에서 다음 두 명령을 실행합니다.

```sh
claude plugin marketplace add ./.github/akasha
claude plugin install akasha@akasha
```

**Codex** 사용자는 팀 저장소의 `AGENTS.md`에 적힌 설치 명령을 실행한 뒤 `python3 -m akasha doctor`로 확인합니다.

이제 팀 저장소에서 새 대화를 열고 원하는 기능을 요청하세요. 시안과 작업 기록이 Git에 남으므로 개인정보와 비밀값은 제외하세요.

---

[2.5.1 변경 사항](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.1) · 다음 작업자가 `akasha status <작업명> --brief`에서 실패한 테스트, 오류 메시지와 발생 위치를 바로 확인할 수 있습니다.

[처음 쓰는 법](docs/how-it-works.ko.md) · [전체 문서](docs/README.md)

Akasha 2.5.1 · MIT License · Daehyun Kim
