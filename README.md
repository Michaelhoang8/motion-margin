# Motion Margin

An offline vehicle-data quality workbench comparing two genuine publisher exports of the same recorded drive. Inspect signal values, collapsed clocks, exact IEEE representations, metadata contradictions and source-bound review decisions.

**Real source:** [Vehicle CAN bus data](https://zenodo.org/records/2658168) and its [with-GPS release](https://zenodo.org/records/2661316), by Christian Kaiser, Alexander Stocker and Andreas Festl, CC BY 4.0. Both complete trip files are retained without altering their HDF bytes. The optional fault exercise is clearly authored on a derived tape.

## What it does

- Runs an actual C++17 scanner over **7,509,249 rows in 303 two-column signals**, through a bounded little-endian tape carrying exact float bits.
- Compares all 150 shared value channels; the **115 CAN channels contain 2,850,045 identical values** across the two frozen releases.
- Links signal and source-clock plots to inclusive quality intervals, exact samples, bit fields, float spacing and original metadata.
- Detects repeated/regressed clocks, qualified elapsed-clock gaps, nonfinite values and authored derived-row ordering faults. Unchanged values are observations, not automatic physical sensor failures.
- Publishes complete studies atomically in SQLite, fences stale worker attempts, and supports append-only reviews with expected revisions and idempotency keys.
- Exposes read-only SQL views for signal quality and release comparison. [Example queries](docs/QUERIES.sql) reconcile the complete published report.
- Independently verifies every native statistic and interval from raw HDF with NumPy, without importing application code.

The original clock's five distinct float32 values do **not** establish packet loss. The metadata's column-order description contradicts the arrays, so the adopted value/time profile is explicit and reviewable. GPS unit tokens remain unconverted. No DBC decoding, live vehicle writes, ECU diagnosis, absolute timezone inference or production certification is claimed.

## App in practice

[Watch the actual automated browser workflow](evidence/ci/responsive-46332331396/browser/workflow.mp4) · [Hosted Windows/Linux results and recording provenance](docs/CI.md)

These are actual browser captures of the working local app, using licensed recorded telemetry and explicitly labeled authored faults. [Capture manifest](docs/screenshots/manifest.json) records dimensions, exact hashes and UI source identities. [Browser session](evidence/browser-session.json), [native download](evidence/browser-study.json), [independent HDF oracle](evidence/browser-oracle.json) and [read-only SQLite reconciliation](evidence/browser-sqlite-check.json) bind the screenshots to real execution.

![Recorded signal comparison and exact IEEE sample inspection](docs/screenshots/signal.jpg)

![Original quantized clock versus revised elapsed clock](docs/screenshots/clocks.jpg)

<details>
<summary>All workflow screenshots: source, faults, reviews, mobile and legacy</summary>

**Create an actual source-bound analysis.**

![Create an actual source-bound analysis](docs/screenshots/new-study.jpg)

**Inspect original repeated-clock intervals.**

![Inspect original repeated-clock intervals](docs/screenshots/repeated-clock.jpg)

**Save a report-bound review.**

![Save a report-bound review](docs/screenshots/review.jpg)

**Reject a genuine stale review while preserving its note.**

![Reject a genuine stale review while preserving its note](docs/screenshots/review-conflict.jpg)

**Inspect durable worker and publication history.**

![Inspect durable worker and publication history](docs/screenshots/execution.jpg)

**Inspect separately labeled authored fault findings.**

![Inspect separately labeled authored fault findings](docs/screenshots/authored-findings.jpg)

**Compare an authored NaN and its exact numeric bits.**

![Compare an authored NaN and its exact numeric bits](docs/screenshots/nonfinite.jpg)

**Inspect publisher attribution and the column interpretation.**

![Inspect publisher attribution and the column interpretation](docs/screenshots/source.jpg)

**Inspect the added GPS field without inventing units.**

![Inspect the added GPS field without inventing units](docs/screenshots/gps-field.jpg)

**Use the responsive mobile workbench.**

![Readable mobile clock labels and stacked exact numeric fields](docs/screenshots/mobile-responsive.jpg)

The [earlier mobile capture](docs/screenshots/mobile.jpg) remains available. The refreshed view uses plot-width-aware tick spacing and stacks long numeric values; [measured browser geometry](evidence/mobile-geometry.json) records the 390-pixel viewport.

**Use the preserved dark Kalman and RTS app.**

![Use the preserved dark Kalman and RTS app](docs/screenshots/legacy.jpg)

**Verify a fresh study after the native process-ownership fix.**

![Fresh post-fix publisher study completed on its first owned worker attempt](docs/screenshots/postfix-execution.jpg)

The additional post-fix capture binds a new actual UI-created study to its [native download and independent source/SQLite check](evidence/native-guard/browser-postfix-oracle.json). The original thirteen captures remain unchanged.

The conflict screenshot preserves the actual rejected-save state immediately before the X-axis endpoint-label fix. That display-only change did not alter the analysis method or exported report. Other plot captures were refreshed. The legacy screenshot uses its separate authored example, not the recorded vehicle data.

</details>

## Run locally

Python 3.13 and a C++17 compiler are required. Node 24 is used only for the preserved legacy numerical tests. No account, cloud service or database server is needed.

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/build_native.py --compiler g++
python run.py --workspace .runtime/demo --analyze publisher
python run.py --workspace .runtime/demo --analyze authored-faults
python run.py --workspace .runtime/demo --port 8915
```

On Windows, use the checksum-pinned portable compiler instead of the `g++` build line:

```powershell
python scripts/fetch_windows_toolchain.py
python scripts/build_native.py --compiler .runtime/toolchain/llvm-mingw-20261117-ucrt-x86_64/bin/clang++.exe
```

Open `http://127.0.0.1:8915`. Start with **CAN/VehicleSpeed → Source clocks → Quality findings**. Click an interval, inspect its exact raw value, and save a review. Select the authored study and the with-GPS release to examine injected row ordering and reset cases. Export downloads the immutable report, review receipts and worker events.

The original Kalman filter/RTS smoothing app, engine and tests are preserved under [legacy/](legacy/README.md) and served at `/legacy/`. Its presentation now uses the required dark theme and bundled fonts; its numerical engine is unchanged. Historical legacy screenshots remain labeled as historical evidence in that directory.

## Verification

```sh
python -m unittest discover -s tests -v
npm test
npm run check
python scripts/qualify.py --output .runtime/my-qualification
python scripts/verify_study.py .runtime/my-qualification/recovered.json.gz
```

Run the original HTTP test from `legacy/` with `python -m unittest discover -s tests -v`.

Retained local evidence covers **33 new Python tests**, **6 unchanged legacy Node tests**, **1 legacy HTTP test**, complete independent source reconciliation, two normal owned-worker runs, a real kill-before-publication/restart, and owner-pipe EOF recovery. [Qualification evidence](evidence/qualification/qualification.json), [publisher oracle](evidence/qualification/publisher-oracle.json), [authored-fault oracle](evidence/qualification/authored-faults-oracle.json) and [recovery oracle](evidence/qualification/recovery-oracle.json) give the actual execution scope. The initial hosted Linux run exposed a native shutdown deadlock. The [descriptor-ownership fix](docs/NATIVE_GUARD_FIX.md) now passes the 33-test suite and four recovery scenarios on both local Windows and isolated Linux. The original browser exports and screenshots retain their captured method. Hosted follow-up success is recorded only after execution.

## Engineering context

This rebuild is grounded in Geotab's official **Vehicle Systems Engineering** posting in Waterloo, Ontario, verified on November 29, 2026. It asks for 1–3 years of relevant experience and names vehicle data quality, analytical tools and embedded engineering skills. It is an in-office role reference, not an affiliation or claim of employer work. [Exact job source and mapping](docs/job-source.json).

- [Source provenance, license and interpretation](docs/PROVENANCE.md)
- [Architecture, lifecycle and limits](docs/ARCHITECTURE.md)
- [Runbook and recovery](docs/RUNBOOK.md)
- [Validation scope](docs/VALIDATION.md)
- [Conversational interview guide](docs/INTERVIEW.md)

Code is MIT licensed. Data use CC BY 4.0; locally bundled Chakra Petch and Overpass Mono use the SIL Open Font License. Their original notices and source hashes are retained.
