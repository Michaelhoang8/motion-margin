"""Actual process-kill/owner-EOF drills in a fresh isolated workspace; retain exact exports."""

import argparse
import gzip
import json
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from verify_study import verify

from motion.engine import Engine, WorkspaceLock
from motion.source import canonical, digest
from motion.store import Store
from motion.worker import work


def wait_marker(path, child, deadline=30):
    expiry = time.monotonic() + deadline
    while not path.exists():
        if child.poll() is not None:
            raise RuntimeError(f"gated worker exited early: {child.returncode}")
        if time.monotonic() > expiry:
            raise RuntimeError("worker marker deadline")
        time.sleep(0.03)


def execute(output):
    output.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": 1,
        "at": datetime.now(timezone.utc).isoformat(),
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "scenarios": [],
    }
    with tempfile.TemporaryDirectory(prefix="motion-qualification-") as folder:
        workspace = Path(folder)
        with WorkspaceLock(workspace):
            engine = Engine(workspace)
            store = Store(workspace / "studies.sqlite")
            for scenario in ("publisher", "authored-faults"):
                study = store.create(
                    {
                        "request_key": scenario,
                        "title": "Qualification / " + scenario,
                        "scenario": scenario,
                    },
                    engine.identity,
                )
                claim = store.claim(engine.identity)
                with (workspace / (scenario + ".log")).open("wb") as log:
                    child = subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "motion.worker",
                            "--workspace",
                            str(workspace),
                            "--study",
                            claim[0],
                            "--attempt",
                            str(claim[1]),
                            "--owned",
                        ],
                        cwd=ROOT,
                        stdin=subprocess.PIPE,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                    try:
                        code = child.wait(timeout=30)
                        assert code == 0, "normal owned worker exit: " + str(code)
                    finally:
                        if child.poll() is None:
                            child.kill()
                            child.wait(timeout=5)
                        child.stdin.close()
                exported = store.get(study)
                raw = canonical(exported)
                (output / (scenario + ".json.gz")).write_bytes(
                    gzip.compress(raw, mtime=0)
                )
                check = verify(exported)
                (output / (scenario + "-oracle.json")).write_text(
                    json.dumps(check, indent=2) + "\n", encoding="utf-8"
                )
                result["scenarios"].append(
                    {
                        "kind": scenario,
                        "study": study,
                        "state": exported["state"],
                        "owned_worker_exit_code": code,
                        "report_sha256": exported["report_sha256"],
                        "export_sha256": digest(raw),
                        "oracle": check,
                    }
                )
                with store.connect() as db:
                    counts = db.execute(
                        "SELECT count(*),sum(rows) FROM signal_quality WHERE study_id=?",
                        (study,),
                    ).fetchone()
                    values = db.execute(
                        "SELECT sum(identical_values),sum(changed_values) FROM release_comparison WHERE study_id=? AND signal LIKE 'CAN/%'",
                        (study,),
                    ).fetchone()
                assert tuple(counts) == (303, 7509249)
                assert tuple(values) == (2850045, 0)
            study = store.create(
                {
                    "request_key": "kill-before-publish",
                    "title": "Killed before atomic publication",
                    "scenario": "publisher",
                },
                engine.identity,
            )
            _, attempt = store.claim(engine.identity)
            marker = workspace / "before-publish.marker"
            log = workspace / "kill.log"
            with log.open("wb") as handle:
                child = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "motion.worker",
                        "--workspace",
                        str(workspace),
                        "--study",
                        study,
                        "--attempt",
                        str(attempt),
                        "--pause-before-publish",
                        str(marker),
                        "--owned",
                    ],
                    cwd=ROOT,
                    stdin=subprocess.PIPE,
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                )
                try:
                    wait_marker(marker, child)
                    before = store.get(study)
                    assert before["state"] == "running" and before["report"] is None
                    pid = child.pid
                    child.kill()
                    code = child.wait(timeout=5)
                    child.stdin.close()
                    store.recover()
                    recovered = store.claim(engine.identity)
                    assert recovered == (study, 2)
                    work(workspace, *recovered)
                    final = store.get(study)
                    check = verify(final)
                    (output / "recovered.json.gz").write_bytes(
                        gzip.compress(canonical(final), mtime=0)
                    )
                    (output / "recovery-oracle.json").write_text(
                        json.dumps(check, indent=2) + "\n", encoding="utf-8"
                    )
                    result["scenarios"].append(
                        {
                            "kind": "process-kill-before-publication",
                            "pid": pid,
                            "exit_code": code,
                            "marker": marker.read_text().strip(),
                            "before": {
                                "state": before["state"],
                                "report": None,
                                "attempt": 1,
                            },
                            "after": {
                                "state": final["state"],
                                "attempt": final["attempt"],
                                "report_sha256": final["report_sha256"],
                            },
                            "oracle": check,
                        }
                    )
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=5)
                    child.stdin.close()
            study = store.create(
                {
                    "request_key": "owner-eof",
                    "title": "Owner pipe closure",
                    "scenario": "publisher",
                },
                engine.identity,
            )
            _, attempt = store.claim(engine.identity)
            marker = workspace / "owner.marker"
            with (workspace / "owner.log").open("wb") as handle:
                child = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "motion.worker",
                        "--workspace",
                        str(workspace),
                        "--study",
                        study,
                        "--attempt",
                        str(attempt),
                        "--pause-before-publish",
                        str(marker),
                        "--owned",
                    ],
                    cwd=ROOT,
                    stdin=subprocess.PIPE,
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                )
                try:
                    wait_marker(marker, child)
                    start = time.monotonic()
                    child.stdin.close()
                    code = child.wait(timeout=5)
                    assert code == 71
                    store.cancel(study)
                    store.recover()
                    final = store.get(study)
                    assert final["state"] == "cancelled" and final["report"] is None
                    result["scenarios"].append(
                        {
                            "kind": "owner-pipe-EOF",
                            "pid": child.pid,
                            "exit_code": code,
                            "observed_exit_seconds": time.monotonic() - start,
                            "state": final["state"],
                            "report": None,
                        }
                    )
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=5)
                    child.stdin.close()
            result["method_identity"] = engine.identity
            result["build"] = engine.build
    result["limits"] = [
        "Process termination and SQLite transaction recovery, not power-loss or filesystem fault certification",
        "Fixture fault recipe is authored; publisher files remain byte-identical",
        "Observed wall times describe this machine and cached local source reads",
    ]
    (output / "qualification.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": "passed",
                "scenarios": len(result["scenarios"]),
                "method_identity": result["method_identity"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "evidence/qualification")
    execute(parser.parse_args().output)
