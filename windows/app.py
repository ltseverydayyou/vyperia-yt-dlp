import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
import webview

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ["LOCALAPPDATA"]) / "VyperiaYtDlp"
DATA.mkdir(parents=True, exist_ok=True)
LANG = DATA / "language"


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


class App:
    def __init__(self):
        self.folder = Path.home() / "Downloads" / "Vyperia"
        self.cookie = None
        self.busy = self.cancelled = False
        self.proc = self.thread = self.event = None
        self.lock = threading.Lock()

    def call(self, raw):
        data = json.loads(raw)
        action = data.pop("action")
        result = {}
        if action == "init":
            result["bg"] = int(LANG.read_text() == "1" if LANG.exists() else
                               ctypes.windll.kernel32.GetUserDefaultUILanguage() == 1026)
        elif action == "lang":
            LANG.write_text(str(int(bool(data["bg"]))))
        elif action == "paste":
            result["text"] = paste()
        elif action == "status":
            result = dict(folder=str(self.folder), cookie=bool(self.cookie),
                          busy=self.busy, event=self.event)
        elif action == "choose" and not self.busy:
            selected = window.create_file_dialog(webview.FileDialog.FOLDER)
            if selected:
                self.folder = Path(selected[0])
        elif action == "cookies" and not self.busy:
            if self.cookie:
                self.cookie = None
            else:
                selected = window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Cookies (*.txt)",))
                if selected:
                    self.cookie = selected[0]
        elif action == "start":
            with self.lock:
                if not self.busy:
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
                with subprocess.Popen([sys.executable, "-I", "-u", str(BASE/"worker.py")],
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
    verify = "--check" in sys.argv
    if verify:
        def check():
            import time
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

                verify_icon("Launcher", Icon.ExtractAssociatedIcon(str(BASE.parent/"Vyperia.exe")))
                send = ctypes.windll.user32.SendMessageW
                send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
                send.restype = ctypes.c_ssize_t
                hwnd = window.native.Handle.ToInt64()
                for size, name in enumerate(("Small window icon", "Large window icon")):
                    handle = send(hwnd, 0x007F, size, 0)  # WM_GETICON
                    if not handle:
                        raise RuntimeError(f"Missing {name}")
                    verify_icon(name, Icon.FromHandle(IntPtr(handle)))
                (BASE/"ui-pass").touch()
            finally:
                window.destroy()

    webview.start(check if verify else None, gui="edgechromium", icon=str(BASE/"Vyperia.ico"))
