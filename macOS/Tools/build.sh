#!/bin/bash
set -euo pipefail
[[ "$(uname -m)" == arm64 && "$(uname -s)" == Darwin ]] || { echo 'Use macOS on Apple Silicon.' >&2; exit 1; }
W="${1:?pass an absolute staging path}"
APP="${2:?pass an absolute destination ending in .app}"
[[ "$W" = /* && "$APP" = /*.app && ! -e "$APP" ]] || { echo 'Use absolute paths and an unused app destination.' >&2; exit 1; }
cd "$(dirname "$0")/.."
mkdir -p "$W/client"
export UV_CACHE_DIR="$W/cache" UV_PYTHON_INSTALL_DIR="$W/python"
uv python install --no-bin 3.14.10
PY="$W/python/cpython-3.14.10-macos-aarch64-none/bin/python3.14"
uv pip install --no-config --python "$PY" --target "$W/libs" --no-deps --link-mode copy -r Engine/requirements.txt
"$PY" -I - "$W/libs/mlx_whisper/transcribe.py" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = "from .timing import add_word_timestamps"
if "\n" + old + "\n" in s:
    s = s.replace("\n" + old + "\n", "\n").replace(
        "                if word_timestamps:\n", "                if word_timestamps:\n                    " + old + "\n"
    )
    assert "                    " + old in s
    p.write_text(s)
PY
"$PY" Tools/models.py "$W/models"
CLIENT="$W/flet-macos.tar.gz"
if [[ ! -e "$CLIENT" ]]; then
    curl -fLsS --retry 3 https://github.com/flet-dev/flet/releases/download/v1.1.4/flet-macos.tar.gz -o "$CLIENT"
fi
echo "02b5bc03b0bc7d4437847bc3199c250e6a926e006367ed8f44109244d476716d  $CLIENT" | shasum -a 256 -c -
tar -xzf "$CLIENT" -C "$W/client"
bash Tools/assemble.sh "$W" "$APP"
xcrun swiftc -swift-version 6 -parse-as-library -target arm64-apple-macos15.0 -module-cache-path "$W/modules" -O -whole-module-optimization Sources/*.swift -o "$APP/Contents/MacOS/Heart"
xattr -d com.apple.FinderInfo "$APP" 2>/dev/null || true
codesign --force --sign - "$APP"
codesign --verify --strict --deep "$APP"
echo "Built $APP"
