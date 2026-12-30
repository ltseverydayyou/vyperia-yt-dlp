#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077
repo=$(cd "$(dirname "$0")" && pwd)
cache="${SDK_TOOLS:-$HOME/.cache/vyperia-rpc}"
keys="$HOME/.local/share/vyperia-yt-dlp/signing"
mkdir -p "$keys"
if [[ ! -s "$keys/key.p12" ]]; then
  python -c 'import secrets; print(secrets.token_hex(24))' > "$keys/pass"
  keytool -genkeypair -storetype PKCS12 -keystore "$keys/key.p12" -storepass:file "$keys/pass" -keyalg RSA -keysize 3072 -validity 10000 -alias vyperia -dname "CN=Vyperia Downloader" >/dev/null 2>&1
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/gen" "$tmp/classes" "$tmp/dex"
python "$repo/android/assets.py" "$tmp"
cp "$repo/shared/"{index.html,worker.py,updates.py} "$tmp/assets/"
aapt2 compile --dir "$repo/android/res" -o "$tmp/res.zip"
aapt2 link -I "$cache/android.jar" --manifest "$repo/android/AndroidManifest.xml" --min-sdk-version 29 --target-sdk-version 35 --version-code 2 --version-name 1.0 -A "$tmp/assets" --java "$tmp/gen" -o "$tmp/base.apk" -R "$tmp/res.zip"
find "$repo/android/src" "$tmp/gen" -name '*.java' -print0 | xargs -0 javac --release 17 -encoding UTF-8 -cp "$cache/android.jar" -d "$tmp/classes"
jar cf "$tmp/classes.jar" -C "$tmp/classes" .
java -cp "$cache/r8.jar" com.android.tools.r8.D8 --release --min-api 29 --lib "$cache/android.jar" --output "$tmp/dex" "$tmp/classes.jar"
python - "$tmp/base.apk" "$tmp/dex" "$tmp/lib" <<'PY'
import sys,pathlib,zipfile
with zipfile.ZipFile(sys.argv[1],"a",compression=zipfile.ZIP_DEFLATED) as z:
 for f in pathlib.Path(sys.argv[2]).glob("*.dex"):z.write(f,f.name)
 for f in pathlib.Path(sys.argv[3]).rglob("*.so"):z.write(f,"lib/"+str(f.relative_to(sys.argv[3])),compress_type=zipfile.ZIP_STORED)
PY
out="${1:-$repo/Vyperia-Android-arm64.apk}"
apksigner sign --ks "$keys/key.p12" --ks-pass "file:$keys/pass" --ks-key-alias vyperia --out "$tmp/signed.apk" "$tmp/base.apk"
apksigner verify "$tmp/signed.apk"
cp "$tmp/signed.apk" "$out"
sha256sum "$out"

