import concurrent.futures
import hashlib
import json
import pathlib
import subprocess
import sys

models = {
    "voice": ("mlx-community/whisper-small-mlx", "45f3915923c7a79a5a5b5a7d909d39aeb0e5630e"),
    "compact": ("mlx-community/Qwen3-1.7B-4bit", "3b1b1768f8f8cf8351c712464f906e86c2b8269e"),
    "dialogue": (
        "mlx-community/Qwen3-4B-Instruct-2507-4bit",
        "50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b",
    ),
}


def download(item):
    name, (repo, version) = item
    base = pathlib.Path(sys.argv[1]) / name
    base.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(
        subprocess.check_output(
            [
                "curl",
                "-fsSL",
                "--retry",
                "3",
                f"https://huggingface.co/api/models/{repo}/revision/{version}?blobs=true",
            ]
        )
    )
    for entry in manifest["siblings"]:
        filename = entry["rfilename"]
        if (
            "/" in filename
            or filename.startswith(".")
            or not filename.endswith((".md", ".txt", ".npz", ".json", ".jinja", ".safetensors"))
        ):
            continue
        dest = base / filename
        if not dest.exists() or dest.stat().st_size != entry["size"]:
            print(name, filename, entry["size"], flush=True)
            tmp = dest.with_suffix(dest.suffix + ".part")
            subprocess.run(
                [
                    "curl",
                    "--fail",
                    "--retry",
                    "4",
                    "-sSL",
                    "-C",
                    "-",
                    "-o",
                    str(tmp),
                    f"https://huggingface.co/{repo}/resolve/{version}/{filename}?download=true",
                ],
                check=True,
            )
            tmp.replace(dest)
        with dest.open("rb") as f:
            if "lfs" in entry:
                valid = hashlib.file_digest(f, "sha256").hexdigest() == entry["lfs"]["sha256"]
            else:
                valid = (
                    hashlib.sha1(f"blob {entry['size']}\0".encode() + f.read()).hexdigest()
                    == entry["blobId"]
                )
            if not valid:
                raise ValueError(f"Checksum mismatch for {dest}")
    print("Verified", repo, version, flush=True)


with concurrent.futures.ThreadPoolExecutor(2) as pool:
    list(pool.map(download, models.items()))
