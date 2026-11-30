"""Verify immutable publisher bytes before interpreting the restricted HDF profile."""

import gzip
import hashlib
import io
import json
import math
import struct
import tempfile
from pathlib import Path

import h5py
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROFILE = {
    "id": "kaiser-trip1-value-time-v1",
    "value_column": 0,
    "time_column": 1,
    "nominal_hz": 20,
    "axis": "derived sample ordinal / 20; not recovered original timestamps",
    "original_clock": "unqualified raw numeric units",
    "revised_clock": "elapsed seconds for float32 two-column signals; zero float64 placeholders unqualified",
    "metadata_conflict": "Two-column Description claims Time, Data; the adopted profile is Value, Time.",
}
SCENARIOS = {
    "publisher": "Unmodified publisher values",
    "authored-faults": "Authored faults in revised CAN/VehicleSpeed only",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def attributes(item):
    result = {}
    for key, value in item.attrs.items():
        values = np.asarray(value).reshape(-1)
        result[key] = [
            x.decode("utf-8", errors="replace") if isinstance(x, bytes) else str(x)
            for x in values
        ]
    return result


class Catalog:
    def __init__(self, cache, source_root=None):
        self.root = Path(source_root or ROOT / "sources/vehicle")
        self.cache = Path(cache)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.manifest_bytes = (self.root / "manifest.json").read_bytes()
        self.manifest = json.loads(self.manifest_bytes)
        self.identity = digest(self.manifest_bytes)
        self.paths = {}
        self.snapshots = {}
        self.channels = {}
        self.metadata = {}
        if (
            digest((self.root / "CC-BY-4.0.txt").read_bytes())
            != self.manifest["license_sha256"]
        ):
            raise ValueError("source license hash mismatch")
        for release in self.manifest["files"]:
            variant = release["release"]
            if (
                digest((self.root / release["metadata_file"]).read_bytes())
                != release["metadata_sha256"]
            ):
                raise ValueError("publisher metadata hash mismatch")
            packed = (self.root / release["file"]).read_bytes()
            if (
                len(packed) != release["compressed_bytes"]
                or digest(packed) != release["sha256"]
            ):
                raise ValueError("compressed source hash mismatch")
            with gzip.GzipFile(fileobj=__import__("io").BytesIO(packed)) as stream:
                raw = stream.read(release["original_bytes"] + 1)
            if (
                len(raw) != release["original_bytes"]
                or digest(raw) != release["original_sha256"]
            ):
                raise ValueError("publisher source hash/length mismatch")
            target = self.cache / (release["original_sha256"] + ".hdf")
            if (
                not target.exists()
                or digest(target.read_bytes()) != release["original_sha256"]
            ):
                with tempfile.NamedTemporaryFile(
                    dir=self.cache, delete=False
                ) as temporary:
                    temporary.write(raw)
                    temp_path = Path(temporary.name)
                temp_path.replace(target)
            self.paths[variant] = target
            self.snapshots[variant] = raw
            with h5py.File(io.BytesIO(raw), "r") as file:
                self.metadata[variant] = attributes(file)
                inventory = []

                def visit(name, item):
                    if not isinstance(item, h5py.Dataset):
                        return
                    if (
                        item.dtype.kind != "f"
                        or item.dtype.itemsize not in (4, 8)
                        or len(item) != 24783
                    ):
                        raise ValueError("unexpected publisher dataset profile")
                    if item.shape not in ((24783,), (24783, 2)):
                        raise ValueError("unexpected publisher shape")
                    inventory.append(
                        {
                            "name": name,
                            "shape": list(item.shape),
                            "width": item.dtype.itemsize,
                            "attrs": attributes(item),
                        }
                    )

                file.visititems(visit)
                self.channels[variant] = inventory

    def array(self, variant, channel):
        if variant not in self.paths or channel not in {
            x["name"] for x in self.channels[variant]
        }:
            raise ValueError("unknown source channel")
        # Decode the exact accepted bytes. A later cache-file replacement must not
        # change observations while retaining the publisher identity.
        with h5py.File(io.BytesIO(self.snapshots[variant]), "r") as file:
            return file[channel][:]

    def public(self):
        return {
            "manifest": self.manifest,
            "source_identity": self.identity,
            "profile": PROFILE,
            "channels": self.channels,
            "root_metadata": {
                k: {a: v for a, v in value.items() if a != "File name"}
                for k, value in self.metadata.items()
            },
            "scenarios": SCENARIOS,
        }


def records(data, scenario, variant, name):
    values = np.array(data, copy=True)
    ordinals = np.arange(len(values), dtype=np.uint32)
    if (
        scenario == "authored-faults"
        and variant == "revised"
        and name == "CAN/VehicleSpeed"
    ):
        # Source ordinals describe the derived tape, never a physical CAN counter.
        indices = list(range(len(values)))
        indices.remove(1000)
        position = indices.index(2000)
        indices.insert(position, 2000)
        a, b = indices.index(3000), indices.index(3001)
        indices[a], indices[b] = indices[b], indices[a]
        values, ordinals = values[indices], ordinals[indices]
        values[ordinals >= 4000, 1] -= 50
        values[ordinals == 5000, 0] = np.nan
    return ordinals, values


def write_tape(catalog, path, scenario="publisher"):
    if scenario not in SCENARIOS:
        raise ValueError("unknown scenario")
    selected = [
        (variant, item)
        for variant in ("original", "revised")
        for item in catalog.channels[variant]
        if len(item["shape"]) == 2
    ]
    with Path(path).open("wb") as tape:
        tape.write(b"MARGIN01" + struct.pack("<I", len(selected)))
        for variant, item in selected:
            name, width = item["name"], item["width"]
            ordinals, data = records(
                catalog.array(variant, name), scenario, variant, name
            )
            label = (variant + ":" + name).encode("ascii")
            tape.write(
                struct.pack("<H", len(label))
                + label
                + struct.pack(
                    "<BBI", width, int(variant == "revised" and width == 4), len(data)
                )
            )
            words = data.astype("<f" + str(width), copy=False).view("<u" + str(width))
            rows = np.empty(
                len(data),
                dtype=[("ordinal", "<u4"), ("value", "<u8"), ("clock", "<u8")],
            )
            rows["ordinal"], rows["value"], rows["clock"] = (
                ordinals,
                words[:, 0],
                words[:, 1],
            )
            tape.write(rows.tobytes())
    return {
        "sha256": digest(Path(path).read_bytes()),
        "bytes": Path(path).stat().st_size,
        "channels": len(selected),
    }


def comparison(catalog):
    common = sorted(
        {x["name"] for x in catalog.channels["original"]}
        & {x["name"] for x in catalog.channels["revised"]}
    )
    result = []
    for name in common:
        left, right = catalog.array("original", name), catalog.array("revised", name)
        a, b = (left[:, 0], right[:, 0]) if left.ndim == 2 else (left, right)
        equal = a.view("u" + str(a.dtype.itemsize)) == b.view(
            "u" + str(b.dtype.itemsize)
        )
        result.append(
            {
                "channel": name,
                "rows": len(a),
                "same_value_bits": int(np.count_nonzero(equal)),
                "different_value_bits": int(np.count_nonzero(~equal)),
            }
        )
    return result


def sample(catalog, variant, name, ordinal, scenario="publisher"):
    raw = catalog.array(variant, name)
    ordinals, data = records(raw, scenario, variant, name)
    if type(ordinal) is not int or ordinal < 0 or ordinal >= len(data):
        raise ValueError("sample index outside retained tape")
    values = data[ordinal].reshape(-1)

    def scalar(x):
        width = x.dtype.itemsize
        word = int(x.view("u" + str(width)))
        number = float(x)
        return {
            "value": number if math.isfinite(number) else None,
            "nonfinite": not math.isfinite(number),
            "bits": f"{word:0{width * 2}x}",
            "binary": f"{word:0{width * 8}b}",
            "width": width,
            "next_float_spacing": float(
                np.nextafter(x, np.array(np.inf, dtype=x.dtype)) - x
            )
            if math.isfinite(number)
            else None,
        }

    return {
        "row": ordinal,
        "source_ordinal": int(ordinals[ordinal]),
        "nominal_seconds": int(ordinals[ordinal]) / 20,
        "value": scalar(values[0]),
        "clock": scalar(values[1]) if len(values) > 1 else None,
    }
