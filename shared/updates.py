"""Stable channel for both portable builds. No URL comes from the UI."""
import hashlib
import json
import re
import shutil
import sys
import urllib.request
import tempfile
from pathlib import Path
from urllib.parse import urlparse

VERSION = (1, 0, 0)
BUILD = 2
REPO = "ltseverydayyou/vyperia-yt-dlp"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=50"
FILES = {"android": "Vyperia-Android-arm64.apk", "windows": "Vyperia.exe"}


def select(releases, platform):
    best, item = (VERSION, BUILD), None
    if not isinstance(releases, list):
        raise ValueError()
    found = False
    for release in releases:
        tag = release.get("tag_name", "")
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(?:-(android|windows))?", tag)
        if (not match or match[4] not in (None, platform)
                or release.get("draft") or release.get("prerelease")):
            continue
        version = tuple(map(int, match.groups()[:3]))
        name = FILES[platform]
        url = f"https://github.com/{REPO}/releases/download/{tag}/{name}"
        for asset in release.get("assets", []):
            if asset.get("name") != name or asset.get("state") != "uploaded":
                continue
            if (asset.get("browser_download_url") != url or not 0 < asset["size"] < 1024**3
                    or not re.fullmatch("sha256:[a-f0-9]{64}", asset.get("digest") or "")):
                raise ValueError()
            found = True
            text = asset.get("label") or ""
            label = re.fullmatch(r"Build (\d+)", text, re.I) or re.search(r" \(Build (\d+)\)$", text, re.I)
            build = int(label[1]) if label else 1
            if (version, build) > best:
                best = (version, build)
                item = dict(tag=tag, build=build, size=asset["size"], url=url,
                            digest=asset["digest"][7:])
    if not found:
        raise ValueError()
    return item


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlparse(newurl)
        if dest.scheme != "https" or dest.netloc not in (
                "release-assets.githubusercontent.com", "objects.githubusercontent.com", "github.com"):
            raise ValueError()
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Vyperia-Updater/1.0", "Cache-Control":"no-cache"})
    return urllib.request.build_opener(Redirect()).open(req, timeout=20)


def check(platform):
    with request(API) as response:
        return select(json.loads(response.read(4*1024*1024)), platform)


def download(item, target, progress, cancelled):
    part = target.with_suffix(".part")
    try:
        h = hashlib.sha256()
        size = 0
        last = -1
        with request(item["url"]) as response, part.open("wb") as out:
            while True:
                if cancelled():
                    raise InterruptedError()
                block = response.read(128*1024)
                if not block:
                    break
                size += len(block)
                if size > item["size"]:
                    raise ValueError()
                out.write(block)
                h.update(block)
                pct = size * 100 // item["size"]
                if pct != last:
                    progress(pct)
                    last = pct
        if size != item["size"] or h.hexdigest() != item["digest"]:
            raise ValueError()
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)


def install_windows(downloaded, digest, exe, restart):
    with tempfile.TemporaryDirectory(dir=exe.parent, prefix=".vyperia-") as work:
        new = Path(work)/"Vyperia.exe"
        shutil.copyfile(downloaded, new)
        with new.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError()
        backup = exe.with_name(exe.name + ".previous")
        exe.replace(backup)
        try:
            new.replace(exe)
            restart(exe)
        except Exception:
            backup.replace(exe)
            raise


def send(state, **details):
    print(json.dumps(dict(state=state, **details)), flush=True)


def main():
    platform, action = sys.argv[1:3]
    target = Path(FILES[platform])
    item = check(platform)
    if not item:
        send("current")
        return
    info = {key:item[key] for key in ("tag","build","size","digest")}
    if action == "check":
        send("available", **info)
    elif action == "download" and item["digest"] == sys.argv[3]:
        download(item, target, lambda n: send("getting", percent=n), lambda:False)
        send("ready", **info)
    else:
        send("updateError")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        send("updateError")
