"""Build the actual bounded C++ tape scanner; never install a global compiler."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build(compiler=None):
    candidate = (
        ROOT.parents[1]
        / "job-targeted-projects/asset-streaming-runtime/.runtime/llvm-mingw-20261117-ucrt-x86_64/bin/clang++.exe"
    )
    compiler = (
        compiler
        or os.environ.get("CXX")
        or shutil.which("clang++")
        or shutil.which("g++")
    )
    if not compiler and candidate.exists():
        compiler = str(candidate)
    if not compiler:
        raise RuntimeError("C++17 compiler required; pass --compiler or set CXX")
    destination = ROOT / ".runtime/bin"
    destination.mkdir(parents=True, exist_ok=True)
    binary = destination / ("margin-scan.exe" if os.name == "nt" else "margin-scan")
    flags = ["-std=c++17", "-O2", "-ffp-contract=off", "-Wall", "-Wextra", "-Werror"]
    if os.name == "nt":
        flags.append("-static")
    else:
        flags.append("-pthread")
    command = [compiler, *flags, str(ROOT / "cpp/scan.cpp"), "-o", str(binary)]
    subprocess.run(command, check=True, timeout=120)
    report = {
        "schema": 1,
        "compiler": subprocess.check_output(
            [compiler, "--version"], timeout=10, text=True
        ).splitlines()[0],
        "flags": flags,
        "source_sha256": hashlib.sha256(
            (ROOT / "cpp/scan.cpp").read_bytes()
        ).hexdigest(),
        "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
    }
    (ROOT / ".runtime/build.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return binary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--compiler")
    build(parser.parse_args().compiler)
