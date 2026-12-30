import hashlib
import shutil
import stat
import sys
import urllib.request
import zipfile
from pathlib import Path

cache = Path.home()/".cache/vyperia-downloader-engine"
cache.mkdir(parents=True, exist_ok=True)
work = Path(sys.argv[1])
lib = work / "lib/arm64-v8a"
assets = work / "assets"
lib.mkdir(parents=True)
assets.mkdir()
for row in Path(__file__).with_name("checksums").read_text().splitlines():
    digest, name = row.split()
    src = cache / name
    if not src.is_file():
        if name == "yt-dlp":
            urllib.request.urlretrieve("https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp", src)
        else:
            module = "ffmpeg" if name.startswith("libff") else "library"
            archive = cache / (module + "-0.18.1.aar")
            if not archive.exists():
                urllib.request.urlretrieve(f"https://repo.maven.apache.org/maven2/io/github/junkfood02/youtubedl-android/{module}/0.18.1/{module}-0.18.1.aar", archive)
            with zipfile.ZipFile(archive) as z:
                src.write_bytes(z.read("jni/arm64-v8a/" + name))
    if hashlib.sha256(src.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Check cached file {name}")
    shutil.copyfile(src, (assets if name=="yt-dlp" else lib) / name)
    if name.endswith(".zip.so"):
        with zipfile.ZipFile(src) as z:
            links = [i.filename+"\t"+z.read(i).decode()+"\n" for i in z.infolist() if stat.S_ISLNK(i.external_attr >> 16)]
            (assets/(name[3:-7]+".links")).write_text("".join(links))
