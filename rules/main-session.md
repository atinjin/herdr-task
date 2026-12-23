## 새 세션에 일 맡기기 (Herdr · task)

다른 Claude 세션(서브세션)에 일을 맡길 때는 `task` 명령을 쓴다(도구 `~/herdr-task`, 사용법 `~/herdr-task/docs/usage.md`). 작업 하나 = 저장소 안 작업 공간(`<저장소>/.claude/worktrees/task-<id>`, 브랜치 `task/<id>`, 최신 main 기준) + Herdr 스페이스(사이드바에서 저장소 아래) + 메인의 자식 서브세션(Herdr 템플릿 `task-feature`·`task-fix`: 모델·effort와 공통 규칙이 들어 있음) + 상태 파일(`~/.local/state/herdr-task/`). 판단(검토·병합 여부)은 메인이, 반복 단계는 명령이 한다.

여기서 **메인**은 사람과 대화하는 Claude 세션, **PM**은 그 사람이다.

### 언제 새 세션을 띄우나

- **PM이 지시할 때**: "N단계는 새로운 세션에서 시작시켜"처럼 말하면 그 일을 새 세션에 맡긴다.
- **새 기능 요청이면 항상**: PM이 기능을 새로 넣거나 바꾸자고 하면 메인 세션에서 바로 설계·구현하지 않고 `task new feature`로 맡긴다. 서브세션이 interview-me 스킬로 PM의 의도를 먼저 확인하고 계획 문서를 PM에게 승인받은 뒤 구현한다. 오타·버그 수정, 데이터 정리, 질문처럼 의도가 분명한 작은 일은 해당하지 않는다(메인이 직접 하거나 `task new fix`).
- **작업 항목을 쓰는 저장소**: 메인이 작업 항목을 먼저 만들고 `--item <키>`로 잇는다. 상태 변경은 메인이 그 도구로 하고, 완료 처리는 PM이 정한다.

### 띄우기

1. 작업 글을 scratchpad 파일에 쓴다. 넣을 것: PM 요청 원문, 먼저 읽을 문서·코드, 할 것·하지 않을 것, 동시에 도는 다른 작업과 겹칠 파일, 저장소만의 규칙(시험 명령·서버 포트·조심할 데이터·화면의 함정 등). 공통 규칙(작업 공간에서만 일함, 커밋 안 함, 진짜 서버 재시작 금지, 시험은 복사본·다른 포트로 하고 뒷정리, alert/confirm 금지, 보고 방법)은 템플릿에 있으니 다시 쓰지 않는다.
2. 메인 탭에서(저장소 본 폴더가 main이고 깨끗해야 함): `task new feature|fix <짧은이름> --title "<제목>" --file <작업 글> [--repo <저장소>] [--item <키>]`. 출력의 id·스페이스를 PM에게 알린다.
3. `task wait`를 백그라운드로 걸어 둔다. 바뀐 것이 있으면 끝나므로, 읽고 다시 건다.

- **모델·effort**: 템플릿의 `command` 줄에 있다. PM이 그 일에 다른 모델·effort를 말하면 아래 '예외'로 띄운다.
- **작업판**: `herdr-app do mod.open --name task-board`. 작업마다 단계·에이전트 상태·앞섬/뒤처짐·변경·겹침과 [탭으로]·[보고서]·[review] 버튼이 있다.

### 진행 중

- 서브세션이 blocked(인터뷰·승인 질문, 권한 창)면 PM에게 그 스페이스의 탭을 보라고 안내한다. 메인이 대신 답하지 않는다.
- 알릴 것은 `task send <id> "<글>"`(질문 창이 열려 있으면 닫힐 때까지 기다렸다 보냄). 상태는 `task ls`, 화면은 `hc read <터미널> --lines 0`.
- `task ls`·작업판에 ⚠ 겹침이 뜨면 두 작업의 순서를 정해 `task send`로 알린다. 메인 세션은 다른 작업이 고치고 있는 파일을 고치지 않는다.
- 메인 세션을 다른 탭에서 새로 켰으면 `task adopt <id>`. 앱·Mac을 다시 켜서 서브세션이 사라졌으면(`중단됨`) `task resume <id>`.

### 끝나면

1. **서브세션이 넘긴다**: `.task/report.md`(바꾼 파일, 확인 결과와 방법, 스크린샷 경로, 계획과 다르게 한 점, 되돌린 설정·데이터, 사고 경위, 남은 일)를 쓰고 `task report <id> "<한 줄>" [--restart]`(단계 `검토 대기`, 주인에게 메시지). 그 뒤로는 메인의 수정 요청만 처리한다.
2. **메인이 검토한다**: `task review <id>` → 바뀐 코드를 직접 읽고(`git -C <작업 공간> diff <기준>`) → `task test <id>`(서브세션이 남긴 `.task/rerun.sh`를 다른 포트로) → 스크린샷을 본다. 지시에 없던 변경이 있으면 그 세션의 기록(`~/.claude/projects/<작업 공간 경로의 /와 .을 -로 바꾼 이름>/<세션 ID>.jsonl`)에서 경위를 확인해 PM에게 알린다. 부족하면 `task stage <id> "수정 중"` 뒤 `task send <id> "<구체적인 수정>"`.
3. **메인이 완료시킨다**: 작업 공간의 계획 문서 상태 줄을 고치고 `task merge <id> --message <파일>`(커밋·rebase·ff 병합, push 안 함) → 서버 재시작이 필요하면 PM에게 먼저 묻고 저장소의 방법으로 → 실제 화면 확인 → `task close <id>`(push, 서브세션·스페이스·작업 공간·브랜치 정리, 보고서 보관) → PM에게 완료 보고.
4. 그만둘 때는 `task close <id> --abandon`(변경을 `~/.local/state/herdr-task/archive/<id>/work.patch`로 보관한 뒤 정리).

### 예외: task 밖에서 띄울 때

PM이 다른 모델을 지정했거나, 작업 공간이 필요 없는 일(조사·문서만)이거나, `task`가 동작하지 않을 때만:

```bash
hc run --bg --outlive-parent --name <이름> --cwd <폴더> --label herdr.space=<내 스페이스 ID> \
  -- claude --model <모델> --effort <effort> "$(cat <지시 파일>)"
```

- 내 터미널은 `$HC_TERMINAL_ID`, 내 스페이스 ID는 `hc get $HC_TERMINAL_ID --json`의 `labels."herdr.space"`. `herdr.space` 라벨이 없으면 앱에 탭이 보이지 않는다.
- 지시에는 위 '띄우기 1'의 내용과 공통 규칙, 작업 위치(코드를 바꾸면 `EnterWorktree`로 워크트리를 만들고 최신 main에 맞춤), 보고(`hc send <메인 터미널>`)를 직접 적는다. 끝난 뒤 닫기는 `hc keep <t> --off; hc kill <t>; hc rm <t>`와 워크트리·브랜치 정리.
