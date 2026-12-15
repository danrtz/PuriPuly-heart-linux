set -euo pipefail
cd "$(dirname "$0")/.."
W="${1:?provide staging directory}"
APP="${2:?provide application path}"
C="$APP/Contents"
R="$C/Resources"
E="$R/Engine"
mkdir -p "$C/MacOS" "$R/Samples" "$E" "$W/Heart.iconset"
mkdir -p "$R/Fonts"
cp ../src/puripuly_heart/data/fonts/NanumSquareRoundEB.ttf "$R/Fonts/"
cp Info.plist "$C/"
cp Engine/{heart.py,requirements.txt} "$E/"
cp ../LICENSE "$R/"
cp ../src/puripuly_heart/data/icons/icon.png "$R/Heart.png"
if [[ ! -d "$E/runtime" ]]; then
    cp -cR "$W/python/cpython-3.14.10-macos-aarch64-none" "$E/runtime"
    cp -cR "$W/libs" "$E/libs"
    cp -cR "$W/models" "$E/models"
    mkdir -p "$E/src"
    rsync -a --exclude=__pycache__ --exclude='data/fonts' --exclude='data/models' --exclude='data/pictures' ../src/puripuly_heart "$E/src/"
    cp "$W/fixtures/"*.wav "$R/Samples/"
    for x in 16 32 128 256 512; do
        sips -z "$x" "$x" "$R/Heart.png" --out "$W/Heart.iconset/icon_${x}x${x}.png" >/dev/null
        sips -z "$((x*2))" "$((x*2))" "$R/Heart.png" --out "$W/Heart.iconset/icon_${x}x${x}@2x.png" >/dev/null
    done
    iconutil -c icns -o "$R/Heart.icns" "$W/Heart.iconset"
fi
