#!/bin/bash
# 처음부터 끝까지 시험(손으로 돌린다, unittest 아님). 진짜 Herdr·hc에서 가짜 에이전트(비용 없음)로 돈다.
#   ./tests/e2e.sh            전체 실행(끝나면 뒷정리)
#   ./tests/e2e.sh cleanup    남은 것만 정리
# 만드는 것: 임시 저장소·임시 템플릿 task-fake·터미널 fake-main·스페이스 e2e-repo. 모두 끝에 지운다.
# 다른 터미널·스페이스는 건드리지 않는다(이름·주소를 이 시험이 만든 것으로만 한정).
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TASK="$ROOT/bin/task"
E2E="${E2E_DIR:-$HOME/.cache/herdr-task-e2e}"
REPO="$E2E/repo"
TPL="$HOME/.config/herdr-core/templates/task-fake.md"
SHOTS="${SHOT_DIR:-$E2E/shots}"
PASS=0; FAIL=0
ok()   { PASS=$((PASS+1)); echo "PASS  $*"; }
bad()  { FAIL=$((FAIL+1)); echo "FAIL  $*"; }
check(){ local msg="$1"; shift; if "$@" >/dev/null 2>&1; then ok "$msg"; else bad "$msg"; fi; }
space_ids() { # 이름이 $1인 스페이스 id들
  herdr-app ls | python3 -c 'import json,sys;[print(s["id"]) for s in json.load(sys.stdin)["spaces"] if s["name"]==sys.argv[1]]' "$1"
}
has_space() { [ -n "$(space_ids "$1")" ]; }
poll() { # poll <초> <명령...> : 명령이 성공할 때까지
  local n=$1; shift; for _ in $(seq "$n"); do "$@" >/dev/null 2>&1 && return 0; sleep 1; done; return 1
}
launch_new() { # launch_new <런처 터미널 이름> <slug> <제목> : 런처 터미널이 주인·부모가 되어 task new를 부르고 cat으로 남는다
  hc run --bg --no-parent --name "$1" --cwd "$REPO" -- bash -c \
    'TASK_TEMPLATE_FIX=task-fake "$0" new fix "$1" --title "$2" --file "$3" --repo "$4"; exec cat' \
    "$TASK" "$2" "$3" "$E2E/job.md" "$REPO" >/dev/null
}
state_id_for() { # 이 시험 저장소의 작업 중 slug가 $1인 것의 id
  python3 - "$REPO" "$1" <<'PY'
import json,glob,os,sys
for p in glob.glob(os.path.expanduser("~/.local/state/herdr-task/*.json")):
    s=json.load(open(p))
    if s["repo"]==sys.argv[1] and s["id"].endswith("-"+sys.argv[2]): print(s["id"])
PY
}
cleanup() {
  for n in fake-main-a fake-main-b; do hc kill $n >/dev/null 2>&1; hc rm $n >/dev/null 2>&1; done
  for id in $(cat "$E2E/ids" 2>/dev/null); do
    hc kill "$id" >/dev/null 2>&1; hc rm "$id" >/dev/null 2>&1
  done
  for sid in $(space_ids e2e-repo) $(for t in "e2e 가짜 작업" "e2e 두번째"; do space_ids "$t"; done); do
    herdr-app do space.close --id "$sid" --confirmed true >/dev/null 2>&1
  done
  if [ -d "$E2E/repo" ]; then
    git -C "$E2E/repo" worktree list --porcelain 2>/dev/null | sed -n 's/^worktree //p' | grep -v "^$E2E/repo$" | while read -r w; do git -C "$E2E/repo" worktree remove --force "$w" >/dev/null 2>&1; done
  fi
  for id in $(cat "$E2E/ids" 2>/dev/null); do rm -rf "$HOME/.local/state/herdr-task/archive/$id" "$HOME/.local/state/herdr-task/$id.json"; done
  python3 - "$REPO" <<'PY'
import json,glob,os,sys,shutil
for p in glob.glob(os.path.expanduser("~/.local/state/herdr-task/*.json")):
    if json.load(open(p))["repo"]==sys.argv[1]: os.remove(p)
PY
  rm -f "$TPL"
  rm -rf "$E2E/repo" "$E2E/fake-agent.sh" "$E2E/job.md" "$E2E/msg.txt"
}
if [ "${1:-}" = "cleanup" ]; then cleanup; exit 0; fi
trap cleanup EXIT

mkdir -p "$E2E" "$SHOTS"; : > "$E2E/ids"
E2E="$(cd "$E2E" && pwd -P)"
REPO="$E2E/repo"
git init -q -b main "$REPO" && git -C "$REPO" config user.name e2e && git -C "$REPO" config user.email e2e@example.com
printf 'one\ntwo\nthree\n' > "$REPO/a.txt"; git -C "$REPO" add -A && git -C "$REPO" commit -qm init
echo "작업 글: a.txt를 고치고 보고서를 남겨라." > "$E2E/job.md"

# 가짜 에이전트: OSC 7501 상태를 내고, 첫 메시지에서 id를 읽어 파일을 고치고 보고한 뒤 대기한다.
cat > "$E2E/fake-agent.sh" <<'AGENT'
#!/bin/bash
printf '\033]7501;state=idle\007'
id=""
while IFS= read -r line; do
  case "$line" in *"작업 id: "*) id="${line##*작업 id: }"; id="${id//[$'\r ']/}"; break;; esac
done
printf '\033]7501;state=working\007'
sleep "${FAKE_SECONDS:-3}"
echo "changed by fake $id" >> a.txt
mkdir -p .task
echo "# 가짜 보고서 $id" > .task/report.md
printf '#!/bin/bash\necho "rerun ok port=$TASK_PORT"\nexit 0\n' > .task/rerun.sh
"$HOME/.local/bin/task" report "$id" "가짜 완료"
printf '\033]7501;state=idle\007'
exec cat
AGENT
printf -- '---\nname: task-fake\ndescription: e2e 가짜 에이전트\ncommand: bash %s/fake-agent.sh\n---\n[가짜 템플릿 본문]\n' "$E2E" > "$TPL"
check "가짜 템플릿이 보인다" bash -c "hc templates --json | grep -q task-fake"

BEFORE_HC="$(hc ls --json | python3 -c 'import json,sys;print(sorted(t["address"] for t in json.load(sys.stdin)["terminals"]))')"
BEFORE_SP="$(herdr-app ls | python3 -c 'import json,sys;print(sorted(s["name"] for s in json.load(sys.stdin)["spaces"]))')"

# 저장소 스페이스(사이드바에서 작업 스페이스가 이 아래에 들여 보이는지 보기 위해)
herdr-app do space.new --name e2e-repo --folder "$REPO" --focus false >/dev/null
launch_new fake-main-a fake 'e2e 가짜 작업'
MAIN="$(poll 30 hc get fake-main-a --json >/dev/null; hc get fake-main-a --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["address"])')"
echo "fake-main-a = $MAIN"

# ── 1) task new (fake-main-a 안에서: 주인·부모가 fake-main-a)
poll 60 bash -c "hc read fake-main-a --lines 60 | grep -q '스페이스 sp'" && ok "task new 완료 출력" || bad "task new 출력 없음"
ID="$(state_id_for fake)"
echo "$ID" >> "$E2E/ids"; echo "id = $ID"
[ -n "$ID" ] || { bad "상태 파일이 없다"; exit 1; }
WT="$REPO/.claude/worktrees/task-$ID"
check "작업 공간이 있다" test -d "$WT"
check "브랜치 task/$ID" git -C "$WT" rev-parse --verify task/$ID
check "스페이스 'e2e 가짜 작업'이 보인다" has_space "e2e 가짜 작업"
SUB="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["terminal"])' "$HOME/.local/state/herdr-task/$ID.json")"
check "서브세션 부모 = fake-main-a" bash -c "[ \"\$(hc get $SUB --json | python3 -c 'import json,sys;print(json.load(sys.stdin)[\"parent\"])')\" = '$MAIN' ]"
check "라벨 task.id" bash -c "hc get $SUB --json | grep -q '\"task.id\": *\"$ID\"'"
herdr-app shot "$SHOTS/01-after-new.png" >/dev/null

# ── 2) 가짜 에이전트가 일하고 넘김 → fake-main에 도착
poll 40 bash -c "hc read fake-main-a --lines 200 | grep -q '넘김: 가짜 완료'" && ok "fake-main-a에 넘김 메시지 도착" || bad "넘김 메시지 못 받음"
check "상태 파일 단계 = 검토 대기" bash -c "grep -q '\"stage\": \"검토 대기\"' $HOME/.local/state/herdr-task/$ID.json"
check "보고서 파일" test -f "$WT/.task/report.md"

# ── 3) 작업판(줄이 생겼는지) — 스크린샷
herdr-app do mod.open --name task-board >/dev/null; sleep 3
herdr-app shot "$SHOTS/02-board.png" >/dev/null
herdr-app do overlay.close >/dev/null

# ── 4) review → test → merge → close
check "task ls --json에 작업" bash -c "$TASK ls --json | grep -q '$ID'"
check "task review" bash -c "$TASK review $ID | grep -q '가짜 보고서'"
check "task test (rerun.sh)" bash -c "$TASK test $ID | grep -q 'rerun ok'"
echo "가짜 작업 병합" > "$E2E/msg.txt"
check "task merge" $TASK merge "$ID" --message "$E2E/msg.txt"
check "main에 a.txt 변경이 들어옴" bash -c "git -C '$REPO' show main:a.txt | grep -q 'changed by fake $ID'"
check ".task/report.md는 커밋에 없음" bash -c "! git -C '$REPO' ls-tree -r --name-only main | grep -q '^.task/'"
check "task close --no-push" $TASK close "$ID" --no-push
check "작업 공간이 사라짐" bash -c "! test -d '$WT'"
check "브랜치가 사라짐" bash -c "[ -z \"\$(git -C '$REPO' branch --list task/$ID)\" ]"
poll 10 bash -c "! python3 -c 'import json,subprocess,sys; sys.exit(0 if any(s[\"name\"]==\"e2e 가짜 작업\" for s in json.loads(subprocess.check_output([\"herdr-app\",\"ls\"]))[\"spaces\"]) else 1)'" && ok "스페이스가 사라짐" || bad "스페이스가 사라짐"
check "서브세션이 사라짐" bash -c "! hc ls --json | grep -q '\"address\":\"$SUB\"'"
check "상태가 보관됨" test -f "$HOME/.local/state/herdr-task/archive/$ID/$ID.json"
check "보고서가 보관됨" test -f "$HOME/.local/state/herdr-task/archive/$ID/report.md"

# ── 5) 살아남기: 새 작업 → 메인(fake-main) 죽임 → 서브세션 살아 있음 → adopt → 서브세션 죽임 → 중단됨
launch_new fake-main-b second 'e2e 두번째'
poll 60 bash -c "hc read fake-main-b --lines 60 | grep -q '스페이스 sp'" || bad "두 번째 task new 출력 없음"
ID2="$(state_id_for second)"
echo "$ID2" >> "$E2E/ids"; echo "id2 = $ID2"
[ -n "$ID2" ] || { bad "두 번째 작업 상태 파일 없음"; hc read fake-main-b --lines 40; exit 1; }
SUB2="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["terminal"])' "$HOME/.local/state/herdr-task/$ID2.json")"
hc kill fake-main-b >/dev/null 2>&1; hc rm fake-main-b >/dev/null 2>&1
check "메인(fake-main-b)을 죽여도 서브세션이 live" bash -c "[ \"\$(hc get $SUB2 --json | python3 -c 'import json,sys;print(json.load(sys.stdin)[\"state\"])')\" = live ]"
check "task adopt (이 터미널이 새 주인)" bash -c "$TASK adopt $ID2 && grep -q '\"owner\": \"$HC_TERMINAL_ID\"' $HOME/.local/state/herdr-task/$ID2.json"
hc kill "$SUB2" >/dev/null 2>&1
check "서브세션을 죽이면 task ls가 중단됨" bash -c "$TASK ls --json | grep -q '중단됨'"
herdr-app shot "$SHOTS/03-stopped.png" >/dev/null
check "task close --abandon" $TASK close "$ID2" --abandon
check "abandon 보관 patch" test -f "$HOME/.local/state/herdr-task/archive/$ID2/work.patch"

echo "-- 결과: PASS $PASS / FAIL $FAIL"
cleanup; trap - EXIT
AFTER_HC="$(hc ls --json | python3 -c 'import json,sys;print(sorted(t["address"] for t in json.load(sys.stdin)["terminals"]))')"
AFTER_SP="$(herdr-app ls | python3 -c 'import json,sys;print(sorted(s["name"] for s in json.load(sys.stdin)["spaces"]))')"
[ "$BEFORE_HC" = "$AFTER_HC" ] && echo "PASS  hc ls 시험 전후 같음" || { echo "FAIL  hc ls 다름: $BEFORE_HC → $AFTER_HC"; FAIL=$((FAIL+1)); }
[ "$BEFORE_SP" = "$AFTER_SP" ] && echo "PASS  스페이스 시험 전후 같음" || { echo "FAIL  스페이스 다름: $BEFORE_SP → $AFTER_SP"; FAIL=$((FAIL+1)); }
[ "$FAIL" -eq 0 ]
