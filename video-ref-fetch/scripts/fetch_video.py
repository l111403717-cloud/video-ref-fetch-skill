#!/usr/bin/env python3
"""Portable macOS reference video downloader (Douyin / Bilibili / YouTube / TikTok / X).

Pure Python 3 standard library. Relies on system `curl`, `ffmpeg`, `ffprobe`,
and `yt-dlp` (for non-Douyin platforms). Automatically resolves Apple Silicon
Homebrew paths (/opt/homebrew/bin) even in non-interactive agent shells.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
)
PC_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

EXTRA_BIN_DIRS = (
    "/opt/homebrew/bin",
    "/usr/local/bin",
    str(Path.home() / ".local" / "bin"),
)


def default_out_dir() -> Path:
    env_dir = os.environ.get("VIDEO_FETCH_OUT_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser()
    return Path.home() / "Downloads" / "Videos"


def find_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for directory in EXTRA_BIN_DIRS:
        candidate = Path(directory) / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise RuntimeError(
        f"未找到 `{name}`。请先在终端运行 `brew install ffmpeg yt-dlp` 完成安装。"
    )


def build_exec_env() -> dict[str, str]:
    env = os.environ.copy()
    current_path = env.get("PATH", "")
    parts = [p for p in current_path.split(":") if p]
    for directory in EXTRA_BIN_DIRS:
        if directory not in parts:
            parts.insert(0, directory)
    env["PATH"] = ":".join(parts)
    return env


def extract_url(raw: str) -> str:
    m = re.search(r"https?://[^\s\"'<>]+", raw.strip())
    if not m:
        raise ValueError(f"未在输入中找到有效链接: {raw[:120]}")
    return m.group(0).rstrip(".,;!?，。；！？")


def http_get_text(url: str, ua: str = MOBILE_UA, referer: str | None = None) -> tuple[str, str]:
    headers = {"User-Agent": ua}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.geturl(), resp.read().decode("utf-8", errors="replace")


def download_file(
    url: str,
    dest: Path,
    ua: str = MOBILE_UA,
    referer: str | None = None,
) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["curl", "-sL", "-A", ua]
    if referer:
        cmd.extend(["-H", f"Referer: {referer}"])
    cmd.extend([url, "-o", str(dest)])
    subprocess.run(cmd, check=True, timeout=180)
    return dest.stat().st_size if dest.exists() else 0


def ffprobe_media(path: Path) -> dict:
    ffprobe_bin = find_bin("ffprobe")
    try:
        out = subprocess.check_output(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration,size,bit_rate",
                "-show_entries",
                "stream=codec_type,codec_name,width,height,r_frame_rate",
                "-of",
                "json",
                str(path),
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        data = json.loads(out)
    except Exception:
        return {
            "valid": False,
            "width": 0,
            "height": 0,
            "video_codec": "",
            "audio_codec": "",
            "has_audio": False,
            "duration": 0.0,
            "size_bytes": path.stat().st_size if path.exists() else 0,
        }

    streams = data.get("streams", [])
    fmt = data.get("format", {})
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    return {
        "valid": bool(v_stream or a_stream),
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "video_codec": str(v_stream.get("codec_name") or ""),
        "audio_codec": str(a_stream.get("codec_name") or "") if a_stream else "",
        "has_audio": a_stream is not None,
        "duration": round(float(fmt.get("duration") or 0), 3),
        "size_bytes": int(fmt.get("size") or (path.stat().st_size if path.exists() else 0)),
    }


def parse_douyin_id(final_url: str, raw_url: str) -> tuple[str, bool]:
    patterns = (
        (r"/video/(\d{15,25})", False),
        (r"/slides/(\d{15,25})", True),
        (r"/note/(\d{15,25})", True),
        (r"[?&]modal_id=(\d{15,25})", False),
    )
    for text in (final_url, raw_url):
        for pat, is_slides in patterns:
            m = re.search(pat, text)
            if m:
                return m.group(1), is_slides or ("is_slides=1" in text)
    raise RuntimeError(f"无法从抖音链接解析作品 ID: {final_url}")


def download_douyin_from_detail_json(detail_json_path: Path, out_root: Path) -> dict:
    """Download single video or multi-clip slides from a Douyin detail/SSR JSON file."""
    raw = json.loads(detail_json_path.read_text(encoding="utf-8"))
    detail = raw.get("aweme", {}).get("detail", raw)
    aweme_id = str(detail.get("awemeId") or detail.get("aweme_id") or raw.get("awemeId") or "douyin_item")
    title = str(detail.get("desc") or "").strip()
    author_obj = detail.get("authorInfo") or detail.get("author") or {}
    author = str(author_obj.get("nickname") or "").strip()

    work_dir = out_root / f"douyin_{aweme_id}"
    work_dir.mkdir(parents=True, exist_ok=True)

    images = detail.get("images") or []
    clips: list[dict] = []
    for idx, im in enumerate(images, 1):
        vid = im.get("video") or {}
        if not vid:
            continue
        dest = work_dir / f"clip_{idx:02d}.mp4"
        uri = str(vid.get("uri") or "")
        best_probe = None

        if uri:
            tmp_1080 = work_dir / f".tmp_clip_{idx:02d}_1080p.mp4"
            sz = download_file(
                f"https://aweme.snssdk.com/aweme/v1/play/?video_id={uri}&ratio=1080p&line=0",
                tmp_1080,
                ua=MOBILE_UA,
                referer="https://www.iesdouyin.com/",
            )
            info = ffprobe_media(tmp_1080) if sz > 50_000 else {"valid": False}
            if info.get("valid") and info["width"] > 0 and info["duration"] > 0:
                tmp_1080.replace(dest)
                best_probe = info
            else:
                tmp_1080.unlink(missing_ok=True)

        if not best_probe:
            play_addrs = vid.get("playAddr") or []
            if isinstance(play_addrs, dict):
                urls = play_addrs.get("url_list") or []
            else:
                urls = [x.get("src") for x in play_addrs if isinstance(x, dict) and x.get("src")]
            for u in urls:
                tmp_cdn = work_dir / f".tmp_clip_{idx:02d}_cdn.mp4"
                sz = download_file(u, tmp_cdn, ua=PC_UA, referer="https://www.douyin.com/")
                info = ffprobe_media(tmp_cdn) if sz > 50_000 else {"valid": False}
                if info.get("valid") and info["width"] > 0 and info["duration"] > 0:
                    tmp_cdn.replace(dest)
                    best_probe = info
                    break
                tmp_cdn.unlink(missing_ok=True)

        if best_probe:
            clips.append({"clip": idx, "video_path": str(dest), **best_probe})

    bgm_result = None
    music = detail.get("music") or {}
    play_url = music.get("playUrl") or music.get("play_url") or {}
    music_urls = play_url.get("urlList") or play_url.get("url_list") or []
    for mu in music_urls:
        tmp_bgm = work_dir / ".tmp_bgm"
        sz = download_file(mu, tmp_bgm, ua=PC_UA, referer="https://www.douyin.com/")
        info = ffprobe_media(tmp_bgm) if sz > 10_000 else {"valid": False}
        if info.get("valid") and info["has_audio"]:
            ext = ".m4a" if info["audio_codec"] == "aac" else ".mp3"
            bgm_dest = work_dir / f"bgm{ext}"
            tmp_bgm.replace(bgm_dest)
            bgm_result = {
                "audio_path": str(bgm_dest),
                "title": str(music.get("title") or "").strip(),
                **info,
            }
            break
        tmp_bgm.unlink(missing_ok=True)

    if not clips:
        raise RuntimeError(f"JSON 中未找到可下载的视频片段: {detail_json_path}")

    return {
        "platform": "douyin",
        "type": "slides" if len(clips) > 1 or images else "video",
        "id": aweme_id,
        "title": title,
        "author": author,
        "output_dir": str(work_dir),
        "video_path": clips[0]["video_path"],
        "clips": clips,
        "bgm": bgm_result,
    }


def fetch_douyin(url: str, out_root: Path) -> dict:
    final_url, _ = http_get_text(url)
    aweme_id, is_slides_url = parse_douyin_id(final_url, url)
    work_dir = out_root / f"douyin_{aweme_id}"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = work_dir / f"{aweme_id}_1080p.mp4"

    _, share_html = http_get_text(f"https://www.iesdouyin.com/share/video/{aweme_id}/")
    m_router = re.search(r"window\._ROUTER_DATA\s*=\s*(\{[\s\S]*?\})</script>", share_html)
    title = ""
    author = ""
    is_slides_item = is_slides_url
    images_count = 0
    candidates: list[str] = []

    if m_router:
        router_data = json.loads(m_router.group(1))
        page_data = router_data.get("loaderData", {}).get("video_(id)/page", {})
        items = page_data.get("videoInfoRes", {}).get("item_list", [])
        if items:
            item = items[0]
            title = str(item.get("desc") or "").strip()
            author = str((item.get("author") or {}).get("nickname") or "").strip()
            images = item.get("images") or []
            images_count = len(images)
            if images_count > 0 or item.get("aweme_type") in (2, 68):
                is_slides_item = True

            if not is_slides_item:
                pa = (item.get("video") or {}).get("play_addr") or {}
                uri = str(pa.get("uri") or "")
                if uri and not uri.startswith("http"):
                    candidates.append(f"https://aweme.snssdk.com/aweme/v1/play/?video_id={uri}&ratio=1080p&line=0")
                    candidates.append(f"https://aweme.snssdk.com/aweme/v1/play/?video_id={uri}&ratio=720p&line=0")
                for u in pa.get("url_list") or []:
                    if isinstance(u, str):
                        candidates.append(u.replace("/playwm/", "/play/"))

    if is_slides_item:
        return {
            "ok": False,
            "needs_browser_ssr": True,
            "platform": "douyin",
            "type": "slides",
            "id": aweme_id,
            "title": title,
            "author": author,
            "images_count": images_count,
            "note_url": f"https://www.douyin.com/note/{aweme_id}",
            "error": (
                "该链接为抖音图文/多段实况合集（slides），免登录分享接口不返回分段视频直链。"
                "请用浏览器打开 note_url，从页面 self.__pace_f 脚本提取该作品 JSON 后，"
                "运行 `--from-json <json路径>` 批量下载全部视频片段与背景音乐。"
            ),
        }

    downloaded = False
    for cand in dict.fromkeys(candidates):
        size = download_file(cand, out_mp4)
        if size > 100_000:
            probe = ffprobe_media(out_mp4)
            if probe["valid"] and probe["width"] > 0 and probe["duration"] > 0:
                downloaded = True
                break
        out_mp4.unlink(missing_ok=True)

    if not downloaded:
        raise RuntimeError(
            f"抖音免登录接口下载失败（ID: {aweme_id}）。"
            f"可尝试在浏览器中打开 https://www.douyin.com/video/{aweme_id} 提取详情 JSON 后使用 `--from-json`。"
        )

    probe = ffprobe_media(out_mp4)
    return {
        "ok": True,
        "platform": "douyin",
        "type": "video",
        "id": aweme_id,
        "title": title,
        "author": author,
        "output_dir": str(work_dir),
        "video_path": str(out_mp4),
        **probe,
    }


def fetch_via_ytdlp(url: str, out_root: Path) -> dict:
    yt_dlp = find_bin("yt-dlp")
    ffmpeg_bin = find_bin("ffmpeg")
    env = build_exec_env()

    lower = url.lower()
    if "b23.tv" in lower:
        final_url, _ = http_get_text(url, ua="Mozilla/5.0")
    else:
        final_url = url

    platform = "bilibili" if ("bilibili.com" in final_url.lower() or "b23.tv" in lower) else "ytdlp"
    m_bv = re.search(r"/(BV[0-9A-Za-z]+)", final_url)
    if m_bv:
        vid = m_bv.group(1)
    else:
        slug = re.sub(r"[^0-9A-Za-z_-]", "_", final_url.split("?")[0].rstrip("/").split("/")[-1]) or "video"
        vid = slug[:48]

    work_dir = out_root / f"{platform}_{vid}"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_tmpl = str(work_dir / f"{vid}.%(ext)s")

    subprocess.run(
        [
            yt_dlp,
            "--no-update",
            "--no-playlist",
            "--ffmpeg-location",
            str(Path(ffmpeg_bin).parent),
            "-f",
            "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b",
            "--merge-output-format",
            "mp4",
            "--write-info-json",
            "-o",
            out_tmpl,
            final_url,
        ],
        check=True,
        env=env,
    )

    out_mp4 = work_dir / f"{vid}.mp4"
    if not out_mp4.is_file():
        mp4s = sorted(work_dir.glob("*.mp4"))
        if not mp4s:
            raise RuntimeError("yt-dlp 未输出 MP4 文件")
        out_mp4 = mp4s[0]

    info_json = out_mp4.with_suffix(".info.json")
    title = ""
    author = ""
    if info_json.is_file():
        info = json.loads(info_json.read_text(encoding="utf-8"))
        title = str(info.get("title") or "").strip()
        author = str(info.get("uploader") or info.get("channel") or "").strip()
        if platform == "ytdlp" and info.get("extractor_key"):
            platform = str(info["extractor_key"]).lower()

    probe = ffprobe_media(out_mp4)
    return {
        "ok": True,
        "platform": platform,
        "type": "video",
        "id": vid,
        "title": title,
        "author": author,
        "output_dir": str(work_dir),
        "video_path": str(out_mp4),
        **probe,
    }


def post_process(result: dict, no_audio: bool, extract_audio: bool) -> None:
    if not result.get("ok") or not result.get("video_path"):
        return
    ffmpeg_bin = find_bin("ffmpeg")
    mp4_path = Path(result["video_path"])
    if no_audio:
        silent_path = mp4_path.with_name(f"{mp4_path.stem}_silent.mp4")
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(mp4_path), "-an", "-c:v", "copy", "-movflags", "+faststart", str(silent_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        result["silent_video_path"] = str(silent_path)

    if extract_audio and result.get("has_audio"):
        audio_path = mp4_path.with_suffix(".m4a")
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(mp4_path), "-map", "0:a:0", "-c:a", "copy", str(audio_path)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        result["audio_path"] = str(audio_path)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download Douyin, Bilibili, YouTube, TikTok, or X videos as local MP4."
    )
    parser.add_argument("input", nargs="?", help="Video URL or full share text")
    parser.add_argument(
        "--out-dir",
        default=str(default_out_dir()),
        help="Root output directory (default: ~/Downloads/Videos or $VIDEO_FETCH_OUT_DIR)",
    )
    parser.add_argument("--no-audio", action="store_true", help="Also generate a silent MP4 copy")
    parser.add_argument("--extract-audio", action="store_true", help="Also extract standalone M4A audio")
    parser.add_argument(
        "--from-json",
        help="Download single or multi-clip Douyin slides from an extracted Douyin detail JSON file",
    )
    args = parser.parse_args()

    out_root = Path(args.out_dir).expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    if args.from_json:
        result = download_douyin_from_detail_json(Path(args.from_json).expanduser().resolve(), out_root)
        result["ok"] = True
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if not args.input:
        parser.error("请提供视频链接或完整分享文案，或使用 --from-json <path>")

    url = extract_url(args.input)
    lower = url.lower()
    if "douyin.com" in lower or "iesdouyin.com" in lower:
        result = fetch_douyin(url, out_root)
        if not result.get("ok"):
            print(json.dumps(result, ensure_ascii=False, indent=2), file=sys.stderr)
            return 2
    else:
        result = fetch_via_ytdlp(url, out_root)

    post_process(result, no_audio=args.no_audio, extract_audio=args.extract_audio)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
