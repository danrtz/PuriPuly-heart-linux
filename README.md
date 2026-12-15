<p align="center">
  <img src="src/puripuly_heart/data/icons/icon.png" alt="" width="112" />
</p>

<h1 align="center">PuriPuly Heart for Linux</h1>

<p align="center">Live voice translation and desktop or in-headset captions for VRChat</p>

<p align="center">
  <a href="docs/Linux.md"><strong>Linux install guide</strong></a> ·
  <a href="docs/Linux.md#first-use">First use</a> ·
  <a href="https://github.com/danrtz/PuriPuly-heart-linux/issues">Report a Linux issue</a>
</p>

PuriPuly Heart transcribes your microphone and the people you hear in VRChat. Read both sides of the conversation on your desktop or in your headset, and send your own translations to the VRChat chatbox over OSC.

This independent Linux fork tracks **2.14.0** at [`c31b9068`](https://github.com/kapitalismho/PuriPuly-heart/commit/c31b9068db98718b93b6b9943acd05d021c78e95). The Linux port is in beta.

## Speech and translation

- **Local recognition** includes Kanaria for Japanese and Cohere Transcribe 2 Nano on CPU, plus Qwen and Cohere Transcribe 2 2B on Vulkan.
- **Local translation** runs on CPU or Vulkan with Gemma. Once the models are downloaded, you can use local speech recognition and translation without a cloud account.
- **Cloud options** include Gemini 4 Live Translate. Provider accounts, API keys and usage charges may apply.
- **Reading guides** add Japanese furigana, Korean romanization or Mandarin pinyin to captions and conversation history. Choose languages in **Settings → Overlay → Reading Guides**. The separate [Japanese Furigana option](docs/Furigana.md) remains available for existing Linux setups.

## On Linux

| Feature | How it works |
| --- | --- |
| Audio | Use PipeWire with `pipewire-pulse` to listen to system playback or a single app. |
| Desktop captions | On Hyprland, a native Wayland layer handles display scaling. Unlock the overlay, drag **Move** or use **− / +** to resize, then lock it for click-through. X11 and XWayland are also supported. |
| VR captions | Use a compatible WiVRn or Monado OpenXR session with Vulkan. Captions slide and fade as speakers take turns. |
| Conversation history | Drag the divider or select **Hide Puri AI** to give the transcript the full width. Originals and translations use the same text size. |
| CPU priority | [High Priority](docs/Linux.md#process-priority) under **Settings → General** increases CPU scheduling weight through systemd. GPU priority stays unchanged. |

## Install on Linux

The installer targets **x86-64 Linux with Python 3.14**. The main test environment is Arch Linux with Hyprland and PipeWire. Install the [system prerequisites](docs/Linux.md#requirements) first, then run:

```sh
git clone --branch linux-port https://github.com/danrtz/PuriPuly-heart-linux.git
cd PuriPuly-heart-linux
scripts/linux/install-user.sh
```

Open **PuriPuly Heart** from the application menu. In Settings, choose your audio devices, languages and models. In the dashboard, **TALK** uses your microphone, **LISTEN** uses playback audio, **TRANS** enables translation, and **CAPTIONS** opens the selected overlay. See the [first-use guide](docs/Linux.md#first-use) for local model setup and headset requirements.

For bilingual captions, turn on **Settings → Overlay → Show Peer Original**. Use the moon or sun in the title bar to switch themes.

## Compatibility

VR captions have been confirmed on a physical headset with an earlier Linux build. The 2.14.0 check used a simulated Monado headset. The desktop client uses standard Flet scrolling. The SteamVR photo translation interface and downloadable CUDA runtimes remain Windows-specific. See [Linux support and testing](docs/Linux.md#feature-and-validation-status).

## Credits and license

Based on [PuriPuly Heart](https://github.com/kapitalismho/PuriPuly-heart) by [kapitalismho](https://github.com/kapitalismho) and [contributors](https://github.com/kapitalismho/PuriPuly-heart/graphs/contributors). Both projects use [AGPL-3.0-or-later](LICENSE). See [third-party notices](src/puripuly_heart/data/THIRD_PARTY_NOTICES.txt).
