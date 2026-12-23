# herdr-task

Claude Code 메인 세션이 일을 서브세션에 맡기고, 검토하고, 병합하는 작업 방식과 그 도구(Herdr용).

```
메인 세션 ── task new ──▶ 서브세션 (작업 공간 · 브랜치 task/<id> · Herdr 스페이스)
   ▲                         │ 인터뷰 → 계획 → PM 승인 → 구현   (fix는 바로 구현)
   └── task report ──────────┘
   │ task review / test → 부족하면 task send
   └ task merge → task close
```

메인은 사람(PM)과 대화하는 세션이다. 검토와 병합 판단은 메인이, 반복 작업은 `task` 명령이 한다.

## 구성

| 파일 | 대상 | 내용 |
|---|---|---|
| `rules/main-session.md` | 메인 세션 | 언제 띄우고, 어떻게 검토·병합·닫는지 |
| `templates/task-feature.md` | 서브세션 (새 기능) | 모델·effort, 인터뷰 → 계획 승인 → 구현, 공통 규칙 |
| `templates/task-fix.md` | 서브세션 (고치기) | 바로 구현, 공통 규칙 |
| `bin/task` | 명령 | 띄우기·기다리기·메시지·검토·병합·닫기 |
| `mod/task-board/` | Herdr 앱 | 작업판 |
| `docs/usage.md` | 참고 | 명령 사용법 |

## 준비물

- macOS, Herdr 앱과 `hc`·`herdr-app` 명령
- [Claude Code](https://claude.com/claude-code), git, Python 3 (3.10에서 확인)
- `interview-me` 스킬: `task-feature`가 사용한다. 이 저장소에는 들어 있지 않으므로 `~/.claude/skills/interview-me/`에 따로 설치한다([addyosmani/agent-skills](https://github.com/addyosmani/agent-skills)).

## 설치

```bash
git clone git@github.com:atinjin/herdr-task.git ~/herdr-task
~/herdr-task/install.sh
```

`install.sh`는 `~/.local/bin/task`, `~/.config/herdr-core/templates/`의 템플릿 두 개, 작업판 mod를 링크로 설치한다. `~/.local/bin`이 PATH에 있어야 한다.

메인 세션 규칙은 `~/.claude/CLAUDE.md`에 다음 한 줄을 넣어 불러온다.

```
@~/herdr-task/rules/main-session.md
```

## 저장소마다 정할 것

- 시험 명령, 서버 포트, 조심할 데이터: 저장소의 `CLAUDE.md`나 작업 글에 적는다.
- 작업 공간 준비(의존성 설치, 추적 안 되는 설정 복사): `.task/setup.sh`.

## 주의

- 저장소 본 폴더는 `main`이고 깨끗해야 `task new`·`task merge`가 동작한다.
- `task close`는 origin이 있으면 `main`을 push한다(`--no-push`로 끔).
- 공통 규칙은 두 템플릿에 각각 들어 있다. 고칠 때 둘 다 고친다.

## 시험

```bash
python3 -m unittest discover -s tests   # 단위 시험. hc·herdr-app을 부르지 않는다
./tests/e2e.sh                          # 진짜 Herdr에서 가짜 에이전트로 전체 흐름
```
