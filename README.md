# Vyperia yt-dlp

Android 10+ (ARM64) and Windows 10/11 (x64). English and Bulgarian. The apps run locally. Use them with media you own or have permission to download.

## English

1. Install the Android APK, or extract **all** of the Windows ZIP and run **Vyperia.exe**. Windows needs Microsoft Edge WebView2.
2. Share a video from YouTube or Morphe to **Vyperia yt-dlp** on Android, or paste its link. A playlist-only link selects the entire playlist. With a video link containing a list, you choose.
3. For a car USB drive, leave **Audio → MP3** selected. Choose **Change** to select a writable folder on your USB drive or keep Downloads/Vyperia. On Android, choose a subfolder if the picker blocks the drive root. Folder selection lasts for this session.
4. Tap **Download** and wait for the saved count before ejecting the drive. **Video → MP4** gives H.264 and AAC. A resolution setting is an upper limit.

## Български

1. Инсталирайте APK файла на Android. За Windows разархивирайте целия ZIP файл и стартирайте **Vyperia.exe**. Нужен е Microsoft Edge WebView2.
2. От YouTube или Morphe изберете **Споделяне → Vyperia yt-dlp** или поставете линк. Линк само към плейлист сваля целия списък. При линк към видео от плейлист можете да изберете дали да свалите всички клипове.
3. За колата оставете **Аудио → MP3**. С **Промени** изберете папка на флашката. Ако Android не позволява избор на целия диск, изберете подпапка. По подразбиране файловете се записват в Downloads/Vyperia.
4. Натиснете **Свали**. Изчакайте да се покаже броят на записаните файлове, преди да извадите флашката. За видео със звук изберете **Видео → MP4**.

## Accounts and privacy / Профил и поверителност

Public downloads start without an account. Morphe sends the link through Android sharing. If your Morphe version has a custom external downloader setting, the package is **com.vyperia.ytdlp**. No Google or microG credentials are read from other apps. Google OAuth does not provide a yt-dlp YouTube session.

If YouTube requests sign-in, the optional file picker accepts your own Netscape-format cookies.txt. Select only a YouTube-specific file. The worker filters to unexpired YouTube domains, works on a temporary copy and never writes back to the original. Forget the selection with the same button. Treat that file like a password. Never commit or share it. A cookie file cannot guarantee access. Live broadcasts, DRM-protected media, and access challenges that YouTube declines are unsupported.

За публични клипове не е нужен профил. Morphe изпраща линка. Приложението не взема данни за вход от microG или Google. Ако YouTube изисква потвърждение, можете да изберете собствен файл cookies.txt за YouTube във формат Netscape. Пазете файла като парола. Не го споделяйте. Достъпът не е гарантиран.

## Formats

MP3, AAC, M4A, Ogg Vorbis, Opus, FLAC, WAV, MP4, WebM and MKV. Converting to FLAC or a higher bitrate cannot restore quality lost at the source. MP3 uses stereo at 44.1 kHz. Video outputs require both a video stream and an audio stream. The device needs temporary space for the source, merge and conversion.

## Building

- Android build host only — Termux with Java 21, aapt2, apksigner, Python 3, and an SDK_TOOLS directory containing android.jar (API 35+) and r8.jar. Run bash build.sh. The app itself does not use Termux, root or Shizuku. A local signing key is generated outside the repository. Keep it for upgrades.
- Windows — see .github/workflows/windows.yml and windows/build.ps1. The workflow tests all formats using synthetic media, checks the embedded engine and starts the webview. Extract the portable archive before running.
- Shared worker — set VYP_TOOLS to the directory containing FFmpeg and ffprobe and run python tests/check.py. Input to the worker is one JSON request on stdin. The host acknowledges each verified output before the worker removes temporary data.

## Components

[yt-dlp 2026.12.12 and EJS](https://github.com/yt-dlp/yt-dlp/releases/tag/2026.12.12), [youtubedl-android 0.18.1](https://github.com/yausername/youtubedl-android), [FFmpeg](https://ffmpeg.org/), [Windows FFmpeg builds](https://github.com/GyanD/codexffmpeg/releases/tag/9.1), [Deno](https://github.com/denoland/deno/releases/tag/v2.9.10), [QuickJS](https://bellard.org/quickjs/), [Python](https://www.python.org/), [pywebview](https://github.com/r0x0r/pywebview). Components retain their respective licenses. See the pinned download references and checksums in android/ and windows/build.ps1.
