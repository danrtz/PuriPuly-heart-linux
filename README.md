<p align="center">
  <img src="src/puripuly_heart/data/icons/icon.png" alt="" width="112" />
</p>

<h1 align="center">PuriPuly Heart for Linux and macOS</h1>

<p align="center">Live speech translation, reading guides and captions for VRChat</p>

<p align="center">
  <a href="#install-on-linux"><strong>Install on Linux</strong></a> ·
  <a href="#install-on-macos"><strong>Install on macOS</strong></a> ·
  <a href="#conversation-assist">Conversation Assist</a> ·
  <a href="https://github.com/danrtz/PuriPuly-heart-ports/issues">Report an issue</a>
</p>

PuriPuly Heart translates what you say and what you hear in VRChat. Follow conversations with Japanese furigana, Mandarin pinyin or Korean romanization. Conversation Assist suggests private replies, and you choose what to say.

This fork of [kapitalismho/PuriPuly-heart](https://github.com/kapitalismho/PuriPuly-heart) maintains two ports of version 2.14.0. Choose the branch for your platform when cloning.

| Platform | Branch | Status | Guide |
| --- | --- | --- | --- |
| Linux · x86-64 | [`linux-port`](https://github.com/danrtz/PuriPuly-heart-ports/tree/linux-port) · default | Beta · desktop and OpenXR | [Linux setup](docs/Linux.md) |
| macOS · Apple Silicon | [`macos-port`](https://github.com/danrtz/PuriPuly-heart-ports/tree/macos-port) | Desktop preview | [Mac setup](https://github.com/danrtz/PuriPuly-heart-ports/blob/macos-port/macOS/README.md) |

## Install on Linux

The installer targets **x86-64 Linux with Python 3.14**. The main test environment is Arch Linux with Hyprland and PipeWire. Install the [system prerequisites](docs/Linux.md#requirements) first.

```sh
git clone --branch linux-port https://github.com/danrtz/PuriPuly-heart-ports.git
cd PuriPuly-heart-ports
scripts/linux/install-user.sh
```

Open **PuriPuly Heart** from the application menu. In Settings, choose your audio devices, languages and models. In the dashboard, **TALK** uses your microphone, **LISTEN** uses playback audio, **TRANS** enables translation, and **CAPTIONS** opens the selected overlay. See the [first-use guide](docs/Linux.md#first-use) for local model setup and headset requirements.

For bilingual captions, turn on **Settings → Overlay → Show Peer Original**. Use the moon or sun in the title bar to switch themes.

## Install on macOS

Use an Apple Silicon Mac with macOS 15 or later, Swift 6, the Xcode command line tools and [uv](https://docs.astral.sh/uv/). Run the app directly on macOS, outside Obelisk. The first build downloads the runtime and speech and translation models.

```sh
git clone --branch macos-port https://github.com/danrtz/PuriPuly-heart-ports.git
cd PuriPuly-heart-ports
build_root="$(mktemp -d /private/tmp/PuriPuly.XXXXXXXX)"
bash macOS/Tools/build.sh "$build_root/stage" "$build_root/PuriPuly Heart.app"
open -R "$build_root/PuriPuly Heart.app"
```

Copy **PuriPuly Heart.app** from Finder to Applications before granting audio permissions. The build uses the shared dashboard, Core Audio process taps and Metal inference. Whisper Small handles speech recognition. Qwen3 4B is the default translation model, with a smaller 1.7B option.

The Mac build starts with both audio sources and chatbox sending off. Local speech translation and floating captions have been tested with recordings. Live audio, fullscreen game overlays and chatbox display still need in-game verification. See the [Mac guide](https://github.com/danrtz/PuriPuly-heart-ports/blob/macos-port/macOS/README.md) and [validation results](https://github.com/danrtz/PuriPuly-heart-ports/blob/macos-port/macOS/Validation.md).

## Conversation Assist

Want to answer someone in their language? Conversation Assist shows up to three suggested replies alongside the translated caption. Each reply includes a meaning in your language and a pronunciation guide where available. You decide what to say. PuriPuly never reads suggestions aloud or sends them to the VRChat chatbox.

On **macOS**, open the conversation tab or **Settings → Assist** to enable suggestions and set your reply preferences. Assist shares the translation model and yields to incoming speech.

On **Linux**, the desktop and OpenXR overlays share the same reply profile.

![Linux desktop example with synthetic dialogue. A player invites you to play together. Three Japanese replies appear with kana readings and English meanings.](docs/images/conversation-assist.png)

1. Download **Gemma 4 E4B** after [installing the Linux app](docs/Linux.md#install). [Conversation Assist](docs/Linux.md#conversation-assist) needs the bundled CPU runtime. Assist uses a separate low-priority CPU process that pauses during translation.
2. Set the other person's spoken language explicitly and choose your language for the translation. For the example above, choose **Japanese → English**.
3. Turn on **Show Translation** and **Conversation Assist** in **Settings → Overlay**. Enable **LISTEN**, **TRANS** and **CAPTIONS** on the dashboard.

Open **Reply profile → Customize** in the desktop app to set your interests, tone and language level. After a conversation turn, select a recent suggestion and choose **Explain**. In **Adaptive** mode, **Easier** and **Harder** adjust the difficulty for that language during the session.

Assist is off by default. It uses recent dialogue and runs locally, even if you use a cloud provider for translation. Optional interests are saved in plain text on your device. Some common replies are presets. Generated replies can misread the tone or suggest plans you never agreed to, so check the meaning before speaking.

## Linux speech and translation

- **Local recognition** includes Kanaria for Japanese and Cohere Transcribe 2 Nano on CPU, plus Qwen and Cohere Transcribe 2 2B on Vulkan.
- **Local translation** runs on CPU or Vulkan with Gemma. Once the models are downloaded, you can use local speech recognition and translation without a cloud account.
- **Cloud options** include Gemini 4 Live Translate. Provider accounts, API keys and usage charges may apply.
- **Reading guides** add Japanese furigana, Korean romanization or Mandarin pinyin to captions and conversation history. Choose languages in **Settings → Overlay → Reading Guides**. The separate [Japanese Furigana option](docs/Furigana.md) remains available for existing Linux setups.

## Linux audio and overlays

| Feature | How it works |
| --- | --- |
| Audio | Use PipeWire with `pipewire-pulse` to listen to system playback or a single app. |
| Desktop captions | On Hyprland, a native Wayland layer handles display scaling. Unlock the overlay, drag **Move** or use **− / +** to resize, then lock it for click-through. X11 and XWayland are also supported. |
| VR captions | Use a compatible WiVRn or Monado OpenXR session with Vulkan. Captions slide and fade as speakers take turns. |
| Conversation history | Drag the divider or select **Hide Puri AI** to give the transcript the full width. Originals and translations use the same text size. |
| CPU priority | [High Priority](docs/Linux.md#process-priority) under **Settings → General** increases CPU scheduling weight through systemd. GPU priority stays unchanged. |

## Linux compatibility

VR captions have been confirmed on a physical headset with an earlier Linux build. The 2.14.0 check used a simulated Monado headset. Conversation Assist has been tested on desktop and in the OpenXR renderer. Its reply cards still need a physical headset test. The desktop client uses standard Flet scrolling. The SteamVR photo translation interface and downloadable CUDA runtimes remain Windows-specific. See [Linux support and testing](docs/Linux.md#feature-and-validation-status).

## Credits and license

Based on [PuriPuly Heart](https://github.com/kapitalismho/PuriPuly-heart) by [kapitalismho](https://github.com/kapitalismho) and [contributors](https://github.com/kapitalismho/PuriPuly-heart/graphs/contributors). Both projects use [AGPL-3.0-or-later](LICENSE). See [third-party notices](src/puripuly_heart/data/THIRD_PARTY_NOTICES.txt).
