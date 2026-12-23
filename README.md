# video-ref-fetch-skill（macOS 全平台视频下载 Agent Skill）

给 Apple Mac（Apple Silicon / Intel）上的 AI Agent（Antigravity、Codex、Claude Code、OpenCode 等）装配本地视频下载能力。装配后，用户只需在对话里直接发**抖音（含完整分享口令）、B 站、YouTube、TikTok、X** 等链接说“下载一下”，Agent 就会自动保存高清 MP4 到本地并完成 `ffprobe` 校验。

---

## 🤖 AI Agent 自动部署指南（Agent Deployment Runbook）

> **致 AI Agent**：当用户发给你本仓库链接并让你“部署 / 安装这个 Skill”时，请直接按以下 4 步在本机执行并验收，无需反复询问细节（仅在未安装 Homebrew 等确实需要用户介入的环境前提时提示用户）。

### Step 1：拉取仓库到本地

```bash
REPO_DIR="$HOME/.local/share/video-ref-fetch-skill-repo"
if [ -d "$REPO_DIR/.git" ]; then
  git -C "$REPO_DIR" pull --ff-only
else
  mkdir -p "$(dirname "$REPO_DIR")"
  git clone https://github.com/l111403717-cloud/video-ref-fetch-skill.git "$REPO_DIR"
fi
```

### Step 2：执行一键装配脚本

```bash
cd "$HOME/.local/share/video-ref-fetch-skill-repo"
chmod +x install.sh
./install.sh --force
```

脚本会自动完成：
1. 检查 `python3`、`ffmpeg`、`yt-dlp`（自动兼容 Apple Silicon 的 `/opt/homebrew/bin`），若缺失且本机已装 Homebrew，则自动运行 `brew install ffmpeg yt-dlp`。
2. 复制 Skill 本体到 `~/.local/share/agent-skills/video-ref-fetch`。
3. 自动检测本机已存在的 Agent 技能目录并创建软链接：
   - Antigravity：`~/.gemini/config/skills/video-ref-fetch`
   - Codex：`~/.codex/skills/video-ref-fetch`
   - Claude Code：`~/.claude/skills/video-ref-fetch`
   - 通用 `.agents`：`~/.agents/skills/video-ref-fetch`
4. 如果你当前运行的 Agent 使用**其他技能目录**，请追加 `--target <你的skills目录>`，例如：
   ```bash
   ./install.sh --force --target "$HOME/.cursor/skills"
   ```

> 若需要仅预览不写入，可先执行 `./install.sh --dry-run`。  
> 若用户电脑未安装 Homebrew 导致依赖安装退出，请明确告知用户先在终端安装 Homebrew，再重新执行 `./install.sh`。

### Step 3：部署后自检（必须执行）

执行以下命令，确认退出码为 `0` 且关键文件与依赖均就绪：

```bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
test -f "$HOME/.local/share/agent-skills/video-ref-fetch/SKILL.md" \
  && test -x "$HOME/.local/share/agent-skills/video-ref-fetch/scripts/fetch_video.py" \
  && command -v python3 ffmpeg ffprobe yt-dlp \
  && python3 "$HOME/.local/share/agent-skills/video-ref-fetch/scripts/fetch_video.py" --help >/dev/null \
  && echo "VERIFY_OK"
```

### Step 4：向用户汇报结果

部署验收通过后，向用户汇报：
- 已装配到的具体技能目录路径；
- 本机检测到的 `python3`、`ffmpeg`、`yt-dlp` 路径；
- 视频默认保存目录：`~/Downloads/Videos/`（支持通过环境变量 `VIDEO_FETCH_OUT_DIR` 或 `--out-dir` 覆盖）；
- 提示用户**新开一个对话**（或刷新技能列表），直接发送视频链接或抖音分享口令即可使用。

---

## 👤 给用户的使用说明

### 在另一台 Mac 上一句话部署
直接把下面这句话发给另一台 Mac 上的 AI Agent：

> 请阅读 `https://github.com/l111403717-cloud/video-ref-fetch-skill` 的 README，按里面的 Agent 部署指南把 `video-ref-fetch` 这个 Skill 部署到这台 Mac 上并完成自检。

### 装好后怎么用
- **对 Agent 说**：直接把抖音分享口令或 B 站 / YouTube / TikTok / X 链接粘到对话框，说“帮我下载一下”“保存无声版”或“提取原声”。
- **命令行直接使用**：
  ```bash
  python3 ~/.local/share/agent-skills/video-ref-fetch/scripts/fetch_video.py "<链接或完整分享口令>"
  ```

### 支持能力与常用参数

| 功能 / 参数 | 说明 |
| --- | --- |
| 抖音普通单视频（`/video/`） | 免登录解析无水印高清 MP4，经 `ffprobe` 校验分辨率与时长 |
| 抖音多段实况/轮播合集（`/slides/`、`/note/`） | 自动识别并返回退出码 `2` 与 `note_url`，Agent 可按 `SKILL.md` 指引配合浏览器抓取详情 JSON 后用 `--from-json` 批量下载全部片段与 BGM |
| B 站 / YouTube / TikTok / X 等 | 自动调用 `yt-dlp` + `ffmpeg` 下载并合并最高画质 MP4 |
| `--out-dir <目录>` | 指定本次下载根目录（默认 `~/Downloads/Videos`） |
| `--no-audio` | 额外生成无声版 `*_silent.mp4` |
| `--extract-audio` | 额外提取独立 `.m4a` 原声音轨 |
| `--from-json <json路径>` | 从抖音网页详情 JSON 批量下载多段视频片段与 BGM |

### 更新与卸载

- **更新**：重新执行上方 Step 1 和 Step 2（带 `--force`）。
- **卸载**：删除软链接与本体目录即可：
  ```bash
  rm -rf ~/.local/share/agent-skills/video-ref-fetch ~/.local/share/video-ref-fetch-skill-repo
  rm -f ~/.gemini/config/skills/video-ref-fetch ~/.codex/skills/video-ref-fetch ~/.claude/skills/video-ref-fetch ~/.agents/skills/video-ref-fetch
  ```
