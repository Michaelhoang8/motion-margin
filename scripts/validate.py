"""Retain exact local test execution and source inventory without touching the UI workspace."""

import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evidence/tests"
OUT.mkdir(parents=True, exist_ok=True)
commands = [
    (
        "python-core",
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        ROOT,
    ),
    (
        "legacy-node",
        ["node", "--test", "--test-reporter=tap", "legacy/tests/core.test.js"],
        ROOT,
    ),
    (
        "legacy-http",
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        ROOT / "legacy",
    ),
    ("frontend-syntax", ["node", "--check", "web/app.js"], ROOT),
]
results = []
for name, command, cwd in commands:
    start = time.perf_counter()
    execution = subprocess.run(
        command, cwd=cwd, capture_output=True, timeout=120, check=False
    )
    raw = execution.stdout + execution.stderr
    (OUT / (name + ".log")).write_bytes(raw.replace(b"\r\n", b"\n"))
    output = raw.decode("utf-8", errors="replace")
    count = re.search(r"Ran (\d+) tests?", output) or re.search(
        r"# tests (\d+)", output
    )
    results.append(
        {
            "name": name,
            "command": [
                "python" if part == sys.executable else part for part in command
            ],
            "cwd": cwd.relative_to(ROOT).as_posix(),
            "exit_code": execution.returncode,
            "tests": int(count.group(1)) if count else None,
            "seconds": time.perf_counter() - start,
        }
    )
    print(name, execution.returncode, count.group(1) if count else "syntax", flush=True)
    if execution.returncode:
        print(output)
        raise SystemExit(execution.returncode)
sources = {
    p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
    for folder in ("motion", "cpp", "web", "tests")
    for p in sorted((ROOT / folder).rglob("*"))
    if p.is_file()
    and p.suffix in (".py", ".cpp", ".js", ".css", ".html")
    and "__pycache__" not in p.parts
}
report = {
    "schema": 1,
    "at": datetime.now(timezone.utc).isoformat(),
    "platform": sys.platform,
    "python": sys.version,
    "results": results,
    "source_sha256": sources,
    "scope": "Actual temporary-fixture tests and local native execution; no live UI workspace or browser automation",
}
(OUT / "result.json").write_text(
    json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
)
