"""One isolated process per request. stdout is a JSON line protocol."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

AUDIO = {"mp3", "m4a", "aac", "ogg", "opus", "flac", "wav"}
VIDEO = {"mp4", "webm", "mkv"}
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TOOLS = Path(os.environ.get("VYP_TOOLS", ".")).absolute()


class Failure(Exception):
    pass


def emit(state, percent=-1, **more):
    print(json.dumps(dict(state=state, percent=percent, **more)), flush=True)


def canonical(raw, whole=False):
    for match in re.finditer(r'(?i)(?:https?://)?(?:(?:www|music|m)\.)?(?:youtube(?:-nocookie)?\.com|youtu\.be)/[^\s<>"\']+', raw[:8192]):
        if match.start() and raw[match.start()-1] not in ' \n\t([<':
            continue
        link = match.group().rstrip(".,)]>")
        u = urlsplit(link if "://" in link else "https://" + link)
        q = parse_qs(u.query)
        parts = u.path.strip("/").split("/")
        vid = pl = ""
        if u.hostname in ("youtu.be", "www.youtu.be"):
            vid = parts[0]
        elif parts == ["watch"]:
            vid = q.get("v", [""])[0]
        elif len(parts) == 2 and parts[0] in ("live", "embed", "v", "shorts"):
            vid = parts[1]
        elif parts[0] not in ("playlist", "watch"):
            continue
        pl = q.get("list", [""])[0]
        if (whole or parts == ["playlist"] or vid == "videoseries" or not vid) and re.fullmatch(r'[\w-]{2,150}', pl, re.ASCII):
            return "https://www.youtube.com/playlist?list=" + pl
        if re.fullmatch(r'[\w-]{11}', vid, re.ASCII):
            return "https://www.youtube.com/watch?v=" + vid
    raise Failure("badlink")


def scoped_cookies(src, dst):
    if src.stat().st_size > 2097152:
        raise Failure("badcookies")
    rows = []
    for line in src.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        cols = line.removeprefix("#HttpOnly_").split("\t")
        if len(cols) != 7 or not re.fullmatch(r"\.?(?:[\w-]+\.)*youtube\.com", cols[0].lower(), re.ASCII):
            continue
        if cols[4].isdigit() and (int(cols[4]) == 0 or int(cols[4]) > time.time()):
            rows.append("\t".join(cols))
    if not rows:
        raise Failure("badcookies")
    dst.write_text("# Netscape HTTP Cookie File\n" + "\n".join(rows) + "\n", encoding="utf-8")


def tool(name):
    return str(TOOLS / (name + (".exe" if os.name == "nt" else "")))


def probe(path):
    raw = subprocess.check_output([tool("ffprobe"), "-v", "error", "-show_entries",
        "stream=codec_type,codec_name,pix_fmt:format=duration", "-of", "json", str(path)],
        creationflags=FLAGS, stderr=subprocess.DEVNULL)
    info = json.loads(raw)
    streams = {s["codec_type"]: s for s in info["streams"]}
    return streams, float(info["format"].get("duration") or 0)


def convert(src, dst, fmt, quality, progress):
    streams, duration = probe(src)
    if "audio" not in streams:
        raise Failure("silent")
    args = [tool("ffmpeg"), "-nostdin", "-y", "-loglevel", "error", "-i", str(src)]
    if fmt in AUDIO:
        rate = quality if quality in ("128", "192", "256", "320") else "320"
        codec = {"mp3": "libmp3lame", "ogg": "libvorbis", "opus": "libopus",
                 "flac": "flac", "wav": "pcm_s16le", "aac": "aac", "m4a": "aac"}[fmt]
        args += ["-map", "0:a:0", "-vn", "-c:a", codec]
        if fmt not in ("flac", "wav"):
            args += ["-ac", "2", "-b:a", rate + "k"]
        if fmt == "mp3":
            args += ["-ar", "44100", "-id3v2_version", "3"]
    else:
        v = streams.get("video")
        if not v:
            raise Failure("unavailable")
        args += ["-map", "0:v:0", "-map", "0:a:0"]
        if fmt == "mkv":
            args += ["-c", "copy"]
        if fmt == "mp4":
            if v["codec_name"] == "h264" and v.get("pix_fmt") == "yuv420p":
                args += ["-c:v", "copy"]
            else:
                args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
                         "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-crf", "20"]
            args += (["-c:a", "copy"] if streams["audio"]["codec_name"] == "aac"
                     else ["-c:a", "aac", "-b:a", "256k"])
            args += ["-movflags", "+faststart"]
        if fmt == "webm":
            args += (["-c:v", "copy"] if v["codec_name"] in ("vp8", "vp9", "av1")
                     else ["-c:v", "libvpx-vp9", "-cpu-used", "5", "-row-mt", "1",
                           "-crf", "30", "-b:v", "0"])
            args += (["-c:a", "copy"] if streams["audio"]["codec_name"] in ("opus", "vorbis")
                     else ["-c:a", "libopus", "-b:a", "192k"])
    progress("convert", 0)
    args += ["-progress", "pipe:1", "-nostats", str(dst)]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          text=True, creationflags=FLAGS) as proc:
        for line in proc.stdout:
            if duration > 0 and line.startswith("out_time_us="):
                value = line.strip().split("=")[1]
                if value.isdigit():
                    progress("convert", min(99, int(int(value)/10000/duration)))
        if proc.wait():
            raise Failure("codec")
    check, seconds = probe(dst)
    if "audio" not in check or seconds <= 0 or (fmt in VIDEO and "video" not in check):
        raise Failure("codec")


def filename(title, ident, fmt, index=None):
    title = re.sub(r'[\x00-\x1f\\/:*?"<>|]+', " ", title).strip(" .")
    title = title.encode()[:140].decode(errors="ignore") or "Video"
    prefix = f"{index:03d} - " if isinstance(index, int) else ""
    ident = re.sub(r"[^\w-]", "", ident)[:24]
    return f"{prefix}{title} [{ident}].{fmt}"


def run(cfg):
    fmt, quality = cfg["format"], cfg["quality"]
    if fmt not in AUDIO | VIDEO:
        raise Failure("codec")
    url = canonical(cfg["url"], cfg.get("all"))
    playlist = "/playlist?" in url
    root = Path.cwd()
    if cfg.get("cookies"):
        scoped_cookies(Path(cfg["cookies"]), root / "session.txt")
    sys.path.insert(0, os.environ["VYP_ENGINE"])
    import yt_dlp
    from yt_dlp.postprocessor import PostProcessor
    from yt_dlp.utils import PostProcessingError

    saved, error, last = 0, None, 0
    current = {}

    def progress(stage, percent):
        nonlocal last
        if percent > 0 and time.monotonic() - last < .2:
            return
        last = time.monotonic()
        emit(stage, percent, **current)

    def downloading(d):
        info = d["info_dict"]
        current.update(title=info.get("title", "")[:120], index=info.get("playlist_index"),
                       total=info.get("playlist_count"))
        size = d.get("total_bytes") or d.get("total_bytes_estimate")
        pct = min(100, int(100*(d.get("downloaded_bytes") or 0)/size)) if size else -1
        progress("download" if d["status"] != "finished" else "prepare", pct)

    class Log:
        def debug(self, line): pass
        def warning(self, line): pass
        def error(self, line):
            nonlocal error
            s = line.lower()
            if "sign in" in s or "confirm you" in s or "cookies" in s:
                error = "verify"
            elif "403" in s or "429" in s:
                error = "denied"
            elif "network" in s or "timed out" in s or "resolve" in s:
                error = "network"
            elif "no space" in s:
                error = "storage"
            elif not error:
                error = "unavailable"

    class Save(PostProcessor):
        def run(self, info):
            nonlocal saved, error
            src = Path(info["filepath"])
            dst = root / ("output." + fmt)
            try:
                convert(src, dst, fmt, quality, progress)
                name = filename(info["title"], info["id"], fmt, info.get("playlist_index"))
                emit("file", name=name, path=str(dst))
                if sys.stdin.readline().strip() != "ok":
                    raise Failure("storage")
                saved += 1
            except (Failure, OSError, subprocess.SubprocessError) as exc:
                error = str(exc) if isinstance(exc, Failure) else "codec"
                raise PostProcessingError(error)
            finally:
                dst.unlink(missing_ok=True)
                src.unlink(missing_ok=True)
            return [], info

    cap = f"[height<={quality}]" if quality in ("360", "480", "720", "1080", "1440", "2160") else ""
    choice = "ba/b" if fmt in AUDIO else f"bv{cap}+ba/b{cap}"
    js = "deno" if os.name == "nt" else "quickjs"
    params = dict(format=choice, noplaylist=not playlist, quiet=True, logger=Log(),
                  progress_hooks=[downloading], cachedir=False, retries=2, socket_timeout=25,
                  ffmpeg_location=str(TOOLS), merge_output_format="mkv",
                  js_runtimes={js: {"path": tool("deno" if js == "deno" else "qjs")}},
                  outtmpl=str(root / "%(id)s.%(ext)s"), ignoreerrors=playlist,
                  match_filter=yt_dlp.utils.match_filter_func("!is_live"))
    if fmt == "mp4":
        params["format_sort"] = ["res", "vcodec:h264", "acodec:aac"]
    if cfg.get("cookies"):
        params["cookiefile"] = str(root / "session.txt")
    emit("prepare")
    with yt_dlp.YoutubeDL(params) as ydl:
        ydl.add_post_processor(Save(), when="after_move")
        try:
            code = ydl.download([url])
        except yt_dlp.utils.DownloadError:
            code = 1
    if not saved or code or error:
        emit(error or "unavailable", 0, saved=saved)
    else:
        emit("done", 100, saved=saved)


if __name__ == "__main__":
    if os.name == "posix":
        os.setsid()
    try:
        run(json.loads(sys.stdin.readline()))
    except Failure as exc:
        emit(str(exc), 0)
    except Exception as exc:
        emit("failed", 0, detail=type(exc).__name__)
