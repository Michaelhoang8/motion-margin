# Recorded sources and interpretation

The workbench includes the complete `20181114_Driver2_Trip1.hdf` file from two public Zenodo releases of **Vehicle CAN bus data**, by **Christian Kaiser, Alexander Stocker and Andreas Festl**, licensed **CC BY 4.0**. Attribution applies to the source data; the analysis, interpretation profile, native tape and authored fault recipe are project additions.

| Release | Publisher | Original bytes | Publisher MD5 |
| --- | --- | ---: | --- |
| Original | [Zenodo 2658168](https://zenodo.org/records/2658168), DOI `10.5281/zenodo.2658168` | 28,361,308 | `21191ba3b1fc614b8c78f5a4d5c29cf0` |
| With GPS | [Zenodo 2661316](https://zenodo.org/records/2661316), DOI `10.5281/zenodo.2661316` | 29,356,364 | `5e7f60f7a382ccb938c4c88dbeda05d3` |

The publisher describes the original GPS export problem and the revised release's added GPS fields. The publisher also warns about remaining single-precision GPS accuracy loss. The revised release is called **with GPS**, not an officially corrected-clock release. The clock difference is an observation from independently comparing these frozen files.

[The manifest](../sources/vehicle/manifest.json) records exact download URLs, acquisition time, raw and compressed SHA-256 hashes, lengths, original filenames, raw API metadata hashes and license identity. Gzip wraps the exact HDF bytes; no source values or metadata were rewritten. The [full license](../sources/vehicle/CC-BY-4.0.txt) and both original API records are retained beside the data. The source manifest is part of each analysis identity.

## What the files actually contain

Each export has 24,783 rows per signal at a declared nominal 20 Hz. The original contains 150 channels; the with-GPS release contains 155. One channel in each release is a one-dimensional AI array. The C++ scanner analyzes the 303 two-column channels, totaling 7,509,249 rows. Cross-release comparison separately includes all 150 shared value arrays, including the one-dimensional AI channel.

All 115 shared CAN value columns have identical IEEE value bits across the releases: 2,850,045 matching values. These are **publisher-decoded telemetry channels**, not raw CAN frames. There is no DBC, arbitration ID stream, byte-level CAN payload, physical rolling-counter field or live vehicle interface in this project. The raw inspector displays the IEEE representation of the stored numeric value and clock, not a CAN packet payload.

The two-column `Description` attribute says `Column 0: Time  Column 1: Data`. Actual arrays contradict that description: column 0 contains the named signal's values and column 1 the shared clock. The explicit adopted profile is therefore **value, time**. The app exposes both the original metadata and the override. It does not silently rewrite the source.

For representative `CAN/VehicleSpeed`, the original float32 clock spans 43,418.35546875 to 43,418.37109375 with only **five distinct values** and 24,778 repeated adjacent clocks. At that magnitude, the next representable float32 spacing is **0.00390625 raw units**. The with-GPS clock contains 24,783 distinct elapsed values from 0 to 1,239.0999755859375. Its small step variation is consistent with representing the nominal 0.05-second grid as float32. No origin, timezone or units are assigned to the original day-like numeric clock.

All plots use **retained tape position / 20** as a nominal derived axis. This does not recover lost clock precision, assert actual bus sampling intervals, or infer packet loss. Original source ordinals are separately available when authored faults alter row order.

The added Math GPS fields contain a publisher `Unit` token consisting of an apostrophe. The app preserves that token and values, without converting them to degrees or showing an invented map. `Math/Time_IMU` is a value channel with its own limited numeric precision; it is not used to invent an absolute timeline. Unchanged values, including long zero-speed runs, are observations rather than automatic sensor-failure labels.

## Authored fault tape

The optional exercise changes only the derived **revised `CAN/VehicleSpeed`** tape:

1. Omit source ordinal 1,000.
2. Repeat ordinal 2,000 once.
3. Swap ordinals 3,000 and 3,001.
4. Subtract 50 from elapsed clock values whose source ordinal is at least 4,000.
5. Replace the value at ordinal 5,000 with NaN.

These alterations are authored test fixtures, not observed vehicle faults. Native rules distinguish derived ordinal gaps/repeats from clock failures; no physical vehicle counter is claimed. Original HDF bytes remain unchanged.

## Software and fonts

- Python dependencies are pinned in [requirements.txt](../requirements.txt): h5py 3.15.1 and NumPy 2.3.5. Their respective BSD licenses apply.
- The native scanner is project-owned C++17. The local build reused a previously verified official LLVM-MinGW 20261117 toolchain; the actual compiler version and flags are retained in qualification evidence. The optional [Windows fetch script](../scripts/fetch_windows_toolchain.py) verifies the pinned official release archive before extraction. LLVM uses Apache 2.0 with LLVM exceptions; no compiler binary is committed.
- **Chakra Petch** and **Overpass Mono** are bundled from a pinned [Google Fonts](https://github.com/google/fonts) commit. [Font manifest](../web/fonts/manifest.json) includes exact official file URLs and SHA-256 hashes; both SIL Open Font License files are retained. Fonts load locally without a third-party request.
- Code is MIT licensed. No proprietary code, confidential data, real-time vehicle connection or paid service is used.
