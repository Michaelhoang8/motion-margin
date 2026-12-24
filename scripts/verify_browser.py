"""Hosted-only actual Chromium workflow; use a local browser for QA."""

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

if os.environ.get("CI") != "true":
    raise SystemExit("Hosted CI only; use a browser for local browser inspection.")

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".runtime/browser-artifacts"
OUT.mkdir(parents=True, exist_ok=True)
base = "http://127.0.0.1:18915"
log = (OUT / "server.log").open("wb")
child = subprocess.Popen(
    [
        sys.executable,
        "run.py",
        "--workspace",
        str(OUT / "workspace"),
        "--port",
        "18915",
    ],
    cwd=ROOT,
    stdout=log,
    stderr=subprocess.STDOUT,
)
try:
    expiry = time.monotonic() + 30
    while True:
        try:
            with urllib.request.urlopen(base + "/api/studies", timeout=1) as response:
                assert response.status == 200
            break
        except (OSError, AssertionError):
            if child.poll() is not None or time.monotonic() > expiry:
                raise RuntimeError("browser service did not become ready")
            time.sleep(0.2)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1440, "height": 1000},
            record_video_dir=str(OUT / "recording"),
        )
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base)
        page.get_by_role("button", name="New study", exact=True).click()
        dialog = page.get_by_role("dialog", name="New analysis", exact=True)
        expect(dialog).to_be_visible()
        dialog.get_by_label("Study name", exact=True).fill(
            "Hosted / publisher revision review"
        )
        dialog.get_by_role("button", name="Run analysis", exact=True).click()
        expect(page.locator("#study-state")).to_have_text("completed", timeout=60000)
        expect(page.locator("#raw-sample")).to_contain_text("Original release")
        page.evaluate("document.fonts.ready")
        bit_rows = page.locator(".sample-release .bits").first.evaluate(
            "e=>new Set([...e.children].map(x=>x.getBoundingClientRect().top)).size"
        )
        assert bit_rows == 1
        page.get_by_role("button", name="Source clocks", exact=True).click()
        page.screenshot(path=str(OUT / "source-clocks.png"), full_page=True)
        clipped = page.locator("#trace").evaluate(
            "svg=>[...svg.querySelectorAll('text')].some(t=>t.getBBox().x<0)"
        )
        assert not clipped
        page.get_by_role("button", name="Quality findings", exact=True).click()
        expect(page.locator("#findings")).to_contain_text("24,778")
        page.locator(".range-button").first.click()
        page.get_by_role("button", name="Review record", exact=True).click()
        page.get_by_label("Reason", exact=True).fill(
            "Original clock precision limits downstream timing interpretation."
        )
        page.get_by_role("button", name="Save review", exact=True).click()
        expect(page.locator("#review-history")).to_contain_text("revision 1")
        page.screenshot(path=str(OUT / "review.png"), full_page=True)
        with page.expect_download() as download:
            page.get_by_role("link", name="Export study", exact=True).click()
        download.value.save_as(str(OUT / "study.json"))
        subprocess.run(
            [
                sys.executable,
                "scripts/verify_study.py",
                str(OUT / "study.json"),
                "--report",
                str(OUT / "oracle.json"),
            ],
            cwd=ROOT,
            check=True,
            timeout=60,
        )
        page.get_by_role("button", name="Source & interpretation", exact=True).click()
        expect(
            page.get_by_role("dialog", name="Source & interpretation", exact=True)
        ).to_be_visible()
        page.get_by_role("dialog").get_by_role(
            "button", name="Close", exact=True
        ).click()
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Raw sample", exact=True).click()
        page.get_by_role("button", name="Full drive", exact=True).click()
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        mobile_axis = page.locator("#trace").evaluate(
            """svg => {
                const ticks = [...svg.querySelectorAll('.x-tick')].map(e => {
                    const r = e.getBoundingClientRect();
                    return {left:r.left, right:r.right, text:e.textContent};
                });
                const bounds = svg.getBoundingClientRect();
                return {ticks, nonoverlap:ticks.every((t,i) =>
                    t.left >= bounds.left && t.right <= bounds.right &&
                    (!i || t.left - ticks[i-1].right >= 6))};
            }"""
        )
        assert len(mobile_axis["ticks"]) >= 2 and mobile_axis["nonoverlap"], mobile_axis
        mobile_samples = page.locator(".sample-numbers").evaluate_all(
            """nodes => nodes.map(e => {
                const boxes = [...e.children].map(c=>c.getBoundingClientRect());
                return {stacked:boxes.length===2 &&
                    Math.abs(boxes[0].left-boxes[1].left)<1 &&
                    boxes[1].top>=boxes[0].bottom-1,
                    valuesFit:[...e.querySelectorAll('dd')].every(d=>d.scrollWidth<=d.clientWidth)};
            })"""
        )
        assert mobile_samples and all(r["stacked"] and r["valuesFit"] for r in mobile_samples), mobile_samples
        page.screenshot(path=str(OUT / "mobile.png"), full_page=True)
        page.get_by_role("link", name="Legacy Kalman / RTS study", exact=True).click()
        expect(page.locator("#chart")).to_be_visible()
        assert not errors, errors
        (OUT / "result.json").write_text(
            json.dumps(
                {
                    "schema": 1,
                    "status": "passed",
                    "page_errors": errors,
                    "normal_owned_worker": "completed",
                    "bit_strip_rows": bit_rows,
                    "axis_labels_clipped": clipped,
                    "desktop": [1440, 1000],
                    "mobile": [390, 844],
                    "mobile_axis_geometry": mobile_axis,
                    "mobile_sample_geometry": mobile_samples,
                    "recording": "Automated browser workflow; not manual development or vehicle operation",
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        context.close()
        browser.close()
finally:
    child.terminate()
    try:
        child.wait(timeout=8)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=5)
    log.close()
