# Native ownership and Linux shutdown

The initial hosted run [46329291760](https://github.com/Michaelhoang8/motion-margin/actions/runs/46329291760) passed Windows but failed Linux at the native 30-second deadline. A one-record reproduction isolated the problem: the original unowned process exited in approximately 0.007 seconds, while the owned process remained blocked after two seconds with its parent pipe still open. This was a process-lifecycle defect, not evidence that the vehicle dataset required a larger timeout.

The detached ownership watcher used `std::cin.get()`. Buffered input can retain stream locks during normal runtime teardown. It now uses `read` on POSIX and `_read` on Windows, retrying interrupted reads and exiting with code 71 on owner disappearance. The numerical helpers, tape parser and complete `scan` function are byte-equivalent after normalizing source line endings; their retained hash is in [followup.json](../evidence/native-guard/followup.json). The default scan deadline is still 30 seconds.

Two new tests keep the private stdin pipe open until the process has exited. They exercise both a valid one-record scan and a rejected envelope. They deliberately avoid `communicate()`, which would close stdin and conceal this bug. The owner-EOF test remains. Its 100,000-row fixture now uses a mutable byte buffer instead of quadratic repeated byte-string concatenation.

Actual post-fix execution:

- Windows: 33 Python tests, six legacy Node tests, one legacy HTTP test, frontend syntax, and all four actual qualification scenarios passed.
- Isolated Linux: 33 Python tests and all four actual qualification scenarios passed. Native compilation ran in an existing owned Clang container with one CPU and a 512 MiB limit; execution used the official Python 3.13.18 image with one CPU and a 768 MiB limit. No unrelated container was modified. [Linux log](../evidence/native-guard/linux-python-core.log), [Linux qualification](../evidence/native-guard/qualification-linux/qualification.json), [Windows qualification](../evidence/native-guard/qualification-windows/qualification.json).
- Both platforms completed publisher and authored-fault analysis, independently reconciled all 7,509,249 analyzed rows, killed a paused worker and completed attempt 2, and exercised owner EOF without publishing a partial report.

The portable regressions run with the normal suite:

```sh
python scripts/build_native.py --compiler g++
python -m unittest discover -s tests -v
python scripts/qualify.py --output .runtime/post-fix-qualification
python scripts/verify_study.py .runtime/post-fix-qualification/recovered.json.gz
```

The original browser export, reviews and screenshots remain evidence of their captured Windows method. They are not relabeled as new executions. The exact six source files for that method are retained under [the method archive](../evidence/methods/manifest.json). An explicit archived verification still checks every source hash and independently recomputes the result from the original HDF files:

```sh
python scripts/verify_study.py evidence/browser-study.json --method-snapshot evidence/methods/dc37dc417474c6640cc8be1ce6e9ab0cfcb8c548c834761d14439b3d89fac7e1
```

The current default verifier checks current source. The finalizer selects the preserved archive only for its exact recorded method identity; it does not turn source verification off. New Windows and Linux reports have their own method identities because their source and binary bindings differ.

After the coordinated local restart, the root reviewer created one new publisher study through the actual UI and downloaded its native receipt. Study `6e73bb4e36d64e8da7f0eb0bcba6aa98` completed attempt 1 under the corrected Windows method. The [independent raw-HDF and exact SQLite reconciliation](../evidence/native-guard/browser-postfix-oracle.json) passed. Its new execution screenshot is additional evidence; the original thirteen screenshots are unchanged.

Hosted follow-up is pending publication and execution. Local Docker validation is not a passing hosted run. These checks establish observed process-exit and transaction-recovery behavior, not power-loss durability or hardware certification.
