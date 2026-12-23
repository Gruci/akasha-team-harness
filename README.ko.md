[English](README.md) | **한국어**

<div align="center">

<img src="docs/readme/banner.svg" width="860" alt="Akasha · Claude Code와 Codex를 위한 팀 하네스">

<h3>팀이 함께 제품을 만들수록, 업무 지식이 쌓입니다.</h3>

<img src="https://img.shields.io/badge/version-2.4.2-7c3aed" alt="버전 2.4.2">
<a href="#라이선스"><img src="https://img.shields.io/badge/license-MIT-22c55e" alt="MIT 라이선스"></a>
<img src="https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white" alt="Python 3.11 이상">
<img src="https://img.shields.io/badge/engines-Claude%20Code%20%C2%B7%20Codex-111827" alt="엔진: Claude Code, Codex">

[함께 일하는 방식](#함께-일하는-방식) · [빠른 시작](#빠른-시작) · [운영과 권한](#운영과-권한) · [문서](docs/README.md) · [릴리스](https://github.com/Gruci/akasha-team-harness/releases)

</div>

**Akasha는 여러 사람이 Claude Code와 Codex로 하나의 제품을 함께 만드는 오픈소스 AI 하네스입니다.**

팀원이 시안을 보며 짚어 준 업무 기준과 예외를 AI가 제품에 반영하고 테스트로 남깁니다. 다음 작업을 맡은 동료는 다른 AI로 새 대화를 시작해도 그 기준을 이어 쓸 수 있습니다. 지난 대화를 정리해 전달하거나 규칙을 따로 등록할 필요가 없습니다.

<img src="docs/readme/how-it-works.ko.svg" width="1120" alt="두 팀과 에이전트가 각자 작업하고, 최신 변경을 반영해 검사한 뒤 하나씩 제품에 합칩니다. 다음 팀의 AI는 그 제품의 구현과 테스트에서 업무 기준을 찾습니다. 같은 기준은 재사용하고 다른 기준은 구분하며, 근거가 부족해 결과가 갈릴 때만 사람에게 묻습니다.">

## 함께 일하는 방식

### 원하는 결과를 말합니다

평소 쓰는 말로 필요한 기능을 요청하세요. AI가 기존 기능을 살펴보고 무엇이 달라질지 보여 줍니다. 시안에 빠진 조건이 있다면 그때 알려 주세요. 질문이나 수정 요청은 승인으로 기록되지 않습니다.

| 요청한 작업 | 사람이 확인하는 내용 |
|---|---|
| 팀에서 [미리 허용한 반복 수정](docs/team-config.md#quick) | 허용 범위 안에서는 건별 승인 없이 진행합니다. |
| 한 영역의 작은 수정 | 변경 전후를 비교하고 승인합니다. |
| 새 화면이나 업무 규칙 | 시안에서 동작과 결과를 확인하고 승인합니다. |
| 관리자가 맡은 [화면 없는 작업](docs/how-it-works.md#a-task-without-a-screen) | 관리자가 동작과 위험을 승인하고 AI가 구현 계획을 검토합니다. |
| 중계 프로그램으로 에이전트 계정에 맡긴 작업 | 제품에 합치기 전에 요청자가 완성된 결과를 승인합니다. |

같은 대화에서 여러 작업이 준비되면 원하는 것만 골라 [한 번에 승인](docs/how-it-works.md#selecting-the-tasks-a-question-covers)할 수 있습니다. 승인한 범위가 그대로라면 진행 알림에 다시 답할 필요가 없습니다.

### 여러 사람이 동시에 작업합니다

Akasha는 같은 GitHub 저장소에서 작업마다 독립된 공간과 변경 요청(PR)을 만듭니다. [여러 작업](docs/how-it-works.md#many-people-at-the-same-time)이 같은 파일을 고치면 AI가 서로의 변경을 확인합니다. 새 기능은 별도의 AI가 계획과 결과를 검토하고, 팀의 검사와 제품 테스트를 거칩니다.

검사를 마친 변경은 하나씩 제품에 반영합니다. 뒤에 합칠 작업은 앞선 변경을 받아 충돌이 있으면 해결하고 다시 검사합니다.

### 다음 작업은 팀이 정한 기준에서 시작합니다

AI는 [제품 지도](docs/how-it-works.md#the-map-of-the-product)에서 관련 기능을 찾고, 제품에 반영된 코드와 테스트에서 어떤 조건이 결과를 바꾸는지 확인합니다. 두 기능이 같은 업무 기준을 쓰면 검증된 구현을 재사용하고 두 기능을 함께 검사합니다. 이름이 같아도 기준이 다르면 각각의 동작을 유지합니다.

**한 번만 언급한 중요한 조건도 테스트로 남깁니다.** 이번 작업에만 적용해 달라고 한 예외는 다른 기능으로 넓히지 않습니다. [공통 업무 정의](docs/team-config.md#definitions)를 쓰는 팀에서는 AI가 여러 기능에 공통으로 적용되는 기준을 구현과 테스트에 연결합니다.

기존 기준과 요청이 충돌할 때, 어느 팀까지 적용할지 불분명할 때, 새 정책이 필요할 때도 먼저 팀이 내린 결정을 찾습니다. 그래도 결과를 정할 수 없다면 선택에 따라 무엇이 달라지는지 보여 주고 그 차이만 묻습니다.

## 빠른 시작

처음 도입할 때는 GitHub 저장소 관리자 한 명이 설정합니다. 팀에서 이미 Akasha를 쓴다면 준비를 마친 뒤 [기존 팀에 합류하기](#기존-팀에-합류하기)로 이동하세요.

저장소에서 직접 작업하려면 Git, GitHub CLI(`gh`), Python 3.11 이상과 Claude Code 또는 Codex가 필요합니다. 쓰기 권한이 있는 계정으로 `gh auth login`을 마치고 저장소 루트에서 시작하세요. Windows에서는 아래의 `python3`를 `py -3`로 바꿔 실행하세요.

### 팀에 처음 도입하기

관리자는 사용할 도구에 맞춰 한 가지 방법으로 설치합니다.

**Claude Code**에서 플러그인을 설치합니다.

```text
/plugin marketplace add Gruci/akasha-team-harness
/plugin install akasha@akasha
```

**Codex**에서는 훅이 사용하는 Python 환경에 설치하고 변경 내용을 미리 확인합니다.

```sh
python3 -m pip install "git+https://github.com/Gruci/akasha-team-harness@v2.4.2"
python3 -m akasha setup --dry-run
```

설치한 도구에서 다음과 같이 요청하세요.

> 이 저장소에 Akasha를 설정해 줘. 바뀔 파일과 GitHub 설정을 먼저 보여 주고, 기존 팀 규칙과 충돌하거나 내가 결정해야 할 부분만 알려 줘.

관리자는 [설정 가이드](docs/admin.md)에 따라 필수 검사, 브랜치 보호와 기록 보관 위치를 확인합니다. 검토한 설정을 적용하고 설정 PR을 병합하면 팀원이 합류할 수 있습니다.

### 기존 팀에 합류하기

설정이 반영된 기본 브랜치를 받은 뒤 팀이 지정한 버전을 설치합니다.

- **Claude Code** 사용자는 터미널에서 `claude plugin marketplace add ./.github/akasha`와 `claude plugin install akasha@akasha`를 차례로 실행합니다.
- **Codex** 사용자는 저장소의 `AGENTS.md`에 있는 설치 명령을 실행합니다. 새 세션에서 `python3 -m akasha doctor`로 준비 상태를 확인합니다.

이제 새 대화에서 원하는 변경을 요청하면 됩니다. 저장소에 접근할 수 없다면 민감한 정보를 지운 뒤 동료에게 요청을 전달할 수도 있습니다. 동료가 본인 계정으로 진행하며, 전달한 말이 요청자의 승인으로 기록되지는 않습니다. 사내 메신저에서 직접 요청하려면 팀에서 [중계 프로그램과 에이전트 계정](docs/admin.md#agent-accounts)을 운영해야 합니다.

## 운영과 권한

- **승인과 검토** · 사전 허용 목록은 처음에 비어 있습니다. 작은 수정도 영향 범위가 커지면 전체 검토 절차로 전환합니다. 기존 정책을 바꾸거나 확대할 때는 관리자 권한이 필요합니다. 공용 코드 변경에 필요한 [관리자 검토](docs/admin.md#approve-a-core-change)와 GitHub 필수 리뷰도 유지됩니다.
- **검사와 병합** · Akasha는 [승인한 규칙과 테스트의 연결](docs/how-it-works.md#the-preview-specifies-the-change)을 확인하고, 검토 후 내용이 바뀌면 다시 검토합니다. 업무 결과의 정확성은 시안과 실제 테스트로 검증합니다. [브랜치 보호](docs/admin.md#server-rules)를 확인할 수 없으면 새 병합 요청을 보류합니다. 보호 기능을 쓸 수 없는 저장소에서는 수동 병합을 사전에 막을 수 없어 사후 감시로 알립니다.
- **기록과 접근 권한** · 시안, 계획, 결과 요약은 [Git 기록](docs/how-it-works.md#where-akasha-keeps-its-data)에 남고 중계 요청은 원문도 저장됩니다. 개인정보와 비밀값은 제외하세요. 승인 기록은 입력자의 신원을 증명하지 않습니다. 접근 권한과 실행 환경의 격리는 팀이 관리합니다.
- **배포와 복구** · 병합 후 서비스 반영까지 확인하려면 [배포 워크플로](docs/team-config.md#deploy)를 연결하세요. 코드 변경을 되돌려도 데이터는 자동으로 복구되지 않습니다.

[작업 절차](docs/how-it-works.md) · [팀 설정](docs/team-config.md) · [명령어](docs/commands.md) · [업데이트 방법](docs/admin.md#change-the-rules-or-update-akasha) · [2.4.2 설치 파일과 변경 이력](https://github.com/Gruci/akasha-team-harness/releases/tag/v2.4.2)

## 라이선스

Daehyun Kim · [LinkedIn](https://www.linkedin.com/in/daehyun-kim-b00365176/) · [MIT License](LICENSE)
