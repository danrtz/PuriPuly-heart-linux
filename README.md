<p align="center">
  <img src="src/puripuly_heart/data/icons/icon.png" alt="" width="112" />
</p>

<h1 align="center">PuriPuly Heart for Linux</h1>

<p align="center">Live voice translation and desktop or in-headset captions for VRChat</p>

<p align="center">
  <a href="docs/Linux.md"><strong>Linux install guide</strong></a> ·
  <a href="docs/Furigana.md">Japanese readings</a> ·
  <a href="https://github.com/kapitalismho/PuriPuly-heart">Original project</a>
</p>

PuriPuly Heart transcribes and translates your microphone and the people you hear. This independent Linux port keeps the original PuriPuly interface and runs natively on Linux, with PipeWire audio and CPU or Vulkan inference.

## What works

- **Two-way captions** from your microphone, system playback, or a selected application's audio. You can also send your own translations to the VRChat chatbox over OSC.
- **Local speech and translation.** CPU Auto selects a speech model for the source language. Qwen speech recognition uses Vulkan, and local Gemma translation supports CPU and Vulkan. Local inference works without a cloud account after downloading the models.
- **Desktop captions** with size presets, adjustable position and background, and a click-through mode. Hyprland uses a native Wayland caption layer for scaled displays. While unlocked, drag the **Move** handle or use the **− / +** buttons to change size. An X11/XWayland fallback is available.
- **VR captions** through a compatible OpenXR runtime, such as WiVRn or Monado, with Vulkan and the required overlay extensions. The maintainer confirmed captions in a physical headset on an earlier Linux build. This 2.13.0 update passed simulated Monado tests.
- **Japanese furigana** beneath kanji in Japanese originals and translations. Enable it in Settings → Overlay for desktop captions, Linux OpenXR captions and Agent Chat history.
- **Dark mode** for the main window. Click the moon icon beside Minimize to switch themes. The preference is saved across launches.

## Install on Linux

The `linux-port` branch tracks upstream **2.13.0** through commit `e28ac7f5`. The installer targets **x86-64 Linux with Python 3.14**. The main validation environment is **Arch Linux with Hyprland and PipeWire**. Install the [system prerequisites](docs/Linux.md#requirements) first, then run:

```sh
git clone --branch linux-port https://github.com/danrtz/PuriPuly-heart-linux.git
cd PuriPuly-heart-linux
scripts/linux/install-user.sh
```

Open **PuriPuly Heart** from the application menu. In Settings, choose your audio devices, languages and models. In the dashboard, **TALK** uses your microphone, **LISTEN** uses playback audio, **TRANS** enables translation, and **CAPTIONS** opens the selected overlay. See the [first-use guide](docs/Linux.md#first-use) for local model setup and headset requirements.

The Linux port is in beta. It uses standard Flet scrolling. Optional cloud providers require their own account or API key setup. The VR photo translator requires the upstream Windows renderer. See [feature status and limitations](docs/Linux.md#feature-and-validation-status) for details and report Linux problems in [this fork's issues](https://github.com/danrtz/PuriPuly-heart-linux/issues).

## Credits and license

PuriPuly Heart was created by [kapitalismho](https://github.com/kapitalismho) and the [upstream contributors](https://github.com/kapitalismho/PuriPuly-heart/graphs/contributors). See the [original project](https://github.com/kapitalismho/PuriPuly-heart) for Windows releases, demos and benchmarks. The original project and Linux port are licensed under [AGPL-3.0-or-later](LICENSE). [Third-party notices](src/puripuly_heart/data/THIRD_PARTY_NOTICES.txt) are included in this repository.
