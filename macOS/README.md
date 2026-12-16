# PuriPuly Heart for Mac

An Apple Silicon desktop port of PuriPuly Heart 2.14.0. The main window uses the project's Python and Flet interface. The Mac host handles audio, permissions, the menu bar, Keychain and the floating window. Run it directly on macOS, outside Obelisk.

[Build from source](#build-from-source) · [Settings and usage](#use-it) · [Validation](Validation.md) · [Linux branch](https://github.com/danrtz/PuriPuly-heart-ports/tree/linux-port)

![PuriPuly Heart on macOS with English and Japanese selected](Dashboard.png)

**Open PuriPuly Heart.app** to go directly to the same TALK, LISTEN, TRANS and CAPTIONS dashboard as the other desktop versions. You can type a private translation right away. The first translation loads the models. No sign-in, Python installation, model download or server is required to run the built app.

This build targets macOS 15 or later on Apple Silicon. It was tested locally on one M2 Pro. It is ad hoc signed for local testing. It has no Developer ID signature or notarization. See [test results and limitations](Validation.md) before using live audio or sending anything.

This branch distributes the source. Build the app locally and copy **PuriPuly Heart.app** to Applications before granting recording permissions.

## Use it

- **TALK** toggles the default Mac microphone. **LISTEN** toggles application playback. Both start off. Each language row has its own input and output. The upper row defaults to English → Japanese and the lower one to Japanese → English. Click a language to change it.
- **TRANS** switches translation on and off. The dashboard presents the transcript, then its translation, in the same space as the other desktop versions. Type in the display card for a private local translation.
- **CAPTIONS** opens a floating window. Drag its top handle, resize an edge or use the lock for click-through. Unlock it from the heart menu or the dashboard. Use **Settings → Appearance** for size, language guides, light, dark and system appearance.
- **Conversation** is the speech bubble in the bottom bar. Each pair uses equal text sizes. Scroll back through up to 200 turns or collapse the history to the newest pair. The trash icon clears the session history and resets conversation context.
- **Conversation Assist** is opt-in. Use the panel or **Settings → Assist**. Set a tone, proficiency and optional interests. Use **Explain** for a phrase or **Easier** and **Harder** to adjust adaptive mode. The chevron collapses the panel. The floating window has a separate collapse control. Suggestions and explanations are private. Some turns intentionally produce no suggestion.
- **Settings** opens from the gear, the heart menu or Command-comma. **Audio** selects the application. Auto follows the active VRChat wrapper ending in `/VRChat.app/Contents/MacOS/wsd`. Other options show active playback processes. Stop audio before changing the selection. A missing source leaves the app waiting. No desktop-wide mix is substituted.
- **Translation** selects Qwen3 4B for better quality or 1.7B for lower memory use. The default is 4B. Start with 1.7B if the game is already using most of the Mac's memory. A model change restarts the worker. Whisper Small stays local in both modes.
- **VRChat** is off by default. Enabling **Send my translated speech** requires a second confirmation. Enable OSC in the game separately only when you want to send. The destination is IPv4 loopback and the configured receiving port, initially 9000. Stopping the microphone or translation disables sending. The switch is never saved. A successful UDP write cannot confirm display in the game.

macOS requests access when you start a source. If you decline, open **System Settings → Privacy & Security** and check **Microphone** or **Screen & System Audio Recording**. Depending on the macOS release, the latter may list system audio separately. Quit and reopen the app after changing permissions if macOS requests it. The gear's Audio section links to these settings. No microphone or system audio access is needed to type.

## Privacy and recovery

The app keeps audio buffers and history in memory. The engine receives local PCM through a pipe. The UI talks to its bundled client over a private Unix socket. Preferences, including up to 200 characters of optional interests, are stored in plain text in local user defaults. Adaptive adjustments last for the session. API keys are saved in macOS Keychain only when you choose Save. Enabling OpenAI for a session sends live transcripts from **both** channels to GPT-4.1 mini for translation and can incur charges. Audio, typed translations, explanations and Assist inference stay local. On a cloud translation failure, the worker tries the local model.

The Mac host checks the selected audio process, default devices and frame arrival. It retries stalled audio and restarts the worker after a crash or timeout. It stops audio and disarms chatbox output for sleep. After wake, start your sources again. After repeated failures, use **Settings → Translation → Restart engine**. Incorrect recognition, mistranslation and misattribution are possible, particularly with music, overlapping voices or microphone bleed. Use headphones and review captions before enabling chatbox output.

## Build from source

Use an arm64 Mac with the Xcode command line tools and Swift 6, plus `uv`. A first build needs network access to Python packages, the pinned Flet release and three model snapshots. Keep staging and signing outside cloud-synced folders. The build needs an unused destination.

```bash
git clone --branch macos-port https://github.com/danrtz/PuriPuly-heart-ports.git
cd PuriPuly-heart-ports
build_root="$(mktemp -d /private/tmp/PuriPuly.XXXXXXXX)"
app="$build_root/PuriPuly Heart.app"
bash macOS/Tools/build.sh "$build_root/stage" "$app"
open -R "$app"
```

The script installs a private CPython 3.14.10 runtime, stages the locked subset of Python packages, verifies the model artifacts against pinned revisions and checks the Flet archive's SHA-256. It moves the MLX Whisper word-timing import into its optional branch in the staged package. The app does not request word timestamps. This avoids shipping Torch, SciPy, Numba and LLVM just for that optional path. It builds arm64 Swift, selects native arm64 slices from the desktop client and signs and verifies the bundle. Move the completed bundle to a stable location before granting recording permissions. Keep the app intact when copying it. A file provider can add Finder metadata that interferes with strict signature checks after copying.

## Reuse and updates

The [shared fork](https://github.com/danrtz/PuriPuly-heart-ports) uses `linux-port` as its default branch. The `macos-port` branch includes [upstream dev](https://github.com/kapitalismho/PuriPuly-heart/tree/dev) through `dcbcee17` and [Linux](https://github.com/danrtz/PuriPuly-heart-ports/tree/linux-port) through `84fe7f8e`. Merge `69e1cdcc` preserved both histories.

- [Engine/display.py](Engine/display.py) mounts the shared dashboard, shell, language selection, navigation, fonts, theme, About view and caption renderer. The conversation layout is adapted for the Mac host. [Settings](Sources/Settings.swift) and [floating captions](Sources/Caption.swift) use native Mac windows. There is one dashboard implementation.
- [Engine/heart.py](Engine/heart.py) uses the Linux speech gate, reading converters and Conversation Assist. It replaces the Linux inference transport with MLX. The worker shares a single selected Qwen model between translation and replies. The two model sizes are bundled so changing quality needs no download.
- [Studio](Sources/Studio.swift) owns session state. [Bridge](Sources/Bridge.swift) owns the process pipes, credential operations and outgoing OSC checks. [Audio](Sources/Audio.swift) isolates Core Audio taps and AVAudioEngine.
- When updating, fetch this fork and the original project. Review upstream and Linux changes on the Mac branch before merging. Recheck [Flet integration](Engine/display.py), especially its private socket-server entry point and dashboard callbacks. Update the Flet Python pins, desktop archive and checksum together. Rerun [validation](Validation.md) after any changes to language identifiers, model adapters, Assist events, or the shared controls. Changes are inherited through merges and still need testing.

## Credits

PuriPuly Heart is by salee and the original contributors. Linux implementation and improvements come from danrtz and the contributors credited in the retained history. See the [AGPL-3.0-or-later license](../LICENSE), [project notices](../src/puripuly_heart/data/THIRD_PARTY_NOTICES.txt), and [additional license texts](Licenses). The bundle includes those notices, package metadata, Flutter notices and model cards. The [model manifest](Tools/models.py) identifies the exact MLX Community conversions of OpenAI Whisper and Qwen3. Check the licenses of bundled dependencies and model weights before redistributing a binary build.

The shared root README covers both ports. The inherited platform manuals describe the Windows and Linux builds. The Mac entry point, permissions and inference differ from `docs/architecture.md`, `PRIVACY.md` and `docs/cli.md`. The Mac test and outbound-only OSC paths differ from `docs/verification.md` and `docs/vrchat-osc.md`. Use this README and the [Mac validation record](Validation.md) for this branch.
