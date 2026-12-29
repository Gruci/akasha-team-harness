[English](README.md) · **한국어**

<div align="center">
<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code와 Codex">
</div>

**Akasha는 현업과 개발자가 Claude Code나 Codex로 같은 제품을 만드는 오픈소스 협업 도구입니다.**

코드를 몰라도 됩니다. 원하는 기능을 설명하고 브라우저에서 시안을 확인하세요. 승인하면 AI가 팀의 GitHub 저장소에 기능을 구현하고, 합의한 동작을 테스트로 남깁니다.

<img src="docs/readme/team-flow.ko.svg" width="860" alt="현업은 기대하는 결과를 확인하고 개발자는 필수 검사를 정합니다. AI가 코드와 테스트에 남긴 기준을 다음 팀원이 찾아 씁니다.">

다른 팀원이 새 대화를 열어도 AI는 기존 코드와 테스트에서 업무 기준을 찾습니다. 여러 기능이 같은 기준을 쓰면 AI가 **업무 용어와 그 뜻, 예외, 관련 기능, 테스트**를 연결해 기록할 수 있습니다. 이렇게 팀의 온톨로지가 쌓입니다.

[처음 쓰는 법](docs/how-it-works.ko.md) · [설치](#시작하기) · [상세 문서](docs/README.md) · [v2.5.0](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)

## 시작하기

Git, GitHub CLI, Python 3.11 이상과 Claude Code 또는 Codex를 준비하세요. 팀 저장소에 쓰기 권한이 있는 계정으로 `gh auth login`을 실행합니다. Windows에서는 `python3` 대신 `py -3`을 쓰세요.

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
