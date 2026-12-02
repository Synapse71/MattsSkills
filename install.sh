#!/usr/bin/env bash
# 把本仓库的 skill 软链到各 agent 的 skills 目录
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="blender-three-game-assets"
SKILL="$ROOT/$NAME"

[[ -d "$SKILL" ]] || { echo "找不到 $SKILL" >&2; exit 1; }

link() {
  local dest_dir="$1"
  mkdir -p "$dest_dir"
  ln -sfn "$SKILL" "$dest_dir/$NAME"
  echo "linked  $dest_dir/$NAME"
}

link "$HOME/.claude/skills"          # Claude Code
link "$HOME/.agents/skills"          # Codex / Antigravity

# Hermes（可选）
if [[ -d "$HOME/.hermes/skills" ]]; then
  link "$HOME/.hermes/skills/creative"
fi

echo
echo "next: python3 \"$SKILL/scripts/doctor.py\""
