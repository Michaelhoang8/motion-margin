"""Pull six ways of knowing the car's speed out of one recorded drive, ten times a second.

python -m drive.signals
"""

import base64
import gzip
import io
import json
from pathlib import Path

import h5py
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STEP = 2  # the recording has 20 readings a second; the page uses every other one
# Engine turns per minute for each km/h, in fifth to first gear. The recording doesn't say which gear
# the car was in, but the readings pile up in these five places.
GEARS = [(23, 28), (31, 35), (41, 46), (61, 69), (110, 124)]
NAMES = ["dash", "front", "back", "gps", "motion", "engine"]


def recording():
    with gzip.open(ROOT / "sources/vehicle/revised.hdf.gz") as file:
        with h5py.File(io.BytesIO(file.read())) as hdf:
            read = lambda name: hdf[name][()][:, 0].astype(float)  # noqa: E731
            return {
                "dash": read("CAN/VehicleSpeed"),
                "front": (read("CAN/WheelSpeed_FL") + read("CAN/WheelSpeed_FR")) / 2,
                "back": (read("CAN/WheelSpeed_RL") + read("CAN/WheelSpeed_RR")) / 2,
                "gps": read("GPS/Velocity"),
                "motion": np.maximum(0, read("Plugins/Velocity_X") * 3.6),
                "rpm": read("CAN/EngineSpeed_CAN"),
                "turn": read("Plugins/Gyroscope_Z"),
                "north": read("Math/Latitude_Vehicle") / 60,
                "east": read("Math/Longitude_Vehicle") / 60,
            }


def gears(rpm, speed):
    """The gear at each moment, 0 when the clutch is in or the car is barely moving."""
    ratio = np.where(speed > 5, rpm / np.maximum(speed, 0.1), 0)
    gear, sizes = np.zeros(len(rpm), int), []
    for number, (low, high) in zip((5, 4, 3, 2, 1), GEARS):
        inside = (ratio > low) & (ratio < high)
        gear[inside] = number
        sizes.append(float(np.median(ratio[inside])))
    return gear, dict(zip((5, 4, 3, 2, 1), sizes))


def signals():
    raw = recording()
    gear, sizes = gears(raw["rpm"], raw["dash"])
    turns = np.array([1] + [sizes[n] for n in range(1, 6)])
    raw["engine"] = np.where(gear > 0, raw["rpm"] / turns[gear], -1)  # -1: the engine can't tell
    out = {name: np.round(raw[name][::STEP] * 10).astype(int) for name in NAMES}
    out["rpm"] = np.round(raw["rpm"][::STEP] / 10).astype(int)
    out["gear"] = gear[::STEP]
    out["turn"] = np.round(raw["turn"][::STEP] * 10).astype(int)
    # The shape of the drive only: no place, just how far along each way, from 0 to 1000.
    wide = np.cos(np.radians(raw["north"].mean()))
    x, y = raw["east"][::STEP] * wide, -raw["north"][::STEP]
    size = max(np.ptp(x), np.ptp(y))
    out["x"], out["y"] = np.round((x - x.min()) / size * 1000).astype(int), np.round((y - y.min()) / size * 1000).astype(int)
    return {name: values.tolist() for name, values in out.items()}


def pack(data):
    gaps = {name: [values[0], *(b - a for a, b in zip(values, values[1:]))] for name, values in data.items()}
    return base64.b64encode(gzip.compress(json.dumps(gaps, separators=(",", ":")).encode(), 9, mtime=0)).decode()


if __name__ == "__main__":
    data = signals()
    print(len(data["dash"]), "moments,", len(pack(data)) // 1024, "KB packed")
