# task 사용법 (메인 세션용)

서브세션에 일을 맡기고 · 기다리고 · 검토하고 · 병합하고 · 닫는 일을 `task` 명령으로 한다. 판단(검토·병합 여부)은 메인이, 반복 작업은 명령이 한다. 메인 세션의 판단 절차 `rules/main-session.md`. 설치: `~/herdr-task/install.sh`(링크: `~/.local/bin/task`, `task-feature`·`task-fix` 템플릿, 작업판 mod).

## 명령

| 명령 | 하는 일 |
|---|---|
| `task new feature\|fix <짧은이름> --title "<제목>" --file <작업글.md> [--repo <경로>] [--item <키>]` | 본 폴더가 main·깨끗한지 확인 → 최신 main에서 작업 공간(`<저장소>/.claude/worktrees/task-<id>`)·브랜치 `task/<id>` → 저장소 준비 스크립트(`.task/setup.sh` → `.huly/…` → `.plane/…`) → Herdr 스페이스 → 서브세션(메인의 자식, `--outlive-parent`) → 상태 파일. 부른 터미널이 주인 |
| `task ls [--json]` | 작업 목록: 단계·에이전트 상태·↑앞섬 ↓뒤처짐·변경 수·겹침 |
| `task wait` | 내 작업의 단계·에이전트 상태가 바뀔 때까지 기다리고 바뀐 줄을 출력(백그라운드로 걸어 두고 끝나면 다시 건다) |
| `task send <id> "<글>"` | 서브세션이 질문 창 등으로 blocked면 풀릴 때까지 기다렸다 보낸다(`TASK_MAX_WAIT_SECONDS`, 기본 1800) |
| `task stage <id> <단계>` | 단계를 바꾼다. 메인은 `수정 중`(수정 요청 때)과 병합 전후에 쓴다 |
| `task plan <id> <경로>` | 계획 문서 경로를 적는다(작업 공간 안의 있는 파일, 상대 경로 가능). 작업판의 [계획] 버튼이 이것을 연다. feature 템플릿이 계획 문서를 쓴 뒤 부른다 |
| `task report <id> "<한 줄>" [--restart]` | (서브세션이 부름) 단계를 `검토 대기`로 하고 지금 주인에게 넘김 메시지를 보낸다 |
| `task adopt <id>` | 부른 터미널을 새 주인으로(메인을 다른 탭에서 새로 켰을 때) |
| `task resume <id>` | 서브세션이 사라졌을 때(앱·Mac 재시작) 같은 작업 공간·스페이스에서 `claude … --continue`로 다시 띄운다 |
| `task review <id>` | 보고서 · 기준 대비 diff 요약 · main이 앞선 커밋 수 · 커밋 안 한 변경 · 겹치는 파일 · rerun.sh 유무 |
| `task test <id> [--timeout S]` | `.task/rerun.sh`를 빈 포트·임시 폴더(`TASK_PORT`·`TASK_TMP`)로 돌리고, 끝나면 그 포트의 프로세스·임시 폴더를 정리하고 새로 생긴 무시 파일을 알린다 |
| `task sync <id>` | 작업 공간이 깨끗하면 최신 main에 ff로 맞춘다, 아니면 서브세션에 맞추라고 보낸다 |
| `task merge <id> --message <파일>` | 본 폴더가 main·깨끗한지 확인(아니면 거절) → 작업 공간 변경을 커밋(`.task/` 제외) → main 위로 rebase(충돌이면 중단하고 거절) → 본 폴더에서 `merge --ff-only` → 단계 `병합됨`. **push 안 함**. `needs_restart`면 "서버를 다시 켜야 합니다" 안내 |
| `task close <id> [--no-push] [--abandon]` | 병합된 작업: main push(origin 있을 때, 한 번) → 서브세션 끄기 → 스페이스 닫기 → 작업 공간·브랜치 지우기 → 보고서·상태 파일 보관(`~/.local/state/herdr-task/archive/<id>/`). `--abandon`: 병합 안 하고 그만둠, 변경 전부를 `work.patch`로 보관한 뒤 지움. 병합 뒤 커밋 안 한 변경이 있으면 멈춤 |

단계: `인터뷰` → `계획 승인 대기` → `구현` → `검토 대기` ⇄ `수정 중` → `병합됨` → `닫힘`(fix는 `구현`부터). 서브세션 터미널이 사라졌는데 단계가 `병합됨`·`닫힘`이 아니면 `task ls`·작업판에 `중단됨`으로 보인다.

환경 변수: `TASK_STATE_DIR`(상태 폴더, 시험용), `TASK_POLL_SECONDS`·`TASK_MAX_WAIT_SECONDS`(send 대기), `TASK_TEMPLATE_FEATURE`·`TASK_TEMPLATE_FIX`(템플릿 이름 바꾸기, 시험용), `TASK_TEMPLATE_DIR`(resume이 읽는 템플릿 폴더).

## 한 작업의 흐름 (my-app 예)

```bash
# 1) 작업 글(PM 요청 원문, 먼저 읽을 것, 할 것·하지 않을 것, 겹칠 파일, 시험 명령·포트)을 scratchpad에 쓴다
task new feature video-pick --title "대표 영상 자동 선택" --file $SCRATCH/video-pick.md --repo ~/repository/my-app
task wait            # 백그라운드로. 알림이 오면 읽고 다시 건다
# 2) blocked → PM에게 그 탭(인터뷰·승인 질문)을 보라고 안내.  '검토 대기' → 아래로
task review <id>     # 보고서·diff·겹침
git -C <작업 공간> diff <기준>…   # 코드를 직접 읽는다
task test <id>       # rerun.sh를 다른 포트로
# 부족하면
task stage <id> "수정 중" && task send <id> "<구체적인 수정 요청>"
# 통과하면: 계획 문서 상태 줄을 작업 공간에서 고치고
task merge <id> --message $SCRATCH/msg.txt
# 서버 재시작이 필요하면 PM에게 먼저 묻고 저장소의 방법으로 → 실제 화면 확인
task close <id>      # push 포함. push 없이 닫으려면 --no-push
```

겹침 경고(`task ls`·작업판의 ⚠)가 뜨면 두 작업의 순서를 정해 `task send`로 알린다. Huly·Plane 저장소는 `--item <키>`로 작업 항목을 잇고, 항목 상태는 메인이 `huly`/`plane` MCP로 맞춘다(`task`는 MCP를 부르지 않는다, Done/Canceled는 PM만).

## 알아 둘 것

- 작업판 mod(`task-board`)는 `herdr-app do mod.open --name task-board`로 가운데 창으로 연다. 늘 보이게 하려면 Herdr 레이아웃에 기둥을 하나 만들어 이 mod를 둔다. 계획 문서 버튼은 상태 파일의 `plan` 값(`task plan`)이 있을 때만 보인다.
- 이미 있는 서브세션(예: task 이전에 띄운 것)은 `task`가 모른다. 새 작업부터 쓴다.
- Claude Code가 작업 공간 경로별 대화 기록 폴더를 `~/.claude/projects/` 아래에 만든다. 닫아도 남는다.
- 시험에서 `hc send`로 대화형 `zsh`에 명령을 치면 셸 시작(pyenv rehash 잠금 등)이 느릴 때 몇십 초씩 늦는다. 자동화는 `hc run --no-parent -- bash -c '…; exec cat'`처럼 프로그램으로 시작하는 쪽이 안정적이다.

## 확인한 동작

- 템플릿 첫 메시지는 `템플릿 본문 → 빈 줄 → 작업 글` 순서로 전달된다. 그래서 `task-feature`는 첫 줄에 슬래시 명령을 쓰지 않고 "interview-me 스킬을 써서"라고 적는다.
- 저장소 안 `.claude/worktrees/`에서 띄운 `claude`는 폴더 믿음 확인 창 없이 시작했다(2026-11-23 확인). 커밋된 `.claude/settings.json`은 작업 공간에 따라오지만 `.claude/settings.local.json` 같은 추적 안 되는 파일은 복사되지 않는다. 필요하면 저장소의 `.task/setup.sh`에서 복사한다.
- 작업 공간 경로별 대화 기록 폴더가 `~/.claude/projects/`에 생기고, 작업을 닫아도 남는다.
