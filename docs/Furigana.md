# Japanese furigana

For the multilingual option in 2.14.0, open **Settings → Overlay → Reading Guides**. Select Japanese furigana, Korean romanization or Mandarin pinyin. The Japanese guide downloads a dictionary on first use.

Both Japanese options check word boundaries before adjusting common dates, times, counters and nationality suffixes. The rules cover selected expressions with small numbers in kanji or digits, weekday names and common compounds. For example, 三泊 reads さんぱく and 六件 reads ろっけん. The tokenizer’s surname tag helps distinguish 武田家 (たけだけ) from 私の家 (わたしのいえ). These rules work offline without an additional model. They also distinguish a polite reference to a person (日本の方ですか) from a comparison (日本の方が好き). Casual captions prefer わたし for the pronoun 私. Context helps distinguish people from comparisons (参加者の方 versus 朝の方が早い) and dates from durations (３月１日 versus １日中). Readings can still be ambiguous, especially for names, dates versus durations, and quantities versus fractions.

**Mandarin pinyin** shows a pronunciation guide for speech. It recognizes selected Traditional Chinese spellings and uses nearby words for readings such as 得 and 地. It also handles common neutral syllables, 一 and 不, and [third-tone changes](https://www.open.edu/openlearn/mod/oucontent/view.php?id=108700&section=2.1). For example, 你好 shows ní hǎo, while 你，好 keeps nǐ and hǎo separate. Rhythm can change the grouping of longer sequences. The guide estimates that grouping from written words and punctuation.

**Korean romanization** accepts composed and decomposed Hangul. It uses [Revised Romanization](https://www.korean.go.kr/front_eng/roman/roman_01.do) with additional rules for selected compounds, verb endings and administrative names. For example, 신문로 gives sinmunno and 인왕리 gives inwang-ri. Speakers may pronounce loanwords differently, and the list of place names is limited.

All three guides preserve the original text and caption positions. Proper names and ambiguous word boundaries can still produce wrong readings.

## Existing Linux option

Enable **Japanese Furigana** in Settings → Overlay. It is off by default and persists across restarts. The CLI setting is `overlay.furigana.enabled`.

Japanese original captions and Japanese translations keep their normal text. The local tokenizer supplies hiragana readings, which the desktop and Linux VR renderers place below the corresponding kanji words. The Agent Chat history view uses the same setting for both Japanese originals and translations, including messages already in the session. Kana endings stay outside the annotated kanji: 食べる gets た under 食. English captions are unchanged. Readings are presentation metadata; they do not alter translation input, stored conversation text or VRChat chatbox messages.

Remove any custom “hiragana only” translation-prompt section if you want translated Japanese to contain kanji. The app cannot add kanji back to text that a model already returned entirely in hiragana.

Readings use fugashi 1.5.2 and UniDic-lite 1.0.8 locally. There is no extra model request or network lookup. The bounded cache retains up to 512 caption/language pairs in memory, and conversion is run outside the application event loop. A dictionary failure preserves the caption and marks its kanji with ？ instead of breaking output. Unknown readings use the same marker.

This guarantees that Japanese captions go through the annotation stage while enabled. Dictionary readings can still be wrong for names or ambiguous words. A reading-correction editor is not included. Hiragana and katakana without kanji do not need annotations.

Both caption renderers reserve space below the base characters, wrap between annotation units, and preserve the normal caption lifetime. Readings use 72% of the base-character size, roughly 50% larger than the initial implementation. The desktop renderer scales the characters to fit the existing caption regions; use the desktop caption size or VR text-size control to enlarge the whole caption. History readings are at least 15 logical pixels and wrap without truncating the conversation. History reuses unchanged message controls. Linux VR rendering retains the existing caption colors and calibration.

Validation uses generated captions, the actual desktop rendering controls, native image renders, serialization and presenter tests, restart persistence, and isolated GPU recognition/translation probes. Synthetic rendering is not a headset visibility check.

## Original 2.10.0 validation

The initial Linux furigana integration was based on upstream dev `005bb36a` (2.10.0), with the fork's prior changes retained. Final Python validation passed 11,446 tests, with 97 integration/platform-gated skips. An earlier four-worker run hit an existing one-second SmartTurn preload timeout; that test passed alone and the complete two-worker rerun passed. Native validation passed 224 overlay tests and 11 ASR-worker tests. Ruff, Black, dependency-lock validation and TypeScript checking also completed.

Real local GPU probes produced authoritative speech-recognition finals for both channels and a synthetic Gemma translation, using the existing Qwen 1.7B Q6 and Gemma E4B Q4 models. These probes do not record the microphone or publish to VRChat. They verify inference and cleanup, not recognition accuracy. The GUI setting was rendered and toggled, the reading placement was inspected in desktop/native renders, and the saved setting survived a real host restart.

The history/readability follow-up passed 349 affected Python checks and all 224 native overlay checks. Generated conversation-history, desktop and native previews were inspected for reading placement and wrapping. The full Python suite above belongs to the initial integration; it was not rerun for this presentation-only follow-up.

## Offline reading corrections

Both Japanese paths use the preceding token, current spelling and dictionary reading to distinguish compounds such as 与那国島. The training script requires at least six observations with 98% agreement and keeps the first token's reading intact. Titles and personal names can have several valid readings.

For Mandarin, the model checks either immediate neighbor of a marked character. It requires three unanimous examples per context or 95% agreement over at least 100 examples for a character default. Conflicting predictions keep the existing reading. The model skips nondefault dictionary readings and leaves 一, 不, 个, 得 and 地 to the existing rules. Traditional spelling conversion is selective.

For Korean, agreeing phonetic Hangul entries identify where to insert ㄴ in compounds such as 물엿 and 수학여행. The lookup also recognizes selected trailing particles and combinations such as 에서는. Romanization still comes from ko_pron. Names and alternate pronunciations can differ.

The three tables are loaded independently on first use. Missing files fall back to the usual rules. No recordings, network access, additional inference service or GPU allocation are needed for these lookups.

### Rebuilding the tables

Run `python scripts/train_reading_guides.py /path/to/inputs` from the repository root with the Linux reading dependencies. The script overwrites the three packaged JSON files. Inputs and SHA-256 hashes for this revision follow. Public exports may change, especially Kaikki. See the packaged third-party notices for attribution.

- `shosi.part` is bytes 0–33554431 of the [NDL title archive](https://lab.ndl.go.jp/dataset/huriganacorpus/shosi_dataset.zip). Only complete members are used. `ee83ffc06a1f2a27c6a1864f09bef07d8f9bb17d34a2895387e714f97b2d9b82`
- `errata.txt` is the [NDL correction list](https://lab.ndl.go.jp/dataset/huriganacorpus/2026_shosi_dataset_errata.txt). `6327f8ab50382dbc40bdf1575e6361dde4c521fcd9d1bbe5b0aa87dad5f4d712`
- [train.sent](https://raw.githubusercontent.com/kakaobrain/g2pM/master/data/train.sent) `6029a6881e97e79163d0e66879e8c47eb83b6a4e208b3f5622ed2029a160dc39`
- [train.lb](https://raw.githubusercontent.com/kakaobrain/g2pM/master/data/train.lb) `4476a4cf96046f41e1d826318322f583f39c88fd141604135c6484e36f63c616`
- [korean.jsonl](https://kaikki.org/dictionary/Korean/kaikki.org-dictionary-Korean.jsonl) `c160b1dadd49b14109c2c1a29a616cc44064a738f91d2b98c1cdf457b90fde7f`

## Optional Japanese neural readings

After installing this Linux version, run `.venv/bin/python scripts/linux/install-neural-readings.py` from the checkout and restart the app. Enable either Japanese reading option. The installer downloads about 112 MB from the [Yomikata ONNX export](https://huggingface.co/sevenc-nanashi/yomikata-onnx/tree/ab4c0856eddfb143d7ba0b8bd79d259cd5f10360) and checks each file against its pinned SHA-256. See [Yomikata](https://github.com/passaglia/yomikata) and the [export notices](https://huggingface.co/sevenc-nanashi/yomikata-onnx/blob/main/NOTICE.md). To disable it, move the printed `yomikata-v1` directory out of the app's models folder and restart. The default location on Linux is `~/.config/puripuly-heart/models/yomikata-v1`.

The model supports 130 ambiguous spellings such as 表 and 今日. It does not resolve every ambiguity, including 方 and 行って. Both Japanese converters use existing dictionary tokens. A Japanese run with surrounding context and eligible words triggers one CPU pass, even with several targets. Mixed-language captions can have separate Japanese runs. The first eligible run loads the model. Subsequent calls can reuse the last 128 token sequences and target positions in memory. Caption processing sends no text to a server.

Only labels matching the original spelling with a softmax score of at least 0.95 can replace a reading. That score does not guarantee accuracy. Existing rule changes, unsupported words and inputs exceeding 128 model tokens including the two boundary markers keep their usual readings. Missing assets leave the normal converter active. If verification or inference fails, restart after repairing the model files.

## Compact Japanese context model

The Linux fork includes a 103 KiB model for five decisions involving 方, 行っ, 川, 実 and 空. Both Japanese paths apply it after dictionary and rule corrections. It scores neighboring characters on CPU using eight hidden units per decision with quantized input weights. The prediction can change only the specified reading pair, preserving the original span. River names in particular can have exceptions. Missing weights leave dictionary and rule results available. No model download or additional service is required. The larger Yomikata option above can still be used separately for its supported words.

### Reproducing the compact weights

From the checkout, with the project installed and NumPy and SciPy available, run `OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/ja_context/train.py /path/to/aozora_dataset.zip`. This rebuilds `src/puripuly_heart/data/ja_context.json.gz`. The trainer checks the [NDL Aozora archive](https://lab.ndl.go.jp/dataset/huriganacorpus/aozora_dataset.zip) digest. The reference run used NumPy 2.5.1 and SciPy 1.18.0.

Training combines [National Diet Library Aozora annotations](https://github.com/ndl-lab/huriganacorpus-aozora), synthetic contrastive phrases in `frames.txt` and 484 synthetic examples in `labels.tsv`. For each frame the header gives the target character and binary label, followed by lists of left and right contexts to combine. The TSV stores the character, left and right contexts and a label. A positive label favors the second reading in PAIRS. The TSV was filtered from 500 generated examples using local [Jasmine Yomi 0.8B Q4_K_M](https://huggingface.co/pakutoma/jasmine-yomi-0.8b-GGUF) predictions and expected readings. Jasmine is unnecessary for rebuilding or inference.

The training examples include literary language and constructed phrases. They do not measure live accuracy. The Kyoto benchmark informed model selection and thresholds. Use separate checks for generalization.
