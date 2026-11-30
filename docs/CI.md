# Hosted execution evidence

[Run 46330650449](https://github.com/Michaelhoang8/motion-margin/actions/runs/46330650449) passed the native Linux, native Windows and Chromium browser jobs at commit `3d143d7ff6090002e1ff76676020ed9fb476310d`.

The native jobs exercised the publisher and authored-fault studies, interrupted publication and recovery, and owner loss. All six retained native study reports and the browser's downloaded study were independently rechecked locally against the original HDF bytes; every report reconciled 7,509,249 rows, 303 signals and 2,850,045 identical shared CAN values. [Rechecked results](../evidence/ci/rechecked/) are separate from the original CI outputs.

## Recording

[Watch the actual browser workflow (MP4, 9 seconds)](../evidence/ci/real-browser-workflow/workflow.mp4). The [original WebM](../evidence/ci/real-browser-workflow/recording/56939fb692dd5bc1557a1af77f74bebf.webm) is retained unchanged. This is automated UI execution: creating a study, inspecting clocks and samples, saving a review, downloading the resulting study and checking mobile layout. It is not a recording of manual development or vehicle operation. The original capture is 800 × 554; the MP4 preserves its dimensions and duration. [Transcode and probe record](../evidence/ci/real-browser-workflow/recording.json).

![Hosted browser: source-clock comparison and exact values](../evidence/ci/real-browser-workflow/source-clocks.png)

![Hosted browser: saved report-bound review](../evidence/ci/real-browser-workflow/review.png)

The original [mobile capture](../evidence/ci/real-browser-workflow/mobile.png) is retained as run evidence. Later visual review found crowded X-axis tick labels and adjacent long numeric fields on that narrow layout; it is not presented as the final mobile view.

## Provenance

[Run metadata](../evidence/ci/run.json) retains the three job results, original artifact identifiers and GitHub's artifact ZIP digests. [Retention manifest](../evidence/ci/retention.json) hashes the 22 original retained files. Duplicate HDF copies and the temporary browser workspace database were omitted; the complete immutable browser study, review receipts, worker events, native reports and original source files remain available in the repository. Rechecked outputs and the viewing transcode are separately identified derived files.

The earlier Linux shutdown failure and its actual correction are documented in [NATIVE_GUARD_FIX.md](NATIVE_GUARD_FIX.md). These successful results do not replace or rewrite that history.

## Responsive follow-up

[Run 46332331396](https://github.com/Michaelhoang8/motion-margin/actions/runs/46332331396) passed all three jobs after the mobile layout correction at `6c9b670c31bd3f00f7549dffaaa9a8557e43540a`. Its [browser result](../evidence/ci/responsive-46332331396/browser/result.json) measures nonoverlapping X-axis labels and stacked numeric values that fit their available width. The [actual mobile screenshot](../evidence/ci/responsive-46332331396/browser/mobile.png), [immutable study recheck](../evidence/ci/responsive-46332331396/browser-study-rechecked.json), [run metadata](../evidence/ci/responsive-46332331396/run.json) and [original file hashes](../evidence/ci/responsive-46332331396/retention.json) are retained separately.

[Watch the corrected browser workflow (6.92 seconds)](../evidence/ci/responsive-46332331396/browser/workflow.mp4). Its [recording manifest](../evidence/ci/responsive-46332331396/browser/recording.json) identifies the unchanged original WebM and the same-duration viewing transcode. The preceding nine-second recording remains historical evidence of the earlier UI.
