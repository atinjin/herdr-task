#!/bin/bash
# 링크로 설치한다. 다시 실행해도 안전하다.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$HOME/.local/bin" "$HOME/.config/herdr-core/templates" "$HOME/.local/state/herdr-task"
ln -sfn "$ROOT/bin/task" "$HOME/.local/bin/task"
ln -sfn "$ROOT/templates/task-feature.md" "$HOME/.config/herdr-core/templates/task-feature.md"
ln -sfn "$ROOT/templates/task-fix.md" "$HOME/.config/herdr-core/templates/task-fix.md"
echo "설치됨: ~/.local/bin/task, task-feature, task-fix 템플릿"
mkdir -p "$HOME/.config/herdr-app/mods"
ln -sfn "$ROOT/mod/task-board" "$HOME/.config/herdr-app/mods/task-board"
echo "설치됨: 작업판 mod (~/.config/herdr-app/mods/task-board)"
