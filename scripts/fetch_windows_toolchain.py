"""Fetch the pinned official LLVM-MinGW Windows archive and verify before use."""

import hashlib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "llvm-mingw-20261117-ucrt-x86_64"
SHA256 = "4d002e330a0f703625aa5ccbc37e96f8f824413e163bfc7336774aabd2c3a412"
URL = f"https://github.com/mstorsjo/llvm-mingw/releases/download/20261117/{NAME}.zip"
destination = ROOT / ".runtime/toolchain"
destination.mkdir(parents=True, exist_ok=True)
archive = destination / f"{NAME}.zip"
if not archive.exists():
    with (
        urllib.request.urlopen(URL, timeout=90) as response,
        archive.open("wb") as output,
    ):
        while chunk := response.read(1024 * 1024):
            output.write(chunk)
with archive.open("rb") as source:
    actual_hash = hashlib.file_digest(source, "sha256").hexdigest()
if actual_hash != SHA256:
    raise ValueError(
        "Official toolchain archive hash mismatch; remove the incomplete local archive and retry."
    )
with zipfile.ZipFile(archive) as bundle:
    for entry in bundle.infolist():
        path = (destination / entry.filename).resolve()
        if not path.is_relative_to(destination.resolve()):
            raise ValueError("Archive path escapes its owned toolchain directory.")
    bundle.extractall(destination)
print(destination / NAME / "bin/clang++.exe")
