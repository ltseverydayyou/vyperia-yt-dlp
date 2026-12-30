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
Copy-Item "$py\*.dll","$py\LICENSE.txt","$py\DLLs" $r -Recurse
robocopy "$py\Lib" "$r\Lib" /E /NFL /NDL /NJH /NJS /XD site-packages test tests idlelib __pycache__ ensurepip | Out-Null
if ($LASTEXITCODE -gt 7) { throw 'Copy failed' }
python -m pip install --target "$r\Lib\site-packages" --no-compile "pywebview==6.2.1"
if ($LASTEXITCODE) { throw 'Dependencies failed' }
Copy-Item shared\updates.py,shared\worker.py,shared\index.html,windows\app.py,windows\Vyperia.ico $r
@("Lib", "DLLs", "Lib\site-packages", ".", "import site") | Set-Content "$r\python312._pth" -Encoding ascii
$env:VYP_TOOLS = "$r\bin"
python -I tests\check_updates.py
if ($LASTEXITCODE) { throw 'Update checks failed' }
python -I tests\check.py
if ($LASTEXITCODE) { throw 'Codec checks failed' }
Push-Location $r
7z a -tzip "$root\runtime.zip" .\* -mx=5 | Out-Null
if ($LASTEXITCODE) { throw 'Runtime archive failed' }
Pop-Location
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /win32icon:windows\Vyperia.ico /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll "/resource:$root\runtime.zip,runtime.zip" "/out:$PWD\Vyperia.exe" windows\Launcher.cs
if ($LASTEXITCODE) { throw 'Launcher failed' }
$dir = "$PWD\Standalone test"
New-Item -ItemType Directory -Force $dir | Out-Null
Copy-Item Vyperia.exe $dir
Push-Location $dir
function Test-Standalone {
    $job = Start-Process -FilePath "$dir\Vyperia.exe" -ArgumentList '--check' -RedirectStandardOutput "$dir\out.log" -RedirectStandardError "$dir\err.log" -PassThru
    if (!$job.WaitForExit(90000)) { $job.Kill(); throw 'Window startup timed out' }
    Get-Content out.log,err.log
    if ($job.ExitCode -or !(Test-Path ui-pass)) { throw 'Window or icon check failed' }
}
$env:VYP_TEST_SETTINGS = "save"
Test-Standalone
Remove-Item ui-pass
$env:VYP_TEST_SETTINGS = "restore"
Test-Standalone
Remove-Item Env:VYP_TEST_SETTINGS
'{"url":"bad","format":"mp3","quality":"320"}' | Set-Content input.json -Encoding ascii
$job = Start-Process -FilePath "$dir\Vyperia.exe" -ArgumentList '--worker' -RedirectStandardInput input.json -RedirectStandardOutput worker.log -RedirectStandardError errors.log -Wait -PassThru
Get-Content worker.log,errors.log
if ((Get-Content worker.log -Raw | ConvertFrom-Json).state -ne 'badlink') { throw 'Worker failed' }
Pop-Location
7z a -tzip Vyperia-Windows-x64.zip Vyperia.exe README.md -mx=0 | Out-Null
if ($LASTEXITCODE) { throw 'Archive failed' }
