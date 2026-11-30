import argparse
import os
import sys
import threading
import time
from pathlib import Path

from .engine import Engine
from .store import Store


def work(workspace, study, attempt, pause=None):
    store = Store(Path(workspace) / "studies.sqlite")
    engine = Engine(workspace)
    row = store.get(study)
    if (
        row["state"] != "running"
        or row["attempt"] != attempt
        or row["identity"] != engine.identity
    ):
        raise RuntimeError("worker claim identity no longer current")

    def cancelled():
        current = store.get(study)
        return (
            current["cancel_requested"]
            or current["attempt"] != attempt
            or current["state"] != "running"
        )

    try:
        report = engine.analyze(row["scenario"], cancelled)
        if pause:
            Path(pause).write_text(f"{study}:{attempt}\n", encoding="utf-8")
            while True:
                time.sleep(0.05)
        store.publish(study, attempt, report, engine.identity)
    except Exception as error:
        store.fail(study, attempt, error)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--study", required=True)
    parser.add_argument("--attempt", required=True, type=int)
    parser.add_argument("--owned", action="store_true")
    parser.add_argument(
        "--pause-before-publish",
        type=Path,
        help="Private process-kill drill, never an HTTP option",
    )
    args = parser.parse_args()
    if args.owned:

        def watch():
            # A blocked BufferedReader owns a lock that can abort normal Python
            # interpreter shutdown. Read the private OS descriptor directly.
            while os.read(sys.stdin.fileno(), 1):
                pass
            os._exit(71)

        threading.Thread(target=watch, daemon=True).start()
    work(args.workspace, args.study, args.attempt, args.pause_before_publish)
