"""Fetch the Kokoro voice model (about 350 MB) and verify its checksum."""
import hashlib
import sys

import requests

import config

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


def digest(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    config.MODEL_DIR.mkdir(exist_ok=True)
    for name, expected in FILES.items():
        target = config.MODEL_DIR / name
        for attempt in range(3):
            if target.exists() and digest(target) == expected:
                print(f"{name}: ok")
                break
            try:
                with requests.get(BASE + name, stream=True, timeout=60) as r:
                    r.raise_for_status()
                    with open(target, "wb") as fh:
                        for block in r.iter_content(1 << 20):
                            fh.write(block)
            except requests.RequestException as exc:
                print(f"{name}: attempt {attempt + 1} failed: {exc}")
        else:
            if not target.exists() or digest(target) != expected:
                sys.exit(f"Could not download a valid copy of {name}")
            print(f"{name}: ok")


if __name__ == "__main__":
    main()
