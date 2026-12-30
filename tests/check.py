import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))
import worker as w

w.TOOLS = Path(os.environ.get("VYP_TOOLS", "/usr/bin")).resolve()
video = "jNQXAC9IVRw"
playlist = "PL_1234567890"
for prefix in ("youtu.be/", "youtube.com/watch?v=", "m.youtube.com/shorts/",
               "music.youtube.com/watch?v=", "www.youtube-nocookie.com/embed/",
               "youtube.com/live/"):
    assert w.canonical("Shared https://" + prefix + video + "&list=" + playlist if "?" in prefix else prefix + video).endswith(video)
assert w.canonical("youtu.be/" + video + "?list=" + playlist, True).endswith(playlist)
assert w.canonical("youtube.com/playlist?list=" + playlist).endswith(playlist)
for bad in ("file:///abc", "https://evil.youtube.com/watch?v="+video,
            "https://youtube.com.evil.org/watch?v="+video, "https://youtu.be/abc"):
    try:
        w.canonical(bad)
        raise AssertionError(bad)
    except w.Failure:
        pass
with tempfile.TemporaryDirectory() as d:
    p = Path(d)
    source = p / "cookies"
    source.write_text(".youtube.com\tTRUE\t/\tTRUE\t0\tTest\tmock\n.example.org\tTRUE\t/\tTRUE\t0\tTest\tother\n")
    w.scoped_cookies(source, p/"filtered")
    assert "mock" in (p/"filtered").read_text() and "other" not in (p/"filtered").read_text()
    fixture = p/"source.mkv"
    subprocess.run([w.tool("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=160x90:rate=12", "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000", "-t", "1.5", "-c:v",
                    "libx264", "-c:a", "aac", str(fixture)], check=True)
    for fmt in sorted(w.AUDIO | w.VIDEO):
        dest = p / w.filename("Звук / Test?", video, fmt, 1)
        w.convert(fixture, dest, fmt, "320", lambda *_: None)
        streams, seconds = w.probe(dest)
        assert set(streams) == ({"audio", "video"} if fmt in w.VIDEO else {"audio"})
        pcm = subprocess.check_output([w.tool("ffmpeg"), "-loglevel", "error", "-i", str(dest),
                                       "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"])
        assert 1.3 < len(pcm)/16000 < 1.8 and any(pcm), (fmt, len(pcm), seconds)
        print(fmt, streams["audio"]["codec_name"], "OK")
    silent = p/"silent.mp4"
    subprocess.run([w.tool("ffmpeg"), "-loglevel","error","-i",str(fixture),"-an","-c:v","copy",str(silent)],check=True)
    try:
        w.convert(silent, p/"bad.mp4","mp4","720",lambda *_:None)
        raise AssertionError("Silent output accepted")
    except w.Failure as exc:
        assert str(exc) == "silent"
print("All checks passed")
