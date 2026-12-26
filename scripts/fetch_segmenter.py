"""Download the U2-Net leaf segmenter used by ``leaf_features`` models.

The file is 168 MB, over GitHub's limit, so it is fetched instead of committed.
It is the same artifact ``rembg`` used during training.

    python scripts/fetch_segmenter.py --model-dir models
"""

from __future__ import annotations

import argparse
import hashlib
import urllib.request
from pathlib import Path

URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx"
SHA256 = "8d10d2f3bb75ae3b6d527c77944fc5e7dcd94b29809d47a739a7a728a912b491"


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, default=Path("models"))
    args = parser.parse_args()

    target = args.model_dir / "shared" / "u2net.onnx"
    if target.is_file() and digest(target) == SHA256:
        print(f"{target} sudah ada")
        return 0

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    print(f"mengunduh {URL} (168 MB)")
    urllib.request.urlretrieve(URL, partial)
    if digest(partial) != SHA256:
        partial.unlink()
        print("checksum tidak cocok, unduhan dibuang")
        return 1
    partial.replace(target)
    print(f"tersimpan di {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
