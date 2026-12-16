# Mac feature and validation record

Tested locally on December 15, 2026 on the 16 GB Apple M2 Pro. All language content in these tests came from synthesized speech or scripted text. No live microphone, system audio stream, game chatbox, paid API or user credentials were used. VRChat, its wrapper, Steam, EAC and VRCVideoCacher were left unchanged.

The disk image passed checksum verification. Its mounted app passed deep, strict code signature verification. The loose app in the synced Documents folder passed normal deep verification and launched successfully. The file provider reapplied Finder metadata during testing, which made a strict check fail on an earlier loose copy. The disk image preserves the clean bundle.

The release startup screenshot shows the final dashboard. The other screenshots document the preceding offline integration run using controlled fixtures. A test source label and a typing hint on those captures differ from the release. The earlier welcome screen and all bundled demonstration recordings were removed. The final standalone build was relaunched, and its engine passed a separate four-turn run with external fixtures. The revised test harness compiled, but its entire GUI sequence was not repeated after the startup change.

## What works and what remains open

| Area | Implementation and evidence | Limits |
| --- | --- | --- |
| Launch and interface | The standalone arm64 app launched from Finder's normal launch path. A visible 1110 × 810 client and a Retina capture of the shared dashboard were observed. The release opens on the dashboard with no introductory flow. | The first launch of a newly signed 4.4 GiB bundle took roughly 20 seconds on this Mac before the client appeared. Full VoiceOver and multiple-display testing remain open. |
| Shared code | The original DashboardView, four control buttons, language selector, navigation, app shell, theme, font handling, About page and extracted history renderer run under Flet 1.1.4. The Mac controller handles translation, switching sources and native settings. | The conversation layout uses a Mac-specific Flet view. The Windows and Linux agent tools, provider setup flows and platform-specific settings are outside the implemented subset. Some Flet bindings use internal APIs. |
| Capture | The host found the active Obelisk playback process via Core Audio metadata. The mic and process tap have separate input paths and speech gates. Synthetic PCM switched between 48 kHz stereo, 44.1 kHz stereo and 16 kHz mono, producing exactly 48,000 samples across three seconds. | No permission grant, device hot-plug or simultaneous live recording was attempted. Process identity does not confirm audible stream contents or separation of game speech from music. |
| Speech and translation | Synthetic English and Japanese passed through the real Silero gate, MLX Whisper Small and Qwen3 inference in both directions. Transcript-only mode and private typed input passed. Local models are included. | Quality varies. Other languages have no full speech benchmark. The optional OpenAI live-text path, payment behavior and Keychain read/write were not exercised. There is no cloud speech recognition, secondary translation target, automatic language detection or full Windows/Linux provider matrix here. |
| Reading guides | Linux contextual Japanese logic, including counter and surname changes, is called directly. Japanese ruby, Mandarin pinyin and Korean romanization appeared in test output. All 35 choices in the shared language list map to Whisper codes. Both Chinese options use `zh` for recognition. | The script of recognized Chinese is model-dependent. There is no separate neural reading model in the Mac bundle. Reading errors are possible. |
| Conversation Assist | The actual Linux implementation from [PR 11](https://github.com/danrtz/PuriPuly-heart-linux/pull/11) and [PR 13](https://github.com/danrtz/PuriPuly-heart-linux/pull/13), plus the subsequent [documentation merge](https://github.com/danrtz/PuriPuly-heart-linux/pull/12), is retained. The worker uses its context, profile, tone, response filtering, follow-up timing, recent examples and proficiency logic. Two suggestions appeared in the app, an explanation was returned and Easier changed the Japanese session level to −1. | MLX replaces the Linux model process. Output differs. Some Japanese learning tips are curated locally. The app provides one peer channel with no separate live speaker diarization. Automatic calibration depends on matching distinct replies in the appropriate spoken source language. |
| Captions and history | The native window rendered both lines at the same point size with reading guides and a private Assist area. Window visibility and lock state passed. History scrolling, collapse, long captions, shared theme switching and native settings were rendered. | Physical drag, edge resize, pointer pass-through, game fullscreen layering and readability during play remain manual checks. |
| Recovery | The app terminated its own test inference process, started a new one and translated another line. The sleep and wake handlers stopped audio, left sending off and restored readiness. | The deliberate worker kill produced a Python resource-tracker warning about cleanup of one semaphore. The Mac did not undergo an actual sleep cycle. Device-loss recovery and sustained load with live input remain unverified. |
| VRChat | Safety checks, message splitting, packet layout and delivery to an isolated FEX receiver passed. Only translated live self-microphone output carrying the current authorization token can enter the send queue. | A private receiver cannot validate the game's OSC configuration or chatbox. No game message was sent. No inbound avatar controls or relay were installed. |
| Headsets | The retained Linux code includes OpenXR-specific work. This build targets the native desktop caption window. | A Mac desktop window is no guarantee of a headset overlay. Headset runtime integration, controller input and headset performance have not been validated. |

## Integration observations

Core Audio listed object 235, PID 71224, as an active input and output process in the running session. Its executable ended in `/obelisk-apps/VRChat/VRChat.app/Contents/MacOS/wsd`. Those numbers belonged to one launch. The app resolves the path again as processes change. A tap targets the output membership of that process, leaving playback unmuted. The microphone uses AVAudioEngine and the Mac default input device. Both convert to single-channel 16 kHz floats. The system does not separate guest voices, music and sound effects within that mix.

[Apple's process-tap documentation](https://developer.apple.com/documentation/coreaudio/capturing-system-audio-with-core-audio-taps) informed the choice of a direct process tap. [ScreenCaptureKit](https://developer.apple.com/documentation/screencapturekit/capturing-screen-content-in-macos) was considered for application-scoped audio. The running wrapper exposed a process object, so the implementation requires no display stream or broad mix fallback. No live stream test was authorized.

For networking, a standalone x86-64 Linux executable ran through the installed Voile FEX engine with a separate read-only guest root. It bound only an ephemeral IPv4 loopback port. A Mac UDP socket received its exact 28-byte probe back. The native sender then delivered a 40-byte `/chatbox/input` packet with types `,sTF` byte-for-byte to a fresh isolated receiver. The repeat used ports 63070 and 49996. Neither 9000 nor 9001 was probed with a message. No listener was observed on those default ports in the earlier game session. This supports direct loopback for the tested FEX setup. The actual Wine and VRChat receiving endpoint still requires a separate permitted test. See the [VRChat OSC overview](https://docs.vrchat.com/docs/osc-overview).

The OSC gate rejected disabled output, expired tokens, peer speech, typed text, fixtures, explanations and suggested replies. Long Unicode messages were split at grapheme boundaries within 144 UTF-16 units per datagram. Audio and sending start off. A phrase already underway when sending is enabled has no matching authorization token. UDP has no delivery acknowledgment from the game.

## Local performance

[Per-turn data](Benchmarks.csv) covers 64 timed translations. Each row below summarizes the same eight short alternating Japanese and English lines. Each was run once alone and once while real Assist generation was in progress, alternating order. The active run interrupted the background generator after 400 ms and submitted foreground translation. Every one of the 32 background tasks was preempted. Cancellation is cooperative at a token or prefill checkpoint. In-flight Metal work can still take time.

| Context and model | Median off | Median active | Slowest off / active | Peak MLX | Worker CPU | System GPU | Pressure |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Obelisk processes present, early prompt, 1.7B | 501 ms | 524 ms | 868 / 603 ms | 1.64 GiB | 36.9% | 92% | 2 |
| Obelisk processes present, early prompt, 4B | 1,368 ms | 1,649 ms | 2,858 / 2,720 ms | 2.87 GiB | 23.1% | 69% | 2 |
| No game processes observed, revised prompt, 1.7B | 172 ms | 182 ms | 265 / 329 ms | 1.68 GiB | 35.9% | 90% | 1 |
| No game processes observed, revised prompt, 4B | 371 ms | 428 ms | 702 / 568 ms | 2.89 GiB | 21.2% | 91% | 2 |

These are warm foreground translation times only. They exclude speech endpointing, audio conversion, ASR, reading annotation and display. In the last 4B run, the first recognition took 1,408 ms and the three later calls took 237, 190 and 196 ms. With the current gate, twelve 512-sample quiet frames at 16 kHz add about 384 ms after speech. The app starts each model on demand and serializes MLX calls. It checks for cancellation every generated token and every 32 tokens of Assist prompt ingestion. It caps the MLX allocator cache at 96 MiB and the pending speech queue at six segments.

CPU and GPU are sampled medians during paired runs. CPU comes from the worker's `ps` percentage, where 100% is roughly one CPU core. GPU utilization is system-wide from IOAccelerator. Peak allocation is MLX's reported peak with Whisper and one language model, excluding other app processes, dictionaries and other system memory. Pressure is the raw macOS level, with 1 normal and 2 warning. The host already had substantial swap use in the game runs. Aggregate CPU of observed Obelisk-related processes changed from a median 107.9% to 41.8% between those two runs. The game processes were no longer present in the later runs. The test did not close or reopen the game. The workload and translation prompt changed, so these results cannot quantify an FPS change or isolate game overhead. No FPS, frame-time or headset measurement was obtained.

The 1.7B model was faster and sometimes changed the speaker's meaning, including a question about weekend plans. The revised prompt improved some VRChat terms. The 4B model still produced occasional incorrect characters in Japanese. Check important translations before sharing.

## Reproduce

From the repository root, use the build paths in the [Mac README](README.md). The fixture checks need the Samantha and Kyoko Mac voices. The release includes no sample screens or generated voice files. The script starts the release with capture disabled for its initial screenshot, then compiles a separate test executable into a temporary copy for synthetic speech and worker recovery. It does not send OSC to a game or use the cloud.

```bash
bash macOS/Tests/check.sh "$app" "$build_root/checks"
export PYTHONPATH="$app/Contents/Resources/Engine:$app/Contents/Resources/Engine/libs:$app/Contents/Resources/Engine/src"
export PYTHONDONTWRITEBYTECODE=1
python_heart="$app/Contents/Resources/Engine/runtime/bin/python3.14"
PURI_SIZE=compact "$python_heart" macOS/Tests/benchmark.py "$build_root/checks/fixtures"
PURI_SIZE=dialogue "$python_heart" macOS/Tests/benchmark.py "$build_root/checks/fixtures"
```

For the isolated UDP test only, use a fresh guest root with a static PIE receiver built using Zig's musl target. The script identifies the installed Voile path and never opens the VRChat prefix.

```bash
mkdir "$build_root/receiver-root"
zig cc -target x86_64-linux-musl -static -fPIE -pie -Os macOS/Tests/receiver.c -o "$build_root/receiver-root/receiver"
python3 macOS/Tests/voile.py "$build_root/receiver-root" "$build_root/checks/native"
```

For the inherited regression suite, run the following in a separate shell from the repository root. The Linux display tests need python-xlib even on a Mac. The selected suite passed **475 tests** with 974 dependency deprecation warnings. The full Windows and Linux platform suites were not run.

```bash
uv sync --frozen --extra dev --no-install-project --no-install-package flet-desktop
uv pip install --python .venv/bin/python python-xlib==0.33
PYTHONPATH="$PWD/src" .venv/bin/python -m pytest -o addopts='' -q \
  tests/core/{test_conversation_assist,test_furigana,test_reading_service,test_neural_readings,test_silero_vad_onnx,test_vad_gating,test_vad_bundled,test_caption_pronunciation}.py \
  tests/ui/{test_agent_chat_view,test_window_appearance,test_linux_desktop_overlay}.py
```
