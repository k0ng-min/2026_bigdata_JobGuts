"""Download the selected Hugging Face dataset file to data/raw/ and verify it.

The download URL is pinned to one revision (commit) of the dataset repository, so it
keeps returning the same file even if the dataset owner uploads a new version later.
The SHA-256 below is the hash of that file, which every result of this project used;
a different file stops the pipeline. If data/raw/master_merged_v5.json already exists
(for example copied from the submission archive) and its hash matches, nothing is
downloaded.
"""
import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

import requests

REVISION = "50c31de3b8cd6c292d3007b56c510bee4cf5e459"  # dataset commit, last modified 2026-09-21
URL = ("https://huggingface.co/datasets/young-cc/korean-it-recruit-dataset/resolve/"
       f"{REVISION}/master_merged_v5.json")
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
    expected = _expected_digest()
    if not path.is_file():
        print(f"[verify] missing file: {path.name}")
        return False
    size = path.stat().st_size
    digest = sha256_of(path)
    ok = size == EXPECTED_BYTES and digest == expected
    print(f"[verify] {path.name}: {size:,} bytes, sha256={digest[:12]}... -> "
          + ("OK (same version as reported results)" if ok else
             f"MISMATCH (expected {EXPECTED_BYTES:,} bytes, sha256={EXPECTED_SHA256[:12]}...)"))
    return ok


def _expected_digest() -> str:
    if not isinstance(EXPECTED_SHA256, str) or not re.fullmatch(r"[A-Fa-f0-9]{64}", EXPECTED_SHA256):
        raise ValueError("EXPECTED_SHA256 must be a 64-character hexadecimal digest")
    if not isinstance(EXPECTED_BYTES, int) or EXPECTED_BYTES <= 0:
        raise ValueError("EXPECTED_BYTES must be a positive integer")
    return EXPECTED_SHA256.lower()


def ensure_download() -> Path:
    """Return a verified dataset, replacing an absent or corrupt copy safely."""
    _expected_digest()  # Reject invalid pins before any network or file operation.
    DEST.parent.mkdir(parents=True, exist_ok=True)
    if DEST.exists():
        print(f"[verify] existing file: {DEST.name} ({DEST.stat().st_size:,} bytes)")
        if verify(DEST):
            return DEST
        print("[redownload] existing file does not match the fixed dataset version")

    # Do not expose a partially downloaded file as DEST.  A failed transfer can
    # be retried without corrupting a previously verified copy.
    # A unique file prevents two pipeline invocations from deleting or appending
    # to one another's partial download.  It is in DEST's directory so replace
    # is a same-filesystem atomic operation.
    fd, partial_name = tempfile.mkstemp(prefix=f".{DEST.name}.", suffix=".part", dir=DEST.parent)
    partial = Path(partial_name)
    try:
        with os.fdopen(fd, "wb") as f:
            print(f"[download] {URL}")
            with requests.get(URL, stream=True, timeout=60) as r:
                r.raise_for_status()
                # requests.iter_content decodes compressed responses.  Their
                # Content-Length describes encoded bytes, not the bytes written.
                encoding = r.headers.get("content-encoding", "identity").lower()
                total = int(r.headers.get("content-length", 0)) if encoding == "identity" else 0
                done = 0
                for chunk in r.iter_content(chunk_size=1 << 20):
                    if not chunk:
                        continue
                    f.write(chunk)
                    done += len(chunk)
                    if total:
                        print(f"\r  {done:,}/{total:,} bytes ({done * 100 // total}%)", end="", flush=True)
                    else:
                        print(f"\r  {done:,} bytes", end="", flush=True)
        print()
        if total and done != total:
            raise RuntimeError(f"incomplete download: expected {total:,} bytes, received {done:,}")
        if not verify(partial):
            raise RuntimeError("downloaded file does not match the pinned size and SHA-256")
        os.replace(partial, DEST)
        print(f"[done] {DEST.name} ({done:,} bytes)")
        return DEST
    finally:
        partial.unlink(missing_ok=True)


def main() -> int:
    try:
        ensure_download()
    except (OSError, ValueError, requests.RequestException, RuntimeError) as e:
        print(f"[failed] {type(e).__name__}: download or verification failed; check network, disk space and dataset pin")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
