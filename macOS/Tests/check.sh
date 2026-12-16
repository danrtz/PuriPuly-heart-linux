#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
APP="${1:?absolute path to PuriPuly Heart.app}"
OUT="${2:?absolute path to an empty validation directory}"
[[ "$APP" = /*.app && -x "$APP/Contents/MacOS/Heart" && "$OUT" = /* && ! -e "$OUT" ]]
mkdir -p "$OUT"
xcrun swiftc -swift-version 6 -parse-as-library -target arm64-apple-macos15.0 -module-cache-path "$OUT/modules" -whole-module-optimization Sources/Bridge.swift Sources/Audio.swift Tests/Native.swift -o "$OUT/native"
"$OUT/native"
mkdir -p "$OUT/release"
PURI_QA_DIR="$OUT/release" "$APP/Contents/MacOS/Heart" --validate-ui >"$OUT/release/check.log" 2>&1
test -s "$OUT/release/Startup.png"
test ! -e "$APP/Contents/Resources/Samples"
bash Tools/fixtures.sh "$OUT/fixtures"
TEST="$OUT/Fixtures.app"
cp -cR "$APP" "$TEST"
xcrun swiftc -D PURI_FIXTURES -swift-version 6 -parse-as-library -target arm64-apple-macos15.0 -module-cache-path "$OUT/modules" -whole-module-optimization Sources/*.swift Tests/Showcase.swift -o "$TEST/Contents/MacOS/Heart"
xattr -d com.apple.FinderInfo "$TEST" 2>/dev/null || true
codesign --force --sign - "$TEST"
PURI_QA_DIR="$OUT" "$TEST/Contents/MacOS/Heart" --validate-ui >"$OUT/check.log" 2>&1
cat "$OUT/check.log"
for expected in 'Fixture ja ' 'Fixture en ' 'Caption locked true' 'Transcript-only true' 'Recovered true' 'Wake true' 'Sleep true' 'Shared controls true' 'Private text true' 'Mandarin ["ní"' 'Korean ["annyeonghaseyo"'; do
    grep -Fq "$expected" "$OUT/check.log"
done
grep -qE '^Replies [1-3]' "$OUT/check.log"
if grep -qE 'Timeout|Missing window|Traceback|dropped a patch|Desktop failed' "$OUT/check.log"; then
    exit 1
fi
for name in Startup Dashboard Conversation Dark 'Dashboard Dark' Floating About Settings Readings Long Collapsed; do
    test -s "$OUT/$name.png"
done
