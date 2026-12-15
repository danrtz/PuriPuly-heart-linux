from __future__ import annotations

from types import SimpleNamespace

from puripuly_heart.config import audio_host_api as host_api_config
from puripuly_heart.ui.components.settings.audio_settings import AudioSettings


def test_linux_options_show_readable_names_with_stable_device_ids(monkeypatch):
    from puripuly_heart.core.audio import linux_inventory
    from puripuly_heart.ui.components.settings import audio_settings

    monkeypatch.setattr(audio_settings, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(
        linux_inventory,
        "audio_devices",
        lambda **kwargs: (
            linux_inventory.PulseDevice(42, "stable-device-id", "VR Headset", 1, 44100),
        ),
    )
    settings = AudioSettings()
    assert [option.value for option in settings._get_host_api_options()] == [
        "",
        host_api_config.LINUX_AUDIO_HOST_API,
    ]
    for options in (settings._get_microphone_options(), settings._get_desktop_output_options()):
        assert options[1].value == "stable-device-id"
        assert options[1].label == "VR Headset"
