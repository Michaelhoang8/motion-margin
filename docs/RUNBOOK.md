# Operating the local workbench

Use the commands in the root README to install the pinned dependencies, build the native scanner and launch the loopback service. The portable Windows compiler fetch is optional if a compatible local C++17 compiler is already available. The fetch script verifies a fixed SHA-256 before extracting only within its owned toolchain directory.

## Investigate a release difference

1. Create an unmodified publisher analysis. Both complete source exports are verified and scanned.
2. Select `CAN/VehicleSpeed`. The paired value traces overlap because source value bits match.
3. Switch to **Source clocks**. The two independent vertical scales expose original clock quantization versus revised elapsed time. Read the full raw numeric value and next-float spacing in **Raw sample**.
4. Open **Quality findings** for the original release. Select an inclusive repeated-clock interval; the timeline zooms around that evidence.
5. Open field metadata. Compare the publisher's time/data description with the explicit adopted value/time profile.
6. Save a review with a concrete downstream decision. A second reviewer using an old revision gets a conflict, and their typed note remains available. Reload the study to obtain the latest revision before intentionally resubmitting.
7. Download the study and verify it with `python scripts/verify_study.py path/to/export.json`.

For added GPS fields, select `Math/Latitude_Vehicle`. The original release has no counterpart. The apostrophe unit is displayed without inventing a map. For the fault exercise, choose the authored study, `CAN/VehicleSpeed`, and the with-GPS quality findings. The native source ordinal remains distinct from retained tape position.

## Crash, cancellation and identity changes

Only one service may own a workspace. A second process fails with an ownership-lock error; use a distinct workspace for independent experiments. Normal Ctrl+C closes the controller's owned worker and native process while preserving the database and verified source cache.

An abrupt process kill before result publication leaves a running claim with no visible report. Restarting the same workspace requeues that claim and increments its attempt. Completed reports and reviews remain immutable. A method or source change prevents the old queued job from silently using new code; it fails closed with instructions to create a new study.

Cancellation does not undo completed analysis. If it wins the publication transaction, the result remains absent. If completion wins, cancellation conflicts. Native timeouts kill/reap the owned child before reporting failure; another analysis can run afterward.

Run `python scripts/qualify.py --output .runtime/my-qualification` to reproduce process-kill and EOF cases in a fresh temporary workspace. It retains compressed complete reports and independent oracle output. This command never mutates the UI's workspace.

## Storage and service limits

The source files occupy roughly 14 MB compressed and 58 MB decoded. Analysis writes an approximately 150 MB temporary binary tape. Accepted source bytes are held in memory so later cache replacement cannot change a source-bound report. Plan several hundred megabytes of working disk and memory per running service/worker; OS cache and total process memory are not capped by the application.

The loopback server supports 200 studies per workspace and 99 review revisions per signal. Create a new workspace when retaining another independent collection. It does not delete old studies automatically. No authentication, remote multi-user deployment or arbitrary uploaded HDF parser is provided.

Native binary/source mismatches require rebuilding with `scripts/build_native.py`. Publisher or license hash mismatches require restoring the pinned source files, not editing the manifest to suppress verification. All method-bound files use LF line endings.

## Legacy numerical app

The original Kalman/RTS app is available at `/legacy/` on the main service. It uses authored model examples, not the recorded HDF drive. Its retained historical screenshots and SVG exports describe the earlier implementation. The legacy algorithm is not silently applied to the real telemetry, and no physical vehicle truth is inferred from its synthetic examples.
