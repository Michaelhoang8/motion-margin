"""Run the local offline export-quality workbench on loopback."""

import argparse
from pathlib import Path

from motion.engine import Controller, Engine, WorkspaceLock
from motion.http import Server, Service
from motion.store import Store
from motion.worker import work


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path(".runtime/demo"))
    parser.add_argument("--port", type=int, default=8915)
    parser.add_argument("--analyze", choices=("publisher", "authored-faults"))
    args = parser.parse_args()
    workspace = args.workspace.resolve()
    with WorkspaceLock(workspace):
        engine = Engine(workspace)
        store = Store(workspace / "studies.sqlite")
        if args.analyze:
            import uuid

            study = store.create(
                {
                    "request_key": uuid.uuid4().hex,
                    "title": "Do the two copies match?"
                    if args.analyze == "publisher"
                    else "Authored fault exercise",
                    "scenario": args.analyze,
                },
                engine.identity,
            )
            store.recover()
            while claim := store.claim(engine.identity):
                work(workspace, *claim)
            print(study, flush=True)
            return
        controller = Controller(workspace, store, engine)
        service = Server(("127.0.0.1", args.port), Service(store, engine))
        controller.start()
        print(f"Motion Margin: http://127.0.0.1:{service.server_port}", flush=True)
        try:
            service.serve_forever(poll_interval=0.2)
        except KeyboardInterrupt:
            pass
        finally:
            service.server_close()
            controller.close()


if __name__ == "__main__":
    main()
