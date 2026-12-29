[English](README.md) · **한국어**

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code와 Codex를 위한 팀 하네스">

<img src="https://img.shields.io/badge/version-2.5.0-7c3aed" alt="버전 2.5.0">
<img src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white" alt="Python 3.11 이상">
<a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-22c55e" alt="MIT 라이선스"></a>

[시작하기](#시작하기) · [작업과 승인](#작업과-승인) · [팀 지식](#팀-지식은-어디에-남나요) · [운영 문서](docs/README.md) · [릴리스](https://github.com/Gruci/akasha-team-harness/releases)

</div>

**Akasha는 Claude Code와 Codex를 쓰는 팀이 같은 GitHub 저장소에서 변경을 제안하고, 검토하고, 병합하는 과정을 관리합니다.** 작업마다 브랜치와 작업 폴더를 분리합니다. 새 대화에서도 이전 결정의 근거를 코드와 테스트에서 찾을 수 있습니다.

> 수강생 대시보드에 나오는 진도율을 CSV에도 넣어 줘.

강의 세 개 중 두 개를 마쳤을 때 대시보드는 **66%**, 기존 통계 보고서는 **67%**를 표시한다고 해 봅시다. 둘 다 코드에서 ‘진도율’로 검색됩니다. CSV에 어떤 값을 넣어야 할까요?

1. 에이전트가 대시보드와 보고서의 계산 함수, 각 함수를 호출하는 코드, 관련 테스트를 찾습니다.
2. 대시보드에서 소수점 아래를 버린다는 사실을 테스트로 확인합니다. 시안에 CSV 예시와 기존 보고서에 미치는 영향을 표시합니다.
3. 승인 후 대시보드의 계산을 재사용하고, CSV는 66%, 기존 보고서는 67%를 유지하는지 검사합니다.

이 과정에서 수강 정지 기간을 어떻게 처리할지 정해진 적이 없다면, 선택에 따라 달라지는 결과를 보여 주고 그 부분만 묻습니다.

## 시작하기

Git, GitHub CLI(`gh`), Python 3.11 이상과 Claude Code 또는 Codex가 필요합니다. 작업할 저장소에 쓰기 권한이 있는 계정으로 `gh auth login`을 마치세요. Windows에서는 아래의 `python3` 대신 `py -3`을 사용합니다.

### 이미 Akasha를 쓰는 팀에 합류하기

기본 브랜치를 최신 상태로 받은 다음 저장소 루트에서 팀이 정한 버전을 설치합니다.

| 도구 | 할 일 |
|---|---|
| Claude Code | 터미널에서 `claude plugin marketplace add ./.github/akasha`를 실행한 뒤 `claude plugin install akasha@akasha`를 실행합니다. |
| Codex | 저장소의 `AGENTS.md`에 있는 설치 명령을 실행합니다. 새 세션에서 `python3 -m akasha doctor`로 확인합니다. |

새 대화에서 원하는 변경을 요청하세요. 다른 사람이 요청을 전달했다면 그 사람이 자신의 계정으로 작업합니다. 메신저에서 직접 요청을 받으려면 팀에서 [중계 프로그램과 에이전트 계정](docs/admin.md#agent-accounts)을 설정해야 합니다.

### 저장소에 처음 도입하기

저장소 관리자 한 명이 [릴리스 목록](https://github.com/Gruci/akasha-team-harness/releases)에서 팀이 사용할 버전을 확인하고 설정합니다.

**Claude Code**에서 플러그인을 설치합니다.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

**Codex**에서는 훅이 사용할 Python 환경에 2.5.0을 설치합니다. [설치 파일](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0)을 내려받거나 다음 명령을 실행하세요.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.5.0"
```

그다음 **제품 저장소**에서 에이전트에게 설정을 요청합니다.

> Akasha 설정을 미리 보여 줘. 기존 CI가 어느 폴더에서 어떤 테스트를 실행하는지 확인하고, 바뀔 파일과 GitHub 권한을 정리해 줘.

`python3 -m akasha setup --dry-run`으로도 확인할 수 있습니다. 진단은 기존 설정을 읽고 인식한 CI 명령을 후보로 표시합니다. 이 단계에서 명령을 실행하거나 설정을 저장하지 않습니다. 필요한 검사와 브랜치 보호, 기록 위치를 정한 뒤 [관리자 가이드](docs/admin.md)에 따라 설정 PR을 병합하세요. 영역별 문서는 필요할 때 작성하면 됩니다.

기존 팀이 2.5.0으로 올릴 때는 [버전 변경 절차](docs/admin.md#change-the-rules-or-update-akasha)를 따르세요. 2.4.x와 2.5.x는 작업을 시작하거나 이어 갈 때 같은 버전으로 취급되지 않습니다.

## 작업과 승인

<img src="docs/readme/how-it-works.ko.svg" width="1120" alt="팀원이 각자 작업하고, 최신 변경을 반영해 검사한 뒤 차례로 병합합니다. 다음 작업은 병합된 구현과 테스트에서 시작합니다.">

| 변경 범위 | 사람이 확인하는 내용 |
|---|---|
| 팀이 [사전에 허용한 반복 수정](docs/team-config.md#quick) | 허용 범위 안에서 건별 승인을 생략합니다. 처음에는 목록이 비어 있습니다. |
| 한 영역의 작은 수정 | 변경 전후를 비교하고 승인합니다. |
| 새 기능이나 업무 규칙 | 동작과 예외가 담긴 시안을 승인합니다. 별도 에이전트가 계획과 결과를 검토합니다. |
| 관리자가 진행하는 [화면 없는 작업](docs/how-it-works.md#a-task-without-a-screen) | 동작과 위험을 승인합니다. |
| 중계 프로그램으로 맡긴 작업 | 요청자가 병합 전에 완성된 결과를 승인합니다. |

질문이나 수정 요청은 승인으로 기록되지 않습니다. 같은 대화에서 [여러 작업을 골라 승인](docs/how-it-works.md#selecting-the-tasks-a-question-covers)할 수 있습니다. 변경 범위가 커지면 필요한 검토 단계도 달라집니다.

[동시에 진행한 작업](docs/how-it-works.md#many-people-at-the-same-time)은 차례로 병합합니다. 앞선 변경을 반영하고 충돌을 해결한 뒤 다시 검사합니다. 공용 코드에 필요한 [관리자 검토](docs/admin.md#approve-a-core-change)와 GitHub의 필수 리뷰도 적용됩니다.

## 팀 지식은 어디에 남나요?

기본 근거는 병합된 구현과 테스트입니다. 자주 쓰는 용어의 별칭, 적용 범위, 예외와 이유까지 남기려면 [팀 지식 JSON](docs/team-knowledge.md)을 함께 검토할 수 있습니다. [공통 업무 정의](docs/team-config.md#definitions)가 있는 용어는 해당 정의를 참조합니다.

- 기존 규칙의 결과나 적용 범위가 바뀌면 관리자가 맡습니다. 일반 팀원이 조건을 추가하려면 기존 조건과 겹치지 않는다는 점이 확인돼야 합니다.
- 기록을 바꾸거나 연결된 파일을 수정하면 필수 검사에서 해당 테스트가 실행돼 통과했는지 확인합니다. 건너뛴 테스트는 인정하지 않습니다.
- 테스트가 실제 업무 조건을 확인하는지는 독립 검토자가 판단합니다. 검색 결과는 근거를 읽기 위한 출발점입니다.

```sh
python3 -m akasha context "대시보드 진도율을 CSV에도 표시"
python3 -m akasha find "진도율"
python3 -m akasha map --knowledge --json
```

`context`는 관련 정책과 코드, 테스트를 최대 2,000자로 요약합니다. `find`로 더 찾아보거나 `map --knowledge --json`으로 원격 기본 브랜치의 팀 지식을 내보낼 수 있습니다. 내보낸 자료에는 참조 확인 상태가 담깁니다. 과거 테스트 실행 이력은 포함되지 않습니다.

## 운영 전에 확인할 사항

- 시안과 계획, 결과 요약은 [Git 기록](docs/how-it-works.md#where-akasha-keeps-its-data)에 남습니다. 중계 요청은 원문도 저장합니다. 개인정보와 비밀값을 제외하세요. 승인 기록만으로 입력자의 신원은 확인할 수 없습니다. 접근 권한과 실행 환경 격리는 팀이 관리합니다.
- 설정한 [브랜치 보호](docs/admin.md#server-rules)를 확인할 수 없으면 새 병합 요청을 보류합니다. 보호 기능을 사용할 수 없는 저장소에서는 수동 병합 후에야 감시 작업이 문제를 알릴 수 있습니다.
- 서비스 반영까지 추적하려면 [배포 워크플로](docs/team-config.md#deploy)를 연결하세요. 코드를 되돌려도 데이터는 자동으로 복구되지 않습니다.

[전체 작업 절차](docs/how-it-works.md) · [설정 항목](docs/team-config.md) · [명령어](docs/commands.md) · [업데이트와 복구](docs/admin.md#change-the-rules-or-update-akasha)

## 변경 이력

| 버전 | 주요 변경 사항 |
|---|---|
| [2.5.0](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.5.0) | 팀 지식에 적용 범위와 근거를 기록하고 연결된 테스트의 실행 결과를 확인합니다. 리뷰용 조회에서 작업자 메모를 제외하고, 설정 미리보기에 기존 CI 진단을 추가했습니다. |

## 라이선스

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · [MIT License](LICENSE)
