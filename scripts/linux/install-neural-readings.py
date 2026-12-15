"""Install the optional Japanese reading model once, outside caption processing."""

from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from puripuly_heart.core.readings.neural import FILES, directory, verify

SOURCE = "https://huggingface.co/sevenc-nanashi/yomikata-onnx/resolve/ab4c0856eddfb143d7ba0b8bd79d259cd5f10360/models/v1"


def main():
    dest = directory()
    if dest.exists():
        for name in FILES:
            verify(dest / name)
        print("Yomikata v1 is already installed.")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        for name in FILES:
            path = Path(tmp) / name
            with urlopen(f"{SOURCE}/{name}", timeout=90) as response, path.open("wb") as output:
                copyfileobj(response, output)
            verify(path)
        Path(tmp).rename(dest)
    print(f"Installed verified Japanese reading model in {dest}. Restart PuriPuly Heart.")


if __name__ == "__main__":
    main()
