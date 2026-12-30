$ErrorActionPreference = 'Stop'
$root = "$PWD\dist\Vyperia"
$r = "$root\runtime"
New-Item -ItemType Directory -Force "$r\bin" | Out-Null
function Get-VerifiedFile($url, $dest, $hash) {
    curl.exe -fLsS --retry 3 $url -o $dest
    if ($LASTEXITCODE -or (Get-FileHash $dest).Hash -ne $hash) { throw "Download failed $dest" }
}
Get-VerifiedFile 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip' ff.zip 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
Get-VerifiedFile 'https://github.com/denoland/deno/releases/download/v2.9.10/deno-x86_64-pc-windows-msvc.zip' deno.zip 'a450f28de01bcad49005eb4a1963883e871c19a0a1f642292882e5d079f3482d'
Get-VerifiedFile 'https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp' "$r\yt-dlp" '64dc23fcd1838b1c085d20b4e60c63add7d8847f93348f58f28dc91ddf9a07cf'
Expand-Archive ff.zip ff
Expand-Archive deno.zip "$r\bin"
Copy-Item ff\*\bin\ffmpeg.exe,ff\*\bin\ffprobe.exe "$r\bin"
Copy-Item ff\*\LICENSE* "$r\bin"
$py = python -c "import sys;print(sys.base_prefix)"
Copy-Item "$py\python*.exe","$py\*.dll","$py\LICENSE.txt","$py\DLLs" $r -Recurse
robocopy "$py\Lib" "$r\Lib" /E /NFL /NDL /NJH /NJS /XD site-packages test tests idlelib __pycache__ ensurepip | Out-Null
if ($LASTEXITCODE -gt 7) { throw 'Copy failed' }
python -m pip install --target "$r\Lib\site-packages" --no-compile "pywebview==6.2.1"
if ($LASTEXITCODE) { throw 'Dependencies failed' }
Copy-Item shared\worker.py,shared\index.html,windows\app.py,windows\Vyperia.ico $r
$html = [IO.File]::ReadAllText("$r\index.html").Replace('Vyperia yt-dlp &nbsp; 1.0</span>', 'Vyperia yt-dlp &nbsp; 1.0.1</span>')
[IO.File]::WriteAllText("$r\index.html", $html)
Copy-Item README.md $root
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:windows\Vyperia.ico "/out:$root\Vyperia.exe" windows\Launcher.cs
if ($LASTEXITCODE) { throw 'Launcher failed' }
$env:VYP_TOOLS = "$r\bin"
& "$r\python.exe" -I tests\check.py
if ($LASTEXITCODE) { throw 'Codec checks failed' }
& "$r\python.exe" -I -c "import sys;sys.path.insert(0,r'$r\yt-dlp');import yt_dlp,yt_dlp_ejs,webview; print(yt_dlp.version.__version__)"
if ($LASTEXITCODE) { throw 'Engine failed' }
& "$r\python.exe" -I "$r\app.py" --check
if (!(Test-Path "$r\ui-pass")) { throw 'UI did not initialize' }
Remove-Item "$r\ui-pass"
7z a -tzip Vyperia-Windows-x64.zip "$root" -mx=5 | Out-Null
if ($LASTEXITCODE) { throw 'Archive failed' }
