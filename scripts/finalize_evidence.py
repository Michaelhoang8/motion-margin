"""Reconcile retained studies, source hashes and local links, then inventory publication files."""

import gzip
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote

from verify_study import verify

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".git", ".runtime", ".venv", "node_modules", "__pycache__", ".ruff_cache"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    checked = []
    snapshots = json.loads((ROOT / "evidence/methods/manifest.json").read_text())["methods"]

    def reconcile(document):
        report = document.get("report", document)
        snapshot = snapshots.get(report["method_identity"])
        method_root = None
        if snapshot:
            assert snapshot["sources"] == report["binding"]["sources"], "snapshot binding"
            method_root = ROOT / "evidence/methods" / snapshot["path"]
            assert method_root.resolve().is_relative_to((ROOT / "evidence/methods").resolve())
        result = verify(document, method_root=method_root)
        result["method_scope"] = "explicit archived source snapshot" if snapshot else "current checkout"
        return result

    qualified = list((ROOT / "evidence/qualification").glob("*.json.gz"))
    qualified.extend((ROOT / "evidence/native-guard").glob("qualification-*/*.json.gz"))
    qualified.extend((ROOT / "evidence/ci").glob("native-recovery-*/*.json.gz"))
    for path in sorted(qualified):
        document = json.loads(gzip.decompress(path.read_bytes()))
        checked.append(
            {"path": path.relative_to(ROOT).as_posix(), "oracle": reconcile(document)}
        )
    browser_studies = list((ROOT / "evidence/browser").glob("*study*.json*"))
    browser_studies.extend((ROOT / "evidence/native-guard").glob("browser-*-study.json"))
    browser_studies.extend((ROOT / "evidence/ci").glob("real-browser-workflow/study.json"))
    browser_studies.extend((ROOT / "evidence/ci").glob("responsive-*/browser/study.json"))
    if (ROOT / "evidence/browser-study.json").exists():
        browser_studies.append(ROOT / "evidence/browser-study.json")
    for path in sorted(browser_studies):
        raw = path.read_bytes()
        if path.suffix == ".gz":
            raw = gzip.decompress(raw)
        checked.append(
            {
                "path": path.relative_to(ROOT).as_posix(),
                "oracle": reconcile(json.loads(raw)),
            }
        )
    assert len(checked) >= 3, "missing complete qualification studies"
    tests = json.loads((ROOT / "evidence/tests/result.json").read_text())
    followup_path = ROOT / "evidence/frontend-followup.json"
    followup = json.loads(followup_path.read_text()) if followup_path.exists() else None
    mobile_path = ROOT / "evidence/mobile-followup.json"
    mobile = json.loads(mobile_path.read_text()) if mobile_path.exists() else None
    for name, digest in tests["source_sha256"].items():
        actual = sha(ROOT / name)
        if actual != digest:
            mobile_change = mobile and mobile["changes"].get(name)
            assert (
                (mobile_change
                and digest == mobile_change["before_sha256"]
                and actual == mobile_change["after_sha256"]
                and mobile["syntax_exit_code"] == 0)
                or (followup
                and name == followup["path"]
                and digest == followup["before_sha256"]
                and actual == followup["after_sha256"]
                and followup["syntax_exit_code"] == 0)
            ), "test source changed without scoped follow-up: " + name
    font_manifest = json.loads((ROOT / "web/fonts/manifest.json").read_text())
    for entry in font_manifest["files"]:
        assert sha(ROOT / "web/fonts" / entry["file"]) == entry["sha256"], (
            "font identity"
        )
    links = []
    for path in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            if link.startswith(("https://", "http://", "#")):
                continue
            target = (path.parent / unquote(link.split("#")[0])).resolve()
            assert target.exists(), f"broken link in {path.name}: {link}"
            links.append(link)
    inventory = []
    for path in sorted(ROOT.rglob("*")):
        relative = path.relative_to(ROOT)
        if (
            not path.is_file()
            or set(relative.parts) & EXCLUDED
            or relative.as_posix() == "evidence/inventory.json"
        ):
            continue
        inventory.append(
            {
                "path": relative.as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha(path),
            }
        )
    report = {
        "schema": 1,
        "status": "passed",
        "verified_studies": checked,
        "checked_local_links": len(links),
        "files": inventory,
    }
    (ROOT / "evidence/inventory.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                "status": "passed",
                "verified_studies": len(checked),
                "files": len(inventory),
                "local_links": len(links),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    run()
