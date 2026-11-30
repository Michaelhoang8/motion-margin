"""Independent raw-HDF/NumPy oracle. Does not import the application or native scanner."""

import argparse
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

import h5py
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def intervals(mask):
    indices = np.flatnonzero(mask)
    if not len(indices):
        return {"count": 0, "total_ranges": 0, "ranges": []}
    breaks = np.flatnonzero(np.diff(indices) > 1)
    starts = np.concatenate(([indices[0]], indices[breaks + 1]))
    ends = np.concatenate((indices[breaks], [indices[-1]]))
    return {
        "count": len(indices),
        "total_ranges": len(starts),
        "ranges": [[int(a), int(b)] for a, b in zip(starts[:32], ends[:32])],
    }


def expected(array, variant, name, scenario):
    array = array.copy()
    ordinal = np.arange(len(array), dtype=np.int64)
    if (
        scenario == "authored-faults"
        and variant == "revised"
        and name == "CAN/VehicleSpeed"
    ):
        index = np.delete(ordinal, 1000)
        index = np.insert(index, np.where(index == 2000)[0][0], 2000)
        i = int(np.where(index == 3000)[0][0])
        j = int(np.where(index == 3001)[0][0])
        index[i], index[j] = index[j], index[i]
        array = array[index]
        ordinal = index
        array[ordinal >= 4000, 1] -= 50
        array[ordinal == 5000, 0] = float("nan")
    value = array[:, 0].astype(np.float64)
    clock = array[:, 1].astype(np.float64)
    valid = np.isfinite(value)
    valid_clock = np.isfinite(clock)
    both = valid[1:] & valid[:-1]
    clocks = valid_clock[1:] & valid_clock[:-1]
    delta = np.diff(clock)
    sequence = np.diff(ordinal)
    elapsed = variant == "revised" and array.dtype.itemsize == 4
    masks = {
        "clock_repeat": np.r_[False, clocks & (delta == 0)],
        "clock_regression": np.r_[False, clocks & (delta < 0)],
        "clock_gap": np.r_[False, clocks & (delta > 0.075) & elapsed],
        "nonfinite_value": ~valid,
        "nonfinite_clock": ~valid_clock,
        "ordinal_repeat": np.r_[False, sequence == 0],
        "ordinal_regression": np.r_[False, sequence < 0],
        "ordinal_gap": np.r_[False, sequence > 1],
    }
    same = np.r_[False, both & (value[1:] == value[:-1])]
    lengths = intervals(same)
    longest = 0
    run = 0
    for equal in same:
        run = run + 1 if equal else 0
        longest = max(longest, run)
    time_bits = array[:, 1].view("u" + str(array.dtype.itemsize))
    return {
        "name": variant + ":" + name,
        "rows": len(array),
        "width": array.dtype.itemsize,
        "elapsed_clock": elapsed,
        "finite_values": int(valid.sum()),
        "zero_values": int((value[valid] == 0).sum()),
        "equal_value_edges": lengths["count"],
        "longest_equal_edges": longest,
        "distinct_finite_clock_bits": len(np.unique(time_bits[valid_clock])),
        "minimum": float(value[valid].min()) if valid.any() else None,
        "maximum": float(value[valid].max()) if valid.any() else None,
        "first_clock": float(clock[0]) if valid_clock[0] else None,
        "last_clock": float(clock[-1]) if valid_clock[-1] else None,
        "issues": {key: intervals(mask) for key, mask in masks.items()},
    }


def verify(document, source_root=None, check_method=True, method_root=None):
    report = document["report"] if "report" in document else document
    if report["schema"] != 1 or report["scenario"] not in (
        "publisher",
        "authored-faults",
    ):
        raise ValueError("unsupported study contract")
    if "report_sha256" in document:
        packed = json.dumps(
            report, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
        assert sha(packed) == document["report_sha256"], "stored report digest"
    binding = report["binding"]
    assert (
        sha(
            json.dumps(
                binding, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode()
        )
        == report["method_identity"]
    ), "method identity"
    if check_method:
        expected_files = {
            "cpp/scan.cpp",
            "motion/source.py",
            "motion/contract.py",
            "motion/store.py",
            "motion/engine.py",
            "motion/worker.py",
        }
        assert set(binding["sources"]) == expected_files, "exact method inventory"
        for name, digest in binding["sources"].items():
            assert sha((Path(method_root or ROOT) / name).read_bytes()) == digest, (
                name + " source changed"
            )
    source_root = Path(source_root or ROOT / "sources/vehicle")
    manifest_raw = (source_root / "manifest.json").read_bytes()
    assert sha(manifest_raw) == binding["source_identity"], "publisher manifest"
    manifest = json.loads(manifest_raw)
    files = {}
    for entry in manifest["files"]:
        raw = gzip.decompress((source_root / entry["file"]).read_bytes())
        assert (
            len(raw) == entry["original_bytes"] and sha(raw) == entry["original_sha256"]
        ), "HDF byte identity"
        assert "md5:" + hashlib.md5(raw).hexdigest() == entry["publisher_checksum"], (
            "publisher checksum"
        )
        files[entry["release"]] = h5py.File(io.BytesIO(raw), "r")
    try:
        actual = report["native"]
        assert (
            set(actual) == {"schema", "channels", "total_rows"}
            and actual["schema"] == 1
        )
        names = {}
        for variant, file in files.items():
            inventory = []
            file.visititems(
                lambda name, item: (
                    inventory.append(name)
                    if isinstance(item, h5py.Dataset) and item.ndim == 2
                    else None
                )
            )
            for name in inventory:
                names[variant + ":" + name] = (variant, name)
        assert len(actual["channels"]) == len(names) and {
            x["name"] for x in actual["channels"]
        } == set(names), "exact signal inventory"
        rows = 0
        for channel in actual["channels"]:
            variant, name = names[channel["name"]]
            want = expected(files[variant][name][:], variant, name, report["scenario"])
            assert channel == want, "native mismatch: " + channel["name"]
            rows += want["rows"]
        assert actual["total_rows"] == rows, "complete row total"
        shared = []
        files["original"].visititems(
            lambda name, item: (
                shared.append(name)
                if isinstance(item, h5py.Dataset) and name in files["revised"]
                else None
            )
        )
        assert [x["channel"] for x in report["comparison"]] == sorted(shared), (
            "exact comparison inventory"
        )
        can_values = 0
        for entry in report["comparison"]:
            name = entry["channel"]
            a = files["original"][name][:]
            b = files["revised"][name][:]
            if a.ndim == 2:
                a, b = a[:, 0], b[:, 0]
            same = int(
                (
                    a.view("u" + str(a.dtype.itemsize))
                    == b.view("u" + str(b.dtype.itemsize))
                ).sum()
            )
            assert entry == {
                "channel": name,
                "rows": len(a),
                "same_value_bits": same,
                "different_value_bits": len(a) - same,
            }, "comparison " + name
            if name.startswith("CAN/"):
                can_values += same
        assert (
            isinstance(report["elapsed_seconds"], (int, float))
            and math.isfinite(report["elapsed_seconds"])
            and report["elapsed_seconds"] > 0
        )
        return {
            "schema": 1,
            "status": "passed",
            "scenario": report["scenario"],
            "channels": len(names),
            "native_rows_reconciled": rows,
            "shared_channels": len(shared),
            "identical_can_value_bits": can_values,
            "method_identity": report["method_identity"],
            "scope": "Independent raw HDF decoding, publisher hashes, NumPy counts/ranges, exact shared value bits; no application imports",
        }
    finally:
        for file in files.values():
            file.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--method-snapshot", type=Path,
        help="Explicit archived method directory; every captured source hash still must match",
    )
    args = parser.parse_args()
    raw = args.study.read_bytes()
    if args.study.suffix == ".gz":
        raw = gzip.decompress(raw)
    result = verify(json.loads(raw), method_root=args.method_snapshot)
    output = json.dumps(result, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(output, encoding="utf-8", newline="\n")
    print(output)
