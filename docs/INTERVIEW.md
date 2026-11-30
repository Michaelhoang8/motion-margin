# Explaining Motion Margin

## A 45–60 second explanation

“I built a vehicle-data quality workbench around two real releases of the same recorded drive. The interesting problem was that the signal values looked fine, but the export metadata and time axes were inconsistent. The publisher's column description was reversed, and the original float32 clock had only five distinct values across nearly twenty-five thousand samples.

“I preserved both files byte-for-byte, made the interpretation explicit, and wrote a C++ scanner that reads exact numeric bits from a bounded binary tape. Python handles HDF extraction and a separate oracle checks every native statistic against the original arrays. The UI links signal plots, clock quality intervals, raw IEEE bits and an auditable review decision.

“I also tested operational correctness: concurrent submissions, conflicting reviews, cancellation, and killing the worker just before publication. A restarted worker can repeat the analysis, but users only see a complete immutable report. It's an offline analysis project; I didn't connect to a vehicle or reverse engineer a CAN protocol.”

## Useful follow-up answers

**Where did the data come from?**

Christian Kaiser, Alexander Stocker and Andreas Festl published [Vehicle CAN bus data](https://zenodo.org/records/2658168) and a [with-GPS release](https://zenodo.org/records/2661316) under CC BY 4.0. I selected the same complete driver/trip HDF file from each, verified publisher MD5 and SHA-256, and retained original metadata and licensing. It is recorded, decoded telemetry, not synthetic traffic or scraped private vehicle data.

**How did you decide the columns were reversed?**

The Description says time then data, but the first column contains signal-specific speed, steering and other values while the second is the common clock. The revised clock follows the nominal 20 Hz grid. I preserve the conflicting description and bind a named value/time profile to the analysis. That is an explicit interpretation supported by inspection, not a silent source correction.

**What did you find?**

All 115 shared CAN value arrays are bit-identical between the two releases. Representative original clocks collapse to five float32 values; the revised clocks have 24,783 distinct elapsed values. The revised Math GPS fields preserve an ambiguous apostrophe unit, so I do not invent coordinate degrees or a map. The publisher describes the revision as adding GPS; the clock difference is my independent observation.

**Why C++ and Python?**

Python/h5py is practical for interpreting and verifying HDF. C++ gives a small, explicitly bounded streaming consumer with a portable binary contract and exact float-bit handling. NumPy provides a separately implemented reference for counts, intervals and equality. This is about independently checking an interface, not claiming C++ must be faster than NumPy for this workload.

**What happens if the process crashes?**

A study is durably claimed with an attempt number. Its full report and completion event publish in one SQLite transaction. Before that boundary, a process kill leaves no partial report. Restart requeues the unfinished study and fences older attempts. The actual qualification kills the process at that boundary and verifies recovery from raw source data. I do not claim power-loss safety was experimentally certified.

**What is idempotent?**

Create/review request keys identify exact requests. Retries return the original study or review receipt; changing content under the same key conflicts. Review updates also require the expected per-channel revision, so two reviewers cannot silently overwrite each other. Analysis execution itself may repeat after a crash.

**What are the important limits?**

Repeated timestamps do not prove missing CAN frames. An unchanged signal does not prove a failed sensor. The five injected faults are explicitly authored on a derived tape. The UI's nominal sample-position axis does not reconstruct lost timing. There is no DBC decoding, real vehicle writing, MATLAB implementation, cloud deployment or Geotab affiliation.

## Show the implementation

- [Source profile and exact snapshot ownership](../motion/source.py)
- [C++ tape scanner](../cpp/scan.cpp)
- [SQLite publication and review boundaries](../motion/store.py)
- [Independent raw-HDF oracle](../scripts/verify_study.py)
- [Actual crash/owner-pipe qualification](../scripts/qualify.py)
- [Job-source mapping](job-source.json) and [provenance](PROVENANCE.md)

From the repository root, after installing the pinned dependencies and building the scanner:

```sh
python -m unittest discover -s tests -v
python scripts/qualify.py --output .runtime/my-qualification
python scripts/verify_study.py .runtime/my-qualification/recovered.json.gz
python run.py --workspace .runtime/demo --port 8915
```

Screenshots and recordings demonstrate actual automated or browser-driven app behavior as labeled. They are not evidence of employer work, manual development activity, a live vehicle test or historical work hours.
