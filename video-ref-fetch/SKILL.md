---
name: video-ref-fetch
description: 统一获取抖音、B 站、YouTube、TikTok、X 等视频到本地高清 MP4（保留完整原声，可选无声版或独立音轨）。当用户发来视频链接或完整分享口令，说“下载一下”“弄下来”“保存原片”“高清下载”“去水印”“提取原声”时触发。
---

# video-ref-fetch：macOS 全平台本地视频下载

当用户发来抖音（`v.douyin.com` / `douyin.com` / `iesdouyin.com`）、B 站（`bilibili.com` / `b23.tv`）、YouTube、TikTok、X 等视频链接或完整分享文案时，**直接在本机运行本 Skill 目录下的 `scripts/fetch_video.py`**，不要对抖音裸跑 `yt-dlp`：

```bash
python3 <本Skill目录>/scripts/fetch_video.py "<链接或完整分享文本>"
```

## 常用参数

- 默认保存到 `~/Downloads/Videos/<平台_作品ID>/`（可通过环境变量 `VIDEO_FETCH_OUT_DIR` 或 `--out-dir` 修改）。
- `--out-dir <目录>`：指定保存根目录。
- `--no-audio`：额外导出无声版 `*_silent.mp4`（适合动作/画面参考）。
- `--extract-audio`：额外提取独立 `.m4a` 音轨。
- `--from-json <json路径>`：从抖音网页提取的详情 JSON 批量下载多段实况/视频合集与 BGM。

## 平台策略与抖音实况合集（slides）兜底

1. **抖音普通单视频（`/video/`）**：脚本自动展开短链并请求无水印高清源，经 `ffprobe` 校验后输出 JSON。
2. **抖音多段实况/轮播合集（`/slides/` 或 `/note/`）**：
   - 脚本若返回退出码 `2` 且 JSON 包含 `"needs_browser_ssr": true` 与 `"note_url"`：
   - 用本机浏览器工具打开该 `note_url`，从页面 `<script>` 的 `self.__pace_f.push(...)` 中提取包含 `"images"` 与该作品 ID 的详情 JSON 保存到临时文件；
   - 再运行 `python3 <本Skill目录>/scripts/fetch_video.py --from-json <临时json> --out-dir <输出目录>` 即可一键下载全部无水印视频片段与背景音乐并自动 `ffprobe` 校验。
3. **B 站 / YouTube / TikTok / X 等**：脚本自动寻找本机 `yt-dlp` 与 `ffmpeg`（已兼容 Apple Silicon `/opt/homebrew/bin`）下载合并最高画质 MP4。

## 验收与汇报

- 不要只凭退出码判断成功，需核对返回 JSON 中的 `"ok": true`、文件路径、分辨率和时长。
- 向用户汇报保存路径、分辨率、时长和是否含原声；若为多段合集，列出全部片段与 BGM 路径。
