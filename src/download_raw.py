"""Download the selected Hugging Face dataset file to data/raw/ and verify it.

The download URL points at the repository's main branch, so the file could change if
the dataset owner uploads a new version. The SHA-256 below is the hash of the version
used in every result of this project; a different file stops the pipeline.
"""
import hashlib
import sys
from pathlib import Path

import requests

URL = "https://huggingface.co/datasets/young-cc/korean-it-recruit-dataset/resolve/main/master_merged_v5.json"
DEST = Path(__file__).resolve().parents[1] / "data" / "raw" / "master_merged_v5.json"
EXPECTED_BYTES = 177_980_800
EXPECTED_SHA256 = "dc7cc15b1ee80dbf5f959095ee78aad0e8dd39d5156cf694e60591aa1bd9a58f"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(path: Path = DEST) -> bool:
    """Return True when the file is exactly the version used for the reported results."""
    size = path.stat().st_size
    digest = sha256_of(path)
    ok = size == EXPECTED_BYTES and digest == EXPECTED_SHA256
    print(f"[verify] {path.name}: {size:,} bytes, sha256={digest[:12]}... -> "
          + ("OK (same version as reported results)" if ok else
             f"MISMATCH (expected {EXPECTED_BYTES:,} bytes, sha256={EXPECTED_SHA256[:12]}...)"))
    return ok


def main() -> int:
    DEST.parent.mkdir(parents=True, exist_ok=True)
    if DEST.exists() and DEST.stat().st_size > 100_000_000:
        print(f"[skip] already downloaded: {DEST} ({DEST.stat().st_size:,} bytes)")
        return 0 if verify() else 1
    print(f"[download] {URL}")
    with requests.get(URL, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        done = 0
        with open(DEST, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r  {done:,}/{total:,} bytes ({done * 100 // total}%)", end="", flush=True)
                else:
                    print(f"\r  {done:,} bytes", end="", flush=True)
    print()
    print(f"[done] {DEST} ({DEST.stat().st_size:,} bytes)")
    return 0 if verify() else 1


if __name__ == "__main__":
    sys.exit(main())
