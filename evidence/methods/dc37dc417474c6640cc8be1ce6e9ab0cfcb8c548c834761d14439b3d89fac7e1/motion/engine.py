"""One owned native process, bounded input/output, immutable method-bound reports."""

import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .source import PROFILE, ROOT, Catalog, canonical, comparison, digest, write_tape


def inventory():
    paths = [
        "cpp/scan.cpp",
        "motion/source.py",
        "motion/contract.py",
        "motion/store.py",
        "motion/engine.py",
        "motion/worker.py",
    ]
    return {name: digest((ROOT / name).read_bytes()) for name in paths}


class Engine:
    def __init__(self, workspace, binary=None):
        self.workspace = Path(workspace)
        self.catalog = Catalog(self.workspace / "sources")
        self.binary = Path(
            binary
            or ROOT
            / ".runtime/bin"
            / ("margin-scan.exe" if os.name == "nt" else "margin-scan")
        )
        self.build = json.loads((ROOT / ".runtime/build.json").read_text())
        self.sources = inventory()
        if self.build["source_sha256"] != self.sources["cpp/scan.cpp"] or self.build[
            "binary_sha256"
        ] != digest(self.binary.read_bytes()):
            raise RuntimeError(
                "native binary/source binding changed; rebuild the scanner"
            )
        self.binding = {
            "sources": self.sources,
            "source_identity": self.catalog.identity,
            "profile": PROFILE,
            "build": self.build,
        }
        self.identity = digest(canonical(self.binding))

    def analyze(self, scenario, cancelled=lambda: False, deadline=30):
        if (
            self.sources != inventory()
            or digest(self.binary.read_bytes()) != self.build["binary_sha256"]
        ):
            raise RuntimeError("method changed during worker lifetime")
        start = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix="scan-", dir=self.workspace) as folder:
            folder = Path(folder)
            tape = folder / "records.bin"
            tape_info = write_tape(self.catalog, tape, scenario)
            if cancelled():
                raise RuntimeError("cancelled before native scan")
            stdout = folder / "native.json"
            stderr = folder / "native.stderr"
            with stdout.open("wb") as out, stderr.open("wb") as err:
                child = subprocess.Popen(
                    [str(self.binary), str(tape), "--owned"],
                    stdin=subprocess.PIPE,
                    stdout=out,
                    stderr=err,
                )
                try:
                    expiry = time.monotonic() + deadline
                    while child.poll() is None:
                        if cancelled():
                            raise RuntimeError("cancelled during native scan")
                        if time.monotonic() >= expiry:
                            raise RuntimeError("native scan exceeded deadline")
                        if (
                            stdout.stat().st_size > 16_000_000
                            or stderr.stat().st_size > 64_000
                        ):
                            raise RuntimeError("native output bound exceeded")
                        time.sleep(0.02)
                    if child.returncode != 0:
                        raise RuntimeError(
                            "native scan rejected tape: "
                            + stderr.read_text(errors="replace")[:2000]
                        )
                finally:
                    if child.poll() is None:
                        child.kill()
                    child.wait(timeout=5)
                    child.stdin.close()
            if stdout.stat().st_size > 16_000_000:
                raise RuntimeError("native output bound exceeded")
            native = json.loads(stdout.read_bytes())
            if (
                native["schema"] != 1
                or len(native["channels"]) != tape_info["channels"]
            ):
                raise RuntimeError("invalid native output contract")
            if self.sources != inventory():
                raise RuntimeError("method changed before result publication")
            return {
                "schema": 1,
                "method_identity": self.identity,
                "binding": self.binding,
                "scenario": scenario,
                "tape": tape_info,
                "native": native,
                "comparison": comparison(self.catalog),
                "elapsed_seconds": time.perf_counter() - start,
                "limits": [
                    "Recorded decoded telemetry, not raw CAN frames or ECU diagnosis",
                    "Native intervals contain first 32 ranges per issue; total counts cover all rows",
                    "Unchanged values and raw clock collisions are observations, not proof of physical sensor failure",
                    "Original numeric clock units and GPS apostrophe units remain unconverted",
                ],
            }


class WorkspaceLock:
    def __init__(self, workspace):
        self.path = Path(workspace) / "owner.lock"
        self.file = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("a+b")
        self.file.seek(0)
        if self.file.read(1) == b"":
            self.file.write(b"0")
            self.file.flush()
        self.file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise RuntimeError(
                "workspace is already owned by another process"
            ) from None
        return self

    def __exit__(self, *_):
        if self.file:
            self.file.close()


class Controller:
    def __init__(self, workspace, store, engine):
        self.workspace, self.store, self.engine = Path(workspace), store, engine
        self.stopped = threading.Event()
        self.child = None
        self.thread = threading.Thread(
            target=self.loop, name="analysis-owner", daemon=True
        )

    def start(self):
        self.store.recover()
        self.thread.start()

    def loop(self):
        import sys

        while not self.stopped.is_set():
            claim = self.store.claim(self.engine.identity)
            if not claim:
                self.stopped.wait(0.2)
                continue
            study, attempt = claim
            log = self.workspace / (study + f"-{attempt}.log")
            with log.open("wb") as output:
                try:
                    self.child = subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "motion.worker",
                            "--workspace",
                            str(self.workspace),
                            "--study",
                            study,
                            "--attempt",
                            str(attempt),
                            "--owned",
                        ],
                        cwd=ROOT,
                        stdin=subprocess.PIPE,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                    )
                    expiry = time.monotonic() + 90
                    while self.child.poll() is None:
                        if self.stopped.wait(0.1) or time.monotonic() >= expiry:
                            self.child.stdin.close()
                            try:
                                self.child.wait(timeout=3)
                            except subprocess.TimeoutExpired:
                                self.child.kill()
                            break
                    code = self.child.wait(timeout=5)
                    self.child.stdin.close()
                    if code and not self.stopped.is_set():
                        self.store.fail(
                            study,
                            attempt,
                            f"Worker ended with code {code}; inspect local log",
                        )
                except Exception as error:
                    self.store.fail(study, attempt, str(error))
                finally:
                    if self.child and self.child.poll() is None:
                        self.child.kill()
                        self.child.wait(timeout=5)
                    self.child = None

    def close(self):
        self.stopped.set()
        self.thread.join(timeout=10)
        if self.thread.is_alive():
            raise RuntimeError("worker owner failed to stop within shutdown budget")
