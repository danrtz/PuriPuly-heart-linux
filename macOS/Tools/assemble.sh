set -euo pipefail
cd "$(dirname "$0")/.."
W="${1:?provide staging directory}"
APP="${2:?provide application path}"
C="$APP/Contents"
R="$C/Resources"
E="$R/Engine"
mkdir -p "$C/MacOS" "$E" "$W/Heart.iconset"
mkdir -p "$R/Fonts"
cp ../src/puripuly_heart/data/fonts/NanumSquareRoundEB.ttf "$R/Fonts/"
cp Info.plist "$C/"
cp Engine/*.py Engine/requirements.txt "$E/"
cp ../LICENSE "$R/"
cp ../src/puripuly_heart/data/icons/icon.png "$R/Heart.png"
if [[ ! -d "$E/runtime" ]]; then
    cp -cR "$W/python/cpython-3.14.10-macos-aarch64-none" "$E/runtime"
    cp -cR "$W/models" "$E/models"
    for x in 16 32 128 256 512; do
        sips -z "$x" "$x" "$R/Heart.png" --out "$W/Heart.iconset/icon_${x}x${x}.png" >/dev/null
        sips -z "$((x*2))" "$((x*2))" "$R/Heart.png" --out "$W/Heart.iconset/icon_${x}x${x}@2x.png" >/dev/null
    done
    iconutil -c icns -o "$R/Heart.icns" "$W/Heart.iconset"
fi

mkdir -p "$E/src" "$E/libs" "$C/Helpers"
rsync -a --exclude=__pycache__ --exclude='data/models' ../src/puripuly_heart "$E/src/"
rsync -a --exclude=__pycache__ --exclude=bin "$W/libs/" "$E/libs/"
rsync -a Licenses "$R/"
HELPER="$C/Helpers/PuriPuly Heart.app"
if [[ ! -d "$HELPER" ]]; then
    cp -cR "$W/client/Flet.app" "$HELPER"
fi
PLIST="$HELPER/Contents/Info.plist"
plutil -replace CFBundleIdentifier -string app.puripuly.heart.macos.desktop "$PLIST"
plutil -replace CFBundleName -string 'PuriPuly Heart' "$PLIST"
plutil -replace CFBundleDisplayName -string 'PuriPuly Heart' "$PLIST"
plutil -remove CFBundleIconName "$PLIST" 2>/dev/null || true
cp "$R/Heart.icns" "$HELPER/Contents/Resources/AppIcon.icns"
xattr -d com.apple.FinderInfo "$HELPER" 2>/dev/null || true
while IFS= read -r -d '' binary; do
    if [[ "$(lipo -archs "$binary" 2>/dev/null || true)" == *x86_64* ]]; then
        lipo "$binary" -thin arm64 -output "$binary.arm64"
        mv "$binary.arm64" "$binary"
        chmod +x "$binary"
        codesign --force --sign - "$binary"
    fi
done < <(find "$HELPER/Contents" -type f -perm -100 -print0)
codesign --force --deep --sign - "$HELPER"
