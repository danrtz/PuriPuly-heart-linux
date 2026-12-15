# PuriPuly Heart on Linux

This fork ports [kapitalismho/PuriPuly-heart](https://github.com/kapitalismho/PuriPuly-heart) to native Linux while keeping its interface, translation providers, conversation routing and settings model. The `linux-port` branch tracks upstream `c31b9068` (2.14.0).

The original project and this derivative are licensed under **AGPL-3.0-or-later**. Original attribution, licenses and third-party notices remain in the repository. This is an independent fork, not an official upstream Linux release.

## Requirements

The current installation targets **x86-64 Linux and Python 3.14**. It has been tested on Arch Linux with Hyprland, PipeWire, a Ryzen 7 9800X3D and a Radeon RX 7900 XT using Mesa RADV. Other distributions must provide equivalent libraries; they have not been verified here.

For an Arch desktop already using PipeWire:

```sh
sudo pacman -S --needed python python-pip base-devel rust cmake ninja pkgconf \
  shaderc vulkan-headers vulkan-icd-loader spirv-headers cairo pango openxr \
  libpulse portaudio gtk3 gtk-layer-shell fontconfig libsecret xdg-utils wl-clipboard xorg-xwayland \
  noto-fonts noto-fonts-cjk
```

Run the existing PipeWire PulseAudio compatibility service (`pipewire-pulse`) or a PulseAudio server. The capture adapter uses `pactl` and `parec` from `libpulse`; it does not change the server sample rate or global audio routing. Keep the Vulkan driver appropriate to your GPU installed. The package list does not install or replace a graphics driver.

A Secret Service provider, such as GNOME Keyring or a compatible KWallet service, supplies encrypted account storage. Unlock the keyring normally in your desktop session. Headset subtitles require WiVRn or Monado with `XR_EXTX_overlay` and `XR_KHR_vulkan_enable2` support.

## Install

Keep the checkout in a permanent location. From its root:

```sh
scripts/linux/install-user.sh
```

The installer creates or reuses `.venv`, installs the Python application into it, builds the native ASR worker, Kanaria Japanese worker and VR overlay, downloads the pinned Linux llama.cpp runtimes, and adds user launchers and an application-menu entry. It does not require root after system prerequisites are installed. It does not overwrite application settings, enable autostart or download speech/translation models.

The build uses four jobs by default. Set `CARGO_BUILD_JOBS` to change this. Set `PURIPULY_SYSTEM_PYTHON` when the Python 3.14 executable has a different name.

The launchers use this checkout directly:

- `~/.local/bin/puripuly-heart`: graphical application.
- `~/.local/bin/puripuly`: JSON command-line control.
- `${XDG_DATA_HOME:-~/.local/share}/applications/puripuly-heart.desktop`: menu entry.

Moving or deleting the checkout breaks those launchers. Rerun the installer after moving it. If native builds already exist, `scripts/linux/install-user.sh --skip-native` refreshes Python dependencies and launchers without rebuilding them. An unrelated executable with the same launcher name is not overwritten.

To rebuild native components separately:

```sh
scripts/linux/build-native.sh
```

GPU ASR uses `transcribe.cpp` revision `fcdf11ce393741db1bf7a84c9d3b6d74c6684866` with Vulkan. The script disables its automatic system BLAS dependency because the upstream Rust bindings do not link that optional library correctly on Linux. Vulkan acceleration remains enabled. Upstream dynamic-backend DLL packaging is enabled only on Windows; the Linux worker retains its statically linked inference backend.

Local translation uses official llama.cpp **b12774**, matching the upstream runtime pin, Linux CPU and Vulkan archives. Download sizes and SHA-256 digests are pinned and checked before extraction. The preparation command can also run independently:

```sh
.venv/bin/python -m puripuly_heart.release_evidence.linux_managed_gemma_distribution
```

Runtime files are staged under `build/asr_worker`, `build/kanaria_asr_worker`, `build/desktop`, `build/overlay` and `build/llama.cpp/llama.cpp-b12774`. Neither Windows executables nor Wine are used by the Linux application.

## First use

Open **PuriPuly Heart** from your application menu. Choose your microphone and playback source in Audio settings. The default microphone is resolved when capture starts, so after connecting a VR headset and making it the system default, restart TALK or the microphone test to use it. Named device selections retain stable PipeWire/PulseAudio IDs across application restarts. For English/Japanese conversations, select English as your language and Japanese as the other language, then choose speech-recognition and translation providers.

Local Qwen speech recognition and local Gemma translation work without an online translation account after their model downloads complete. The tested models are approximately:

| Model | Download |
| --- | ---: |
| CPU Auto | See the current model manager for its language-specific models; retired CPU Qwen assets are not selected |
| Qwen3-ASR 1.7B Q6_K, Vulkan | 1.69 GB |
| Gemma 4 E4B Q4 plus MTP draft model | 4.28 GB |

Each model follows the upstream pinned revision and integrity manifest. Downloads show progress and are installed separately from the source checkout. With default paths, settings, models and logs are stored under `~/.config/puripuly-heart`; `XDG_CONFIG_HOME` changes that location.

Cloud speech and translation providers retain their original account/API-key setup. Their availability, billing and service limits belong to those services. No cloud request or account sign-in is necessary to use the tested local models.

Use the title-bar moon or sun to switch between light and dark mode. The app saves the preference for the next launch.

The original home controls keep their roles:

- **TALK** transcribes your microphone.
- **TRANS** translates recognized speech or submitted text using the selected provider.
- **LISTEN** captures the selected playback source and translates the other speaker. Review its first-use consent prompt, and select VRChat's active playback stream for application-only listening.
- **CAPTIONS** shows the selected desktop or headset subtitle overlay. For desktop use, choose **Move** under **Overlay lock**. On Hyprland, drag the move handle or use the minus and plus buttons to step through size presets. Switch back to **Locked** for click-through. The same size presets are available in Settings → Overlay.

For Japanese peer audio, set the Peer source language to Japanese and enable **Show Peer Original** in Settings → Overlay. The original appears alongside the first fragment when a long translation is split across multiple captions.

For local English/Japanese use, select Qwen for speech and Gemma for translation, then enable TALK and TRANS. The first utterance can take longer while its model loads. Stop TALK and LISTEN when finished. OSC can be switched off independently when testing outside VRChat.

For VR subtitles, select the active WiVRn/Monado OpenXR runtime and start the headset session through your normal VR launcher. A runtime lacking the overlay extension is reported as unsupported rather than replacing its main VR session. The desktop subtitle overlay remains an alternative.

## Feature and validation status

| Feature | Linux implementation and evidence |
| --- | --- |
| Main application and settings | Original Flet interface runs natively on the tested Wayland desktop, with window resizing and a saved light or dark theme. The title-bar moon and sun toggle passed a restart check in an isolated Wayland session. |
| Microphone and output capture | Native PulseAudio protocol capture; real 44.1 kHz microphone and output-monitor frames and clean shutdown verified. |
| Per-application listening | Captures a selected playback stream, follows process descendants and refreshed streams. A controlled 48 kHz stereo playback test and process-exit cleanup passed. Live VRChat/Discord session checks remain separate. |
| Local CPU speech recognition | CPU Auto selects a model by source language once its model set is installed. Earlier Linux validation covered CPU Qwen, microphone TALK start/stop, and recorded speech through VAD, recognition and local translation. |
| Local Vulkan speech recognition | Real RX 7900 XT discovery, model activation, English/Japanese recognition, authenticated IPC and shutdown passed. In 2.8.0, TALK prepares the GPU backend before capture is admitted, so startup failures are reported before listening begins. The original full Japanese VAD → GPU recognition → English translation check passed; see the update validation below. |
| Peer LISTEN pipeline | A public Japanese recording passed through the production conversion, VAD, GPU recognition and English translation pipeline with OSC disabled. Original/translated history labels and clean stop were verified; user consent and application audio were not changed. |
| Local CPU/GPU translation | Real Gemma English↔Japanese translation passed with original prompts, prefix caching, CPU MTP and native server shutdown. |
| Cloud speech/translation and account connections | Existing adapters and UI are retained. Provider-specific end-to-end checks require configured accounts and were not performed for this port. |
| VRChat OSC and conversation routing | A real English→Japanese translation reached an isolated UDP receiver as `/chatbox/input`. Hot port changes are covered. Peer captions remain excluded from the VRChat chatbox. An actual VRChat session remains necessary to validate the complete user workflow. |
| Desktop subtitles | Native Wayland layer on Hyprland, with logical placement and higher-resolution buffers on scaled outputs. The X11 path is retained for other desktops. Set `PURIPULY_DESKTOP_BACKEND=x11` before launching to use it on Hyprland. |
| VR subtitles | Native Pango/Cairo text rendering and Vulkan/OpenXR presentation. The maintainer verified that captions displayed in a physical headset on an earlier Linux build. Isolated Monado tests on the RX 7900 XT cover the overlay lifecycle separately. |
| Clipboard translation | Event-driven `wl-paste` on Wayland; skips sensitive clipboard events, bounds input size and stops owned watcher processes. Starts only when enabled. |
| Application control and credentials | Private POSIX instance locks and authenticated local control; Secret Service save/read/delete verified with a temporary credential. |
| Windows builds | Original Windows paths and adapters are retained. This Linux machine cannot validate a new Windows release artifact. |

Per-application selection currently lists applications with active PulseAudio playback streams. Pure JACK applications and native PipeWire clients that bypass the PulseAudio compatibility layer are not included. SteamVR runtimes without `XR_EXTX_overlay` cannot present this Linux overlay alongside the main VR application.

### Measured local model smoke tests

These short functional checks used public speech samples and simple conversational text. They are not comprehensive accuracy benchmarks or full conversational latency measurements.

| Check | CPU | RX 7900 XT Vulkan |
| --- | ---: | ---: |
| English speech, 11 seconds | 0.761 s decode | 0.213 s decode |
| Japanese speech, 5.08 seconds | 0.480 s decode | 0.121 s decode |
| English → Japanese, short message | 0.644 s | 0.219 s |
| Japanese → English, short message | 0.519 s | 0.162 s |

CPU and GPU produced the same Japanese speech transcription and preserved the meaning of both translation samples. Translation times exclude first-time model/prefix preparation. First translation preparation took approximately 1.28 seconds on Vulkan and 5.19 seconds on CPU in this test. Other audio, message lengths, hardware and simultaneous games change these results.

The initial 2.7.0 Linux stability pass completed 6,751 Python tests with 53 skipped. Native validation passed 10 speech-worker and 252 overlay tests. Regressions cover capture startup, device selection, peer-language labels, OSC transitions and failure recovery. The installed desktop launcher, saved settings, real microphone start/stop, caption controls and credential storage were also checked. Physical headset and account-backed cloud services remain outside these completed checks.

### Stability pass — October 3, 2026

Failure injection reproduced and fixed five lifecycle problems:

- Restart GPU now clears a failed worker state even when the failure has stopped both capture channels. It leaves capture stopped until explicitly enabled again.
- OSC shutdown cancels blocked discovery instead of waiting indefinitely.
- Reapplying a manual OSC endpoint retries its receiver after another program releases the port.
- Clipboard shutdown terminates owned helper processes even when their parent has already exited, preventing a blocked pipe from hanging cleanup.
- Desktop caption operations tolerate an X11 window disappearing between lookup and use.

The longer translation run also exposed unnecessary RAM growth from llama.cpp's default 8 GiB historical prompt-cache budget. The server now uses `--cache-ram 0`, while retaining prompt caching in the three resident slots and the application's disk prefix cache. Across 24 simultaneous self/peer utterance pairs (48 outputs), the last eight server RSS samples stayed at about 2,136 MiB with only 4 KiB growth; the default-cache run grew from 3,796 to 4,262 MiB over the same final eight pairs. Median recognition-to-translation latency was 0.397 s versus 0.402 s, with all outputs succeeding and no orphaned workers after shutdown. These figures describe server RAM, not GPU VRAM.

| Check | Observed result |
| --- | --- |
| Host/control lifecycle | 834 queries across four host lifetimes; concurrent queries, duplicate-launch refusal, idempotent setting changes, rejected invalid settings and restart after an intentional test-host kill passed. |
| Damaged settings | Truncated JSON and a future settings version were rejected at startup; original files remained intact and no live control endpoint remained. |
| Audio lifecycle | 12 generated-silence capture cycles, three per-app stream replacements, missing-device handling and forced helper exit passed. Test resources were removed and default audio routes stayed unchanged. |
| Speech lifecycle | Repeated CPU/GPU self and peer sessions, simultaneous utterances, live provider handoffs, rapid cancellation and real worker-kill/recovery passed. Stopping capture returned to 11 file descriptors, four async tasks and zero open fixture sources. |
| Desktop captions | Four launches verified transparency, placement and click-through, including recovery after an owned caption process was killed. A real destroyed X11 window was handled without exceptions. |
| Native VR captions | Five isolated simulated-headset runs and failures involving runtime/service absence, bridge disconnection and runtime loss exited correctly with no orphaned child processes. |
| OSC | 20 rapid mode-change cycles plus port contention and blocked-discovery tests passed; Off cleared pending pages and peer captions stayed out of the chatbox. |
| Installed GUI idle | Over 60 seconds, the Python host used about 0.77% of one CPU core and the Flet child used 0%; file-descriptor counts stayed at 20/30 and combined RSS changed by about 24 KiB. Capture remained off. |

These bounded checks use isolated settings, public recorded speech and generated silence. They do not establish physical-headset compatibility, cloud-account operation or multi-day reliability. Detailed local probe results are retained under the ignored `diagnostics/stability/` directory.

### Upstream 2.8.0 integration — October 5, 2026

This update incorporates 19 upstream commits from `991ef0bd` through `0f9ed03e`. It retains the Linux adapters and stability fixes while adding upstream speech diagnostics and recovery, independent caption delivery, ChatGPT connection-pool admission and model-specific prompts, the activation-notice setting, and revised provider/account UI. Upstream's Windows-native packaging changes remain Windows-specific.

The previous permissive GPU ingress workaround is replaced by upstream's explicit backend preparation. Recorded-audio validation exposed one additional case: selecting GPU recognition while stopped could leave an attached but unprepared provider, causing the next TALK activation to fail with `gpu_not_ready`. The readiness adapter now requires a ready GPU with the self channel active, so the normal capture-start path prepares that dormant provider before admitting audio. Regression coverage includes both idle GPU and already-active peer cases; existing peer ownership remains intact.

The refreshed `uv.lock` includes Linux `python-xlib` and cross-platform `psutil`, while keeping Windows capture dependencies platform-specific. A separate checkout and virtual environment were used throughout; the installed app and user settings were not updated.

The Linux speech worker, GTK shim and OpenXR overlay built successfully. Native tests passed 10 speech-worker and 254 overlay cases, including Python-to-native caption lifecycle checks. The overlay test suite requires `uv` on PATH; the Linux application installer itself does not. The rebuilt overlay passed an isolated Monado simulated-headset run with caption updates, visibility changes and clean shutdown. Recorded Japanese GPU self/peer sessions, live CPU↔GPU handoffs, forced speech-worker termination and manual recovery, and English CPU/GPU self/peer recognition plus local translation passed in an 88-second run. Twelve fixture sources closed, no worker processes survived shutdown, and no user microphone or live VRChat OSC was used. The final Python suite passed 7,137 tests with 68 skipped; Ruff, the locked dependency environment, shell syntax and diff checks also passed. Physical-headset/live VRChat, cloud-account and Windows artifact checks remain unverified.

### Upstream 2.8.2 integration — October 12, 2026

This update incorporates 31 upstream commits after `0f9ed03e` through `eac4fb46`, based on the merged Linux 2.8.0 update. It includes Soniox bearer-header authentication, asynchronous Deepgram connections with bounded shutdown, shared TLS/proxy handling and connection diagnostics, OpenRouter authentication reporting, translation continuity during provider replacement, and a longer shared conversation context (60 seconds / five entries). Upstream Windows-native archive and installer changes remain platform-specific.

Upstream settings version 52 backs up and clears older custom system-prompt overrides so the revised two-person conversation prompts take effect. Review your prompt backup before restoring an override after upgrading. This validation used isolated settings and did not migrate the installed application's configuration.

Linux retains its statically linked Vulkan speech engine; Windows alone enables the new dynamic-backend DLL packaging and runtime inventory. Package assets use upstream's filesystem resource resolver while preserving Linux OpenXR messages and virtual-environment interpreter paths. The architecture map follows upstream's shorter structure and retains the Linux adapter boundaries.

The new shared network layer initially let Requests inherit OpenSSL-specific `SSL_CERT_FILE`/`SSL_CERT_DIR` overrides on Linux. Requests now loads system trust explicitly unless its own `REQUESTS_CA_BUNDLE`/`CURL_CA_BUNDLE` override is provided, preserving the independent policies exercised by upstream. Local HTTPS regressions verify rejection without the matching trust policy and acceptance with it. Windows updater tests explicitly select that platform, and the archived-interpreter fixture stages Linux's zlib extension so it can decompress the standard-library archive.

The Linux worker, GTK shim and OpenXR overlay built successfully. All 10 native speech-worker tests and 254 native overlay tests passed. The rebuilt overlay passed an isolated Monado simulated-headset check, including caption revisions, visibility and shutdown. Recorded Japanese and English speech passed self/peer recognition and local translation, CPU↔GPU handoffs, and deliberate worker termination/recovery in a 93-second run. All 12 fixture sources closed with zero surviving workers. No microphone recording, live VRChat OSC or cloud-account requests were used.

The final full Python suite passed 7,474 tests with 73 skipped (37 warnings); the focused connection/packaging suite passed 128 tests. Ruff, compileall, shell syntax, locked dependency consistency and diff checks passed. Physical-headset/live VRChat, cloud-account, fresh desktop visual and Windows release-artifact checks remain unverified. The installed checkout and settings were unchanged.

## Updates and removal

Linux uses source updates rather than upstream Windows installers. After reviewing and pulling updates to this fork, rerun `scripts/linux/install-user.sh`. Native builds remain reproducible against the committed Cargo locks and pinned llama.cpp archive identities; Python dependency versions follow `pyproject.toml` and the resolved virtual environment.

Removing the user launchers, desktop entry and `puripuly-heart.png` icon removes desktop integration. The checkout and its `.venv` can then be removed. Keep `~/.config/puripuly-heart` if you want to preserve settings, downloaded models, account references and logs. Do not remove another installation's shared settings accidentally.

## Process priority

On Linux, Settings → General → **High Priority** gives the application and its child workers a dedicated systemd user scope with `CPUWeight=10000`, the maximum CPU weight. Turning it off restores the normal weight of `100`. The option defaults to off, saves with the normal settings, and is reapplied at startup. Existing workers are moved into the scope, and future workers inherit it. No administrator authentication is needed on a working systemd user session with the CPU controller available.

This changes CPU scheduling preference under contention. It does not select a realtime scheduling policy, reserve CPU cores, change model quality, raise GPU queue priority, change power limits, or guarantee faster GPU-bound inference. I/O weight is not changed. Missing systemd tools/session or failed control-group application produces an apply failure rather than a successful priority claim. Startup failures are logged as degraded and leave the app usable so the setting can be disabled. The CLI setting is `performance.high_priority.enabled`.

The Linux adapter implements the settings priority port; application composition owns its lifetime and startup wiring. Validation uses disposable processes and isolated app settings, including existing/future worker inheritance, maximum/normal kernel CPU weights, successful settings transactions and restart persistence. The High Priority card is also rendered and clicked in an isolated GUI preview. See [systemd resource control](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html) for CPU weight semantics.

## Japanese furigana

Settings → Overlay → **Japanese Furigana** adds local hiragana readings beneath kanji words in both original Japanese captions and Japanese translations. It applies to desktop captions, Linux OpenXR captions and Agent Chat history. Readings affect presentation while the original conversation text remains available for translation and VRChat. See [the furigana guide](Furigana.md).

The 2.10.0 integration preserves private POSIX control records, observes exited zombie hosts correctly, retains PipeWire process capture identities, and uses the compositor's normal X11 ABOVE state for desktop captions rather than the Windows z-order event hook. The source launchers preserve the virtual-environment interpreter path.

The user confirmed that the earlier Linux build displayed captions inside their real VR headset on November 8, 2026. Furigana's desktop controls and native rendering are checked with synthetic captions; the updated furigana layout still needs a user check in the headset.

The upstream architecture map currently omits these Linux adapter details; this guide records their Linux behavior.


## Upstream 2.13.0 development update

This update integrates the 155 commits after `005bb36a` through `a750859f`. Changes include the revised conversation-history paging, title-bar theme controls, speech and translation recovery, and the updated local ASR and Gemma runtimes. Linux keeps PipeWire audio, desktop and OpenXR captions, Japanese furigana, and the optional systemd CPU priority control.

The Linux source GUI uses Flet's standard scroll controls. The upstream Windows client retains its custom wheel acceleration. The new native VR photo translator requires the Windows OpenVR renderer. VR caption compatibility settings are retained, but the Windows Direct3D flush behavior has no Linux equivalent. The existing Linux OpenXR subtitle path uses Vulkan.

Upstream settings migration 59 saves a backup of older custom translation prompts before restoring the updated defaults. Check the prompt backup if you want to retain a custom prompt. The update was tested with isolated settings and did not migrate the installed configuration.

The user confirmed that VR mode worked in their installed Linux build. The updated binary was exercised separately with a simulated Monado headset, including startup, shutdown, an invalid runtime, bridge disconnect and runtime loss. This does not cover physical-headset presentation for 2.13.0.

The final Linux validation passed 13,038 Python tests (150 skipped), 347 native overlay tests (5 ignored), 16 native ASR tests and 260 Agent Relay tests. The GUI launched with isolated settings, and the paged history displayed Japanese readings on generated captions. Local Qwen Vulkan probes passed on both channels, and the pinned llama.cpp CPU and Vulkan builds both completed local Gemma translation. No live capture, VRChat OSC, cloud inference, or physical headset testing was used for this update.

## HiDPI captions in 2.13.0

The sync brings in the 27 upstream commits from `a750859f` to `e28ac7f5`. These include a second spoken language for Self recognition, translation prompt and recovery changes, new bundled Noto fonts for captions, and Windows SteamVR diagnostics and troubleshooting. Linux VR captions continue to use OpenXR. Pango uses the bundled Noto fonts alongside system fallback fonts.

On Hyprland, the desktop overlay now uses a transparent Wayland layer above normal windows. The compositor scales its backing buffer while saved overlay sizes and positions stay in logical desktop coordinates. A 5120 × 2160 output at 125% was verified with generated captions. A 1344 × 336 logical overlay used a 2688 × 672 backing buffer for its 1680 × 420 physical area.


## Upstream 2.14.0 development update

This sync includes 55 commits after `e28ac7f5` through `c31b9068`. It adds Gemini 4 Live Translate, chatbox corrections, local reading guides and support for OpenAI-compatible vision servers. Linux keeps the existing Japanese furigana option and displays upstream reading annotations in history, desktop captions and OpenXR. The desktop client uses standard Flet controls, so the Windows custom scroll animation is unavailable. OpenXR uses Cairo to composite moving turns into the fixed Vulkan overlay.

Photo file detection uses inotify on Linux. The Windows SteamVR photo interface and downloadable CUDA packages remain Windows-specific. Linux uses CPU or Vulkan inference. The 2.14.0 OpenXR check used a simulated Monado headset. Physical headset confirmation applies to an earlier build.

## Conversation Assist

In **Settings → Overlay**, turn on **Show Translation** and **Conversation Assist**. Use **CAPTIONS** and **LISTEN** with peer translation active and a specific peer source language. Assist is off by default. For an English speaker hearing Japanese, set the peer source to Japanese and target to English. The desktop and OpenXR overlays can show up to three Japanese phrases below a translated caption, with pronunciation where available and a short English meaning. You choose what to say. These suggestions never go to the chatbox, speech output or dialogue history.

Open **Reply profile → Customize** to add optional interests, set tone and choose a language level. These preferences apply to every reply language. For Japanese, beginner, intermediate and advanced roughly target JLPT N5–N4, N3 and N2–N1. The level is guidance, with no proficiency test or vocabulary guarantee. Readings cover Japanese kana, Mandarin pinyin and Korean romanization. The optional interests field is saved as plain text in local settings. Avoid sensitive information and clear the field to remove it.

Assist reacts to statements and questions. Complete suggestions appear one at a time, after the matching peer translation is final. Assist can start preparing replies after 220 ms of stable source text when the provider supplies it early. A correction or new speech can cancel work. With an English translation, a few common situations have a quick preset in Japanese, Korean, Mandarin, Spanish or French. Other suggestions are generated locally. The model can misread jokes, relationships and commitments. Check the meaning before speaking.

By default, Assist waits for a four-second pause before showing optional follow-up questions, including some in the second slot. A direct reply or a request for clarification can appear immediately. Turn off the pause setting to see each option as soon as it is ready. New speech cancels pending suggestions. The overlay can show fewer than three options to keep long readings legible. Open **Reply profile → Customize** to review the full set.

For Japanese, Mandarin and Korean replies with English meanings, Assist uses common conversational cues to distinguish direct praise from reported speech, respect requests for space and avoid suggesting plans that conflict with a recent statement. These checks are approximate. It can miss a correction, misread an unnamed speaker or suggest something you would not say.

In the desktop app, open **Reply profile → Customize** after a turn to study suggestions from the last three caption sets, including ones shown in VR. **Explain** uses a built-in note for some common Japanese expressions with English meanings. For other replies it sends the selected phrase and its meaning to the local worker. New speech can interrupt the explanation. Reopen the dialog to refresh its list. In **Adaptive**, use **Easier** or **Harder** to adjust just that language for the session. Saying three distinct suggested phrases in the matching source language can raise the level one step, up to intermediate. Translations and suggestions alone never count as practice.

Assist holds 14 recent turns in memory, with up to 220 characters per turn and 1,000 characters of recent dialogue per request. It can add up to three relevant excerpts of 96 characters each from older context, including a rolling buffer of up to 50 earlier turns. Reliable speaker labels become anonymous numbers scoped to the provider and session. Unidentified voices stay unnumbered. A small cache reuses matching context for up to 35 seconds. Resetting the scene, turning off Assist or two minutes without caption activity clears the in-app conversation, examples and reply cache. Close an open study dialog to dismiss its copy.

The feature requires the local Gemma 4 E4B weights, the bundled CPU llama-server, `nice` and `setpriv` (part of util-linux). The separate low-priority process uses a private Unix socket, additional system RAM and up to four inference threads. The app pauses the worker during foreground translation. Reply generation has a seven-second budget. Captions continue if the worker is missing, warming up or too slow. If you install the model after enabling Assist, toggle it off and on. Assist makes no additional cloud requests. Your selected speech and translation providers keep their existing data handling.
