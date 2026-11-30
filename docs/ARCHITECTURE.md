# Execution and state boundaries

The browser investigates two accepted source snapshots. Python verifies source manifests, compressed bytes, original HDF bytes and publisher metadata, then keeps the exact accepted HDF bytes in memory. h5py decodes that snapshot for both execution and inspection. Replacing a cache file after initialization cannot alter a sample while retaining the original identity.

An analysis streams each two-column channel into a versioned little-endian tape. Each record carries a derived source ordinal and exact IEEE value/clock bits. A real C++ process reads the tape from disk, validates shape and bounds, and emits statistics plus contiguous issue intervals. Python independently compares all shared source value arrays. The output is then published into SQLite in one transaction.

```text
Frozen HDF + source/metadata/license hashes
                 |
        accepted immutable bytes
                 |
        Python extraction/profile
                 |
      owned tape file, exact IEEE bits
                 |
       real C++ stream scanner
                 |
       complete method-bound report
                 |
     SQLite atomic terminal publication
                 |
   timeline / raw inspector / review history
```

## Durable study state

`queued → running(attempt) → completed | failed | cancelled` is recorded in SQLite with WAL and `synchronous=FULL`. An operating-system file lock allows one controller for a workspace. It does not establish distributed ownership across machines or hostile network filesystems.

Submission keys bind exact request content and source/method identity. Concurrent retries return one study; changed input under the same key conflicts. A worker claim increments an attempt number. Publication checks state, attempt and identity in the same immediate transaction as storing the complete report and completion event. A stale attempt cannot replace a newer result.

Cancellation and publication serialize on that transaction. If cancellation wins, no report is published. If publication wins, later cancellation conflicts rather than erasing a valid result. Completed studies cannot be updated by application SQL. Review receipts are separate, append-only rows with an expected per-signal revision, a request key and the immutable report hash. A lost response can be retried for the original receipt; concurrent different edits at the same revision have one winner.

After owner termination, a new controller requeues unfinished attempts. A method/source identity change fails the old queued job closed; the user creates a new study. Recovery repeats bounded analysis from verified sources rather than exposing an incomplete scan checkpoint. This is an atomic publication design, not a claim that every operation executes only once.

## Process ownership

The controller owns a specific Python worker handle and a private stdin pipe. The worker watches EOF on that pipe and exits when its controller disappears. The native scanner has the same private owner-pipe contract. Killing a worker closes its scanner's pipe. Normal timeout/cancellation paths kill and reap the exact child they started. No process-name scan, broad kill command or unrelated service is used.

The private worker `--pause-before-publish` option is used only by the executable qualification script. It is not an HTTP parameter. The qualification kills the paused process after complete analysis but before any result is visible, then verifies a fresh attempt publishes one complete report. Another drill closes the owner pipe and verifies exit code 71. These are process-termination tests, not power-loss, storage-hardware or filesystem certification.

## Native and service bounds

- Native tape: 384 channels maximum, 100,000 rows per channel, 8,000,000 total rows, 192-byte ASCII labels, valid float32/float64 widths, canonical float32 words, and no trailing bytes.
- Native reports retain the first 32 contiguous intervals per rule and channel. Counts and total-interval counts cover all rows; truncation is explicit.
- Each analyzed channel keeps a bounded set of distinct finite clock bit patterns, rather than retaining every source record in native memory.
- The actual tape is about 150 MB. The Python source snapshot is about 58 MB plus decoded channel buffers and temporary tape construction. These are bounded inputs, not a total process-memory or OS-cache cap.
- One worker executes at a time. Native execution has a 30-second budget; the controller bounds complete worker lifetime at 90 seconds. These deadlines are availability limits, not benchmark targets.
- Eight HTTP handlers maximum; bodies are capped at 16 KiB with a two-second absolute read deadline. The workspace caps studies at 200 and each signal's review history at 99 revisions.
- The service binds loopback and checks exact Host, Origin and Fetch-Site headers. Static routes are an allowlist. It has no authentication or internet deployment claim; localhost clients and workspace files are trusted. Do not expose it to other users or use it as an arbitrary HDF parser.

The method identity binds analytical Python/C++ source bytes, source-manifest identity, profile and native build identity. UI files and test scripts are tracked separately in the final evidence inventory. Fixed LF checkout policy keeps recorded source bytes stable. The independent oracle reads the raw HDF files without importing application code and rejects altered inventories, statistics and source identities.
