import hashlib
import io
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"shared"))
import updates as u


def release(platform, tag="v1.0.0", build=3):
    name = u.FILES[platform]
    return dict(tag_name=tag, assets=[dict(name=name, state="uploaded", size=4,
        digest="sha256:"+hashlib.sha256(b"test").hexdigest(), label=f"Build {build}",
        browser_download_url=f"https://github.com/{u.REPO}/releases/download/{tag}/{name}")])


def fails(fn, error=ValueError):
    try:
        fn()
    except error:
        return
    raise AssertionError("Invalid input accepted")


for platform in u.FILES:
    current = release(platform,build=2)
    assert not u.select([current,release(platform,build=1)],platform)
    assert not u.select([current,dict(release(platform),draft=True),dict(release(platform),prerelease=True)],platform)
    nxt = release(platform, "v1.1.0", 1)
    assert u.select([current,nxt], platform)["tag"]=="v1.1.0"
    item = u.select([current,release(platform)],platform)
    assert item["build"]==3
    title = "Android ARM64 - APK" if platform == "android" else "Windows x64 - Standalone EXE"
    named = release(platform)
    named["assets"][0]["label"] = f"{title} (Build {u.BUILD+1})"
    assert u.select([named],platform)["build"] == u.BUILD+1
    named["assets"][0]["label"] = f"{title} (Build {u.BUILD})"
    assert u.select([named],platform) is None
    named["assets"][0]["label"] = f"{title} (Build 999) preview"
    assert u.select([named],platform) is None
    nxt["assets"][0]["browser_download_url"]="https://example.org/fake"
    fails(lambda:u.select([nxt],platform))
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder)/u.FILES[platform]
        def run(data,cancel=False):
            with patch.object(u,"request",return_value=io.BytesIO(data)):
                u.download(item,target,lambda p:None,lambda:cancel)
        fails(lambda:run(b"fake"))
        fails(lambda:run(b"test",True),InterruptedError)
        assert not list(Path(folder).iterdir())
        run(b"test")
        assert target.read_bytes()==b"test"

with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder)/"Vyperia.exe"
    src = Path(folder)/"download"
    exe.write_bytes(b"old")
    src.write_bytes(b"new")
    digest = hashlib.sha256(b"new").hexdigest()
    def abort(path):
        raise OSError()
    fails(lambda:u.install_windows(src,digest,exe,abort),OSError)
    assert exe.read_bytes()==b"old"
    u.install_windows(src,digest,exe,lambda path:None)
    assert exe.read_bytes()==b"new"
print("Platform discovery, same-tag updates, cancellation, hash and rollback passed")
