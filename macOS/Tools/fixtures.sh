set -eu
mkdir -p "$1"
say -v Kyoko -o "$1/ja.aiff" '今日はいい天気ですね。一緒に散歩しませんか？'
say -v Samantha -o "$1/en.aiff" 'Hello, it is nice to meet you. Do you want to explore this world together?'
for lang in en ja; do
    afconvert "$1/$lang.aiff" "$1/$lang.wav" -d LEI16@16000 -f WAVE -c 1
done
