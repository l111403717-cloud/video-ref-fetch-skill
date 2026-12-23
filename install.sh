#!/usr/bin/env bash
set -euo pipefail

# One-click installer for video-ref-fetch skill on Apple Silicon / Intel macOS.
# Usage:
#   ./install.sh                  # Install dependencies (via Homebrew) and link skill to detected agents
#   ./install.sh --dry-run        # Preview actions without modifying the system
#   ./install.sh --skip-brew      # Skip Homebrew dependency check/install
#   ./install.sh --force          # Replace existing video-ref-fetch skill link/folder
#   ./install.sh --target <dir>   # Also install into an extra skills directory

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_SKILL="$SCRIPT_DIR/video-ref-fetch"
CANONICAL_DIR="$HOME/.local/share/agent-skills/video-ref-fetch"

DRY_RUN=0
SKIP_BREW=0
FORCE=0
EXTRA_TARGETS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --skip-brew)
      SKIP_BREW=1
      shift
      ;;
    --force)
      FORCE=1
      shift
      ;;
    --target)
      [[ $# -ge 2 ]] || { echo "Error: --target requires a directory path" >&2; exit 2; }
      EXTRA_TARGETS+=("$2")
      shift 2
      ;;
    -h|--help)
      sed -n '4,10p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

echo "==> 1. 检查运行依赖 (python3 / ffmpeg / yt-dlp)"
if ! command -v python3 >/dev/null 2>&1; then
  echo "错误：未找到 python3，请先运行 xcode-select --install 或 brew install python" >&2
  exit 1
fi

MISSING_PKGS=()
command -v ffmpeg  >/dev/null 2>&1 || MISSING_PKGS+=("ffmpeg")
command -v yt-dlp  >/dev/null 2>&1 || MISSING_PKGS+=("yt-dlp")

if [[ ${#MISSING_PKGS[@]} -gt 0 ]]; then
  if [[ "$SKIP_BREW" -eq 1 ]]; then
    echo "警告：缺少依赖 ${MISSING_PKGS[*]}（已指定 --skip-brew 跳过安装）"
  elif command -v brew >/dev/null 2>&1; then
    echo "通过 Homebrew 安装缺少的依赖: ${MISSING_PKGS[*]}"
    run_cmd brew install "${MISSING_PKGS[@]}"
  else
    echo "提示：缺少 ${MISSING_PKGS[*]}，且未检测到 Homebrew。"
    echo "请先安装 Homebrew：/bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
    echo "然后再执行：brew install ${MISSING_PKGS[*]}"
    exit 1
  fi
else
  echo "依赖已就绪: python3=$(command -v python3), ffmpeg=$(command -v ffmpeg), yt-dlp=$(command -v yt-dlp)"
fi

echo "==> 2. 复制 Skill 到本机标准目录: $CANONICAL_DIR"
run_cmd mkdir -p "$(dirname "$CANONICAL_DIR")"
if [[ -e "$CANONICAL_DIR" ]]; then
  if [[ "$FORCE" -eq 1 ]]; then
    run_cmd rm -rf "$CANONICAL_DIR"
  else
    echo "提示：$CANONICAL_DIR 已存在（如需覆盖更新请加 --force），跳过复制本体。"
  fi
fi
if [[ ! -e "$CANONICAL_DIR" || "$FORCE" -eq 1 ]]; then
  run_cmd cp -R "$SRC_SKILL" "$CANONICAL_DIR"
  run_cmd chmod +x "$CANONICAL_DIR/scripts/fetch_video.py"
fi

echo "==> 3. 检测本机 AI Agent 技能目录并创建软链接"
TARGETS=()
[[ -d "$HOME/.gemini" ]] && TARGETS+=("$HOME/.gemini/config/skills")
[[ -d "$HOME/.codex"  ]] && TARGETS+=("$HOME/.codex/skills")
[[ -d "$HOME/.claude" ]] && TARGETS+=("$HOME/.claude/skills")
[[ -d "$HOME/.agents" ]] && TARGETS+=("$HOME/.agents/skills")
if [[ ${#EXTRA_TARGETS[@]} -gt 0 ]]; then
  TARGETS+=("${EXTRA_TARGETS[@]}")
fi

if [[ ${#TARGETS[@]} -eq 0 ]]; then
  echo "未自动检测到 ~/.gemini / ~/.codex / ~/.claude / ~/.agents，默认装配到 ~/.gemini/config/skills 和 ~/.codex/skills"
  TARGETS+=("$HOME/.gemini/config/skills" "$HOME/.codex/skills")
fi

for dir in "${TARGETS[@]}"; do
  dest="$dir/video-ref-fetch"
  run_cmd mkdir -p "$dir"
  if [[ -L "$dest" || -e "$dest" ]]; then
    if [[ "$FORCE" -eq 1 ]]; then
      run_cmd rm -rf "$dest"
      run_cmd ln -s "$CANONICAL_DIR" "$dest"
      echo "  已更新链接: ${dest} -> ${CANONICAL_DIR}"
    else
      echo "  已存在跳过: ${dest}（加 --force 可覆盖）"
    fi
  else
    run_cmd ln -s "$CANONICAL_DIR" "$dest"
    echo "  已装配: ${dest} -> ${CANONICAL_DIR}"
  fi
done

echo ""
echo "✅ 装配完成！"
echo "默认下载目录：~/Downloads/Videos（可通过环境变量 VIDEO_FETCH_OUT_DIR 自定义）"
echo "自检命令：python3 \"$CANONICAL_DIR/scripts/fetch_video.py\" --help"
echo "之后重启或新开对话，直接给 Agent 发抖音 / B 站 / YouTube / X 链接说“下载一下”即可。"
