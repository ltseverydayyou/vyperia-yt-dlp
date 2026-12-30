import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
import webview

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ["LOCALAPPDATA"]) / "VyperiaYtDlp"
DATA.mkdir(parents=True, exist_ok=True)
LANG = DATA / "language"
STAMP = DATA / "last-check"
SETTINGS = DATA / "settings.json"
DEFAULT = Path.home() / "Downloads" / "Vyperia"
sys.path.insert(0,str(BASE))
import updates


def save(src, folder, name):
    if Path(name).name != name or ":" in name:
        raise ValueError()
    folder.mkdir(exist_ok=True, parents=True)
    target = folder / name
    for i in range(1000):
        dest = target if not i else target.with_name(f"{target.stem} ({i}){target.suffix}")
        try:
            with dest.open("xb") as f:
                try:
                    with src.open("rb") as r:
                        shutil.copyfileobj(r, f, 1024*1024)
                except Exception:
                    f.close()
                    dest.unlink(missing_ok=True)
                    raise
            return
        except FileExistsError:
            continue
    raise OSError()


def paste():
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    user.GetClipboardData.restype = ctypes.c_void_p
    kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel.GlobalLock.restype = ctypes.c_void_p
    if not user.OpenClipboard(None):
        return ""
    try:
        h = user.GetClipboardData(13)
        p = kernel.GlobalLock(h) if h else None
        if p:
            try:
                return ctypes.wstring_at(p)[:8192]
            finally:
                kernel.GlobalUnlock(h)
        return ""
    finally:
        user.CloseClipboard()


class Update:
    def __init__(self):
        self.state = {"state":"idle"}
        self.item = None
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.folder = None

    def action(self, action):
        with self.lock:
            current = self.state["state"]
            if action == "updateCancel":
                if current == "getting":
                    self.stop.set()
                return
            if current in ("checking", "getting", "installing"):
                return
            if action == "autoCheck":
                if current != "idle" or (STAMP.exists() and time.time() - STAMP.stat().st_mtime < 43200):
                    return
            elif action == "updateDownload":
                if current != "available":
                    return
            elif action == "updateInstall":
                if current != "ready":
                    return
            elif action != "checkUpdate":
                return
            self.stop.clear()
            stage = {"updateDownload":"getting", "updateInstall":"installing"}.get(action,"checking")
            self.state = dict(state=stage)
            threading.Thread(target=self._run, args=(stage,), daemon=stage=="checking").start()

    def _run(self, action):
        try:
            if action == "checking":
                self.item = updates.check("windows")
                STAMP.touch()
                if self.item:
                    self.state = dict(state="available", **self.item)
                else:
                    self.state = dict(state="current")
                return
            if action == "getting":
                self.folder = tempfile.TemporaryDirectory(dir=DATA)
                archive = Path(self.folder.name)/updates.FILES["windows"]
                def progress(n):
                    self.state = dict(state="getting",percent=n)
                updates.download(self.item, archive, progress, self.stop.is_set)
                self.state = dict(state="ready", **self.item)
                return
            archive = Path(self.folder.name)/updates.FILES["windows"]
            updates.install_windows(archive, self.item["digest"], Path(sys.executable),
                                    lambda exe: subprocess.Popen([str(exe)],cwd=exe.parent))
            self.folder.cleanup()
            window.destroy()
        except InterruptedError:
            self.state = dict(state="available", **self.item)
        except Exception:
            self.state = dict(state="updateError")


class App:
    def __init__(self):
        self.update = Update()
        try:
            self.settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
            if not isinstance(self.settings, dict):
                self.settings = {}
        except (OSError,ValueError):
            self.settings = {}
        folder = Path(self.settings.get("folder") or DEFAULT)
        self.folder = folder if folder.is_absolute() and folder.is_dir() else DEFAULT
        self.cookie = None
        self.busy = self.cancelled = False
        self.proc = self.thread = self.event = None
        self.lock = threading.Lock()

    def _save(self):
        with self.lock:
            self.settings["folder"] = str(self.folder)
            tmp = SETTINGS.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.settings), encoding="utf-8")
            tmp.replace(SETTINGS)

    def call(self, raw):
        data = json.loads(raw)
        action = data.pop("action")
        result = {}
        if action == "init":
            result["prefs"] = self.settings
            result["bg"] = int(LANG.read_text() == "1" if LANG.exists() else
                               ctypes.windll.kernel32.GetUserDefaultUILanguage() == 1026)
        elif action == "prefs":
            self.settings.update({k:data[k] for k in ("mode","audio","video","all")})
            self._save()
        elif action == "lang":
            LANG.write_text(str(int(bool(data["bg"]))))
        elif action == "paste":
            result["text"] = paste()
        elif action == "status":
            result = dict(folder=str(self.folder), cookie=bool(self.cookie),
                          busy=self.busy, event=self.event, update=self.update.state)
        elif action in ("autoCheck", "checkUpdate", "updateDownload", "updateCancel", "updateInstall"):
            with self.lock:
                if action != "updateInstall" or not self.busy:
                    self.update.action(action)
        elif action == "choose" and not self.busy:
            selected = window.create_file_dialog(webview.FileDialog.FOLDER)
            if selected:
                self.folder = Path(selected[0])
                self._save()
        elif action == "cookies" and not self.busy:
            if self.cookie:
                self.cookie = None
            else:
                selected = window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Cookies (*.txt)",))
                if selected:
                    self.cookie = selected[0]
        elif action == "start":
            with self.lock:
                if not self.busy and self.update.state["state"]!="installing":
                    self.busy, self.cancelled = True, False
                    self.event = {"state": "prepare"}
                    data["cookies"] = self.cookie
                    self.thread = threading.Thread(target=self._job, args=(data,))
                    self.thread.start()
        elif action == "cancel":
            self._cancel()
        return json.dumps(result)

    def _cancel(self):
        self.cancelled = True
        p = self.proc
        if p and p.poll() is None:
            subprocess.run([os.environ["SystemRoot"] + r"\System32\taskkill.exe", "/T", "/F", "/PID", str(p.pid)],
                           creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)

    def _job(self, cfg):
        count = 0
        try:
            with tempfile.TemporaryDirectory(dir=DATA) as d:
                env = dict(os.environ, VYP_ENGINE=str(BASE/"yt-dlp"), VYP_TOOLS=str(BASE/"bin"))
                with subprocess.Popen([sys.executable, "--worker"],
                        cwd=d, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, encoding="utf-8",
                        creationflags=subprocess.CREATE_NO_WINDOW) as p:
                    self.proc = p
                    if self.cancelled:
                        self._cancel()
                        return
                    p.stdin.write(json.dumps(cfg) + "\n")
                    p.stdin.flush()
                    for line in p.stdout:
                        event = json.loads(line)
                        if event["state"] == "file":
                            src = Path(event["path"]).resolve()
                            if src.parent != Path(d).resolve():
                                raise ValueError()
                            save(src, self.folder, event["name"])
                            count += 1
                            p.stdin.write("ok\n")
                            p.stdin.flush()
                        else:
                            self.event = event
                    if p.wait() or self.event["state"] in ("prepare", "convert", "download"):
                        self.event = dict(state="failed", saved=count)
        except Exception:
            self.event = dict(state="storage", saved=count)
        finally:
            self.proc = None
            if self.cancelled:
                self.event = dict(state="cancel", saved=count)
            self.busy = False


if __name__ == "__main__":
    ctypes.OleDLL("shell32").SetCurrentProcessExplicitAppUserModelID("Vyperia.YtDlp")
    app = App()
    window = webview.create_window("Vyperia yt-dlp", html=(BASE/"index.html").read_text(encoding="utf-8"),
                                   width=640, height=830, min_size=(410, 550), js_api=app,
                                   background_color="#101012", text_select=True)
    window.events.closed += app._cancel
    window.events.closed += app.update.stop.set
    verify = "--check" in sys.argv
    if verify:
        def check():
            try:
                from System import IntPtr
                from System.Drawing import Icon
                from ctypes import wintypes

                for _ in range(45):
                    if window.evaluate_js("document.getElementById('folder')?.textContent"):
                        break
                    time.sleep(1)
                else:
                    raise RuntimeError("UI did not initialize")

                def verify_icon(label, icon):
                    bitmap = icon.ToBitmap()
                    try:
                        total = bitmap.Width * bitmap.Height
                        red = 0
                        for y in range(bitmap.Height):
                            for x in range(bitmap.Width):
                                pixel = bitmap.GetPixel(x, y)
                                red += pixel.R > 185 and pixel.G < 85 and pixel.B < 105 and pixel.A > 180
                        if red < total * 0.5:
                            raise RuntimeError(f"{label} is missing the red Vyperia icon")
                        print(f"{label}: {bitmap.Width}x{bitmap.Height} Vyperia icon verified")
                    finally:
                        bitmap.Dispose()
                        icon.Dispose()

                verify_icon("Launcher", Icon.ExtractAssociatedIcon(sys.executable))
                send = ctypes.windll.user32.SendMessageW
                send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                send.restype = ctypes.c_ssize_t
                hwnd = window.native.Handle.ToInt64()
                for size, name in enumerate(("Small window icon", "Large window icon")):
                    handle = send(hwnd, 0x007F, size, 0)  # WM_GETICON
                    if not handle:
                        raise RuntimeError(f"Missing {name}")
                    verify_icon(name, Icon.FromHandle(IntPtr(handle)))
                pid = wintypes.DWORD()
                ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
                assert pid.value == os.getpid() and Path(sys.executable).name == "Vyperia.exe"
                print("Verified Vyperia.exe owns the UI, PID",pid.value,flush=True)
                sys.path.insert(0,str(BASE/"yt-dlp"))
                import yt_dlp, yt_dlp_ejs
                print("Verified bundled engine", yt_dlp.version.__version__)
                if os.environ.get("VYP_TEST_SETTINGS") == "save":
                    window.evaluate_js("""(()=>{
                      $('url').value='https://youtu.be/jNQXAC9IVRw';
                      $('format').value='flac';$('format').onchange();
                      $('video').click();$('quality').value='720';$('quality').onchange();
                      $('lang').click();
                    })()""")
                    for _ in range(50):
                        if SETTINGS.exists() and LANG.exists() and json.loads(SETTINGS.read_text()).get("video")==["mp4","720"]:
                            break
                        time.sleep(.1)
                    assert "youtu" not in SETTINGS.read_text()
                    print("Saved audio and video preferences without persisting URL")
                if os.environ.get("VYP_TEST_SETTINGS") == "restore":
                    values = window.evaluate_js("[$('url').value,$('format').value,$('quality').value,document.documentElement.lang]")
                    assert values==["","mp4","720","bg"],values
                    window.evaluate_js("$('audio').click()")
                    assert window.evaluate_js("$('format').value")=="flac"
                    window.evaluate_js("updatePrompt({state:'available',tag:'v1.0.0',build:3,size:12345,digest:'fake'})")
                    assert window.evaluate_js("$('updater').open")
                    print("Restored preferences, empty URL and Bulgarian update prompt verified")
                Path("ui-pass").touch()
            finally:
                window.destroy()

    webview.start(check if verify else None, gui="edgechromium", icon=str(BASE/"Vyperia.ico"))
