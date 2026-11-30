# Validation record

Local verification was executed on Windows with Python 3.13.17, h5py 3.15.1, NumPy 2.3.5 and the actual Clang 23.1.6 native scanner. Build flags and exact source/binary hashes are in [qualification.json](../evidence/qualification/qualification.json). Timing observations describe local cached files, not a benchmark against other implementations or hardware.

## Retained execution

| Check | Actual scope |
| --- | --- |
| New Python suite | 33 tests: real native binary contract, exact float bits, bounded intervals, raw-HDF oracle, source cache mutation, native timeout/reaping, idempotency/CAS/cancel races, actual loopback HTTP |
| Legacy numerical suite | Six unchanged Node tests, including an independent dense Gaussian posterior reference across irregular studies |
| Legacy HTTP | One existing allowlist/Host/HEAD test, run from `legacy/` |
| Publisher analysis | Normal owned worker exits 0; all 303 two-column channels and 7,509,249 rows independently reconciled |
| Authored-fault analysis | Separate derived tape; complete independent rule counts, ranges and source comparisons reconciled |
| Kill-before-publication | Actual paused worker PID killed; report absent before kill; restart completes attempt 2 with one complete immutable report |
| Owner disappearance | Private stdin pipe closed; worker exits 71; cancellation/recovery leaves no partial report |
| SQL views | Both complete studies expose 303 signal rows, 7,509,249 analyzed rows and 2,850,045 matching CAN values through SQLite JSON views |

The original three retained compressed study exports use the preserved pre-fix source snapshot. Their bytes and method identities were not rewritten:

```sh
python scripts/verify_study.py --method-snapshot evidence/methods/dc37dc417474c6640cc8be1ce6e9ab0cfcb8c548c834761d14439b3d89fac7e1 evidence/qualification/publisher.json.gz
python scripts/verify_study.py --method-snapshot evidence/methods/dc37dc417474c6640cc8be1ce6e9ab0cfcb8c548c834761d14439b3d89fac7e1 evidence/qualification/authored-faults.json.gz
python scripts/verify_study.py --method-snapshot evidence/methods/dc37dc417474c6640cc8be1ce6e9ab0cfcb8c548c834761d14439b3d89fac7e1 evidence/qualification/recovered.json.gz
```

The oracle imports no application code. It decompresses original HDF files, checks publisher MD5 and SHA-256, decodes with h5py, computes native statistics and inclusive interval runs with NumPy, verifies exact signal inventories, and compares every shared source value bit pattern. Mutation regressions demonstrate rejection of a missing signal, altered count and changed source binding.

Peer source review independently confirmed the frozen-source identity, all 115 shared CAN arrays, the metadata contradiction and the unit limitation. A separate lifecycle review identified two issues that were fixed: reopening mutable cached HDF bytes after verification, and a buffered stdin watcher that could interfere with normal interpreter shutdown. The current implementation retains accepted source bytes and reads the owner pipe with `os.read`. Tests and normal owned-worker qualification exercise the corrected boundaries.

## Browser and hosted scope

The root reviewer completed actual local CUA interactions and retained 13 screenshots, including a real stale-review conflict with preserved input. The browser-created publisher study completed its normal owned-worker attempt, saved one explained review, and downloaded its native JSON. The independent raw-HDF oracle and read-only SQLite reconciliation both passed. Actual mobile document client/scroll width was 375 at a requested 390×844 viewport, and main/legacy browser warning and error logs were empty. [Browser session](../evidence/browser-session.json), [capture manifest](screenshots/manifest.json), [browser oracle](../evidence/browser-oracle.json), and [SQLite check](../evidence/browser-sqlite-check.json) retain these separately from terminal qualification. The final tick-label correction was display-only; [its targeted follow-up](../evidence/frontend-followup.json) records the exact UI source change without claiming another full numerical run. The hosted Chromium workflow creates a real study through the UI, reviews a clock finding, downloads and independently verifies its export, checks bit-strip/axis geometry, visits the source dialog, tests mobile overflow, and records the session.

Hosted Windows/Linux native jobs and hosted browser execution are defined in [.github/workflows/test.yml](../.github/workflows/test.yml). A definition is not a passing result; actual run/commit metadata and a recording are retained after those jobs execute. No local Playwright run is claimed.

Process-termination tests do not establish power-loss durability, kernel/filesystem reliability, CAN network timing, physical sensor health or hardware certification. Screenshots and automated recordings show application operation; they do not represent manual development history, an employer project or a live vehicle test.

## Native shutdown follow-up

The initial hosted Linux job uncovered a C++ buffered-stdin shutdown deadlock that the earlier Windows runs did not expose. Two focused owned-process tests now require successful and rejected scans to exit while the parent keeps stdin open. The unchanged numeric scan and new lifecycle fix passed all 33 Python tests and four actual recovery scenarios on local Windows and isolated Linux, with no increase to the 30-second scan deadline. [Detailed reproduction, fix and method scope](NATIVE_GUARD_FIX.md) and [source-bound evidence](../evidence/native-guard/followup.json) separate these runs from the original browser session.

A fourteenth actual CUA capture records a fresh post-fix publisher study completed on attempt 1. Its [native export](../evidence/native-guard/browser-postfix-study.json) and [independent source/SQLite proof](../evidence/native-guard/browser-postfix-oracle.json) bind the corrected method without rewriting the original browser evidence.
