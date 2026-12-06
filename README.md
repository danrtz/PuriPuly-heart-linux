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
- **Local speech and translation** with supported CPU and Vulkan models. Once the models are downloaded, local inference can run without a cloud account. The app also retains upstream cloud provider options.
- **Desktop captions** with adjustable size, position and background, plus a click-through mode.
- **VR captions** through WiVRn or Monado with compatible OpenXR overlay support. The port maintainer confirmed that captions appeared inside their physical headset. The Linux guide distinguishes headset confirmation from simulated validation on newer builds.
- **Japanese furigana** beneath kanji in original Japanese captions and Japanese translations, including desktop, history and Linux OpenXR captions.

## Install on Linux

The port tracks the original **2.13.0** series on the `linux-port` branch. It currently installs from source and has been tested on **Arch Linux with Hyprland**. Install the [system prerequisites](docs/Linux.md#requirements) first, then run:

```sh
git clone --branch linux-port https://github.com/danrtz/PuriPuly-heart-linux.git
cd PuriPuly-heart-linux
scripts/linux/install-user.sh
```

Open **PuriPuly Heart** from the application menu. In Settings, choose your audio devices, languages and models. In the dashboard, **TALK** uses your microphone, **LISTEN** uses playback audio, **TRANS** enables translation, and **CAPTIONS** opens the selected overlay. See the [first-use guide](docs/Linux.md#first-use) for local model setup and headset requirements.

The Linux port is in beta. The upstream Windows-specific VR photo translator requires its Windows renderer. See [feature status and limitations](docs/Linux.md#feature-and-validation-status) for details and report Linux problems in [this fork's issues](https://github.com/danrtz/PuriPuly-heart-linux/issues).

## Credits and license

PuriPuly Heart was created by [kapitalismho](https://github.com/kapitalismho) and the [upstream contributors](https://github.com/kapitalismho/PuriPuly-heart/graphs/contributors). See the [original project](https://github.com/kapitalismho/PuriPuly-heart) for Windows releases, demos and benchmarks. The original project and Linux port are licensed under [AGPL-3.0-or-later](LICENSE). [Third-party notices](src/puripuly_heart/data/THIRD_PARTY_NOTICES.txt) are included in this repository.
