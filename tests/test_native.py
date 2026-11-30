import json
import os
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINARY = (
    ROOT / ".runtime/bin" / ("margin-scan.exe" if os.name == "nt" else "margin-scan")
)


def tape(values, width=4, elapsed=True, name="revised:test"):
    raw = bytearray(b"MARGIN01" + struct.pack("<I", 1))
    label = name.encode()
    raw += (
        struct.pack("<H", len(label))
        + label
        + struct.pack("<BBI", width, elapsed, len(values))
    )
    for ordinal, value, clock in values:
        bits = lambda n: int.from_bytes(
            struct.pack("<f" if width == 4 else "<d", n), "little"
        )
        raw += struct.pack("<IQQ", ordinal, bits(value), bits(clock))
    return bytes(raw)


class NativeTests(unittest.TestCase):
    def scan(self, raw, success=True):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tape.bin"
            path.write_bytes(raw)
            result = subprocess.run(
                [str(BINARY), str(path)], capture_output=True, timeout=5
            )
            if success:
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)["channels"][0]
            self.assertNotEqual(result.returncode, 0)

    def test_exact_floats_and_numeric_signed_zero(self):
        result = self.scan(tape([(0, 0, 0), (1, -0.0, -0.0), (2, 2, 0.1)]))
        self.assertEqual(result["zero_values"], 2)
        self.assertEqual(result["issues"]["clock_repeat"]["count"], 1)
        self.assertEqual(result["distinct_finite_clock_bits"], 3)

    def test_timestamp_and_sequence_failures(self):
        result = self.scan(
            tape(
                [
                    (0, 1, 0),
                    (2, 1, 0.2),
                    (2, float("nan"), 0.2),
                    (1, 4, -1),
                    (3, 4, float("inf")),
                ]
            )
        )
        want = {
            "clock_gap": 1,
            "clock_repeat": 1,
            "clock_regression": 1,
            "nonfinite_value": 1,
            "nonfinite_clock": 1,
            "ordinal_repeat": 1,
            "ordinal_regression": 1,
            "ordinal_gap": 2,
        }
        self.assertEqual({k: v["count"] for k, v in result["issues"].items()}, want)

    def test_unknown_raw_clock_units_do_not_produce_seconds_gap(self):
        result = self.scan(tape([(0, 1, 40000), (1, 2, 50000)], elapsed=False))
        self.assertEqual(result["issues"]["clock_gap"]["count"], 0)

    def test_ranges_are_bounded_without_truncating_counts(self):
        values = [(i, float("nan") if i % 2 else 1, i / 20) for i in range(200)]
        result = self.scan(tape(values))
        issue = result["issues"]["nonfinite_value"]
        self.assertEqual(
            (issue["count"], issue["total_ranges"], len(issue["ranges"])),
            (100, 100, 32),
        )

    def test_float64_interop(self):
        result = self.scan(tape([(0, 1.0000000000000002, 0), (1, 2.5, 0.05)], width=8))
        self.assertEqual(result["minimum"], 1.0000000000000002)

    def test_bad_envelopes_rejected(self):
        valid = tape([(0, 1, 0)])
        for raw in (
            valid[:-1],
            valid + b"x",
            b"BADMAGIC" + valid[8:],
            b"MARGIN01" + struct.pack("<I", 385),
            tape([], name="a"),
        ):
            with self.subTest(raw=raw[:20]):
                self.scan(raw, False)

    def test_noncanonical_float32_high_bits_rejected(self):
        raw = bytearray(tape([(0, 1, 0)]))
        raw[-12] = 1
        self.scan(bytes(raw), False)

    def test_owned_native_finishes_while_owner_keeps_pipe_open(self):
        self.check_owned_completion(tape([(0, 1, 0)]), 0)

    def test_owned_native_rejects_while_owner_keeps_pipe_open(self):
        self.check_owned_completion(b"INVALID!", 2)

    def check_owned_completion(self, raw, expected_code):
        # Do not use communicate(): it closes stdin and would hide the shutdown
        # deadlock this test guards against on Linux's buffered C++ streams.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tape.bin"
            path.write_bytes(raw)
            with (Path(folder) / "stdout").open("w+b") as out:
                with (Path(folder) / "stderr").open("w+b") as err:
                    child = subprocess.Popen(
                        [str(BINARY), str(path), "--owned"],
                        stdin=subprocess.PIPE,
                        stdout=out,
                        stderr=err,
                    )
                    try:
                        self.assertEqual(child.wait(timeout=3), expected_code)
                        self.assertFalse(child.stdin.closed)
                        out.seek(0)
                        err.seek(0)
                        if expected_code == 0:
                            self.assertEqual(json.load(out)["total_rows"], 1)
                            self.assertEqual(err.read(), b"")
                        else:
                            self.assertIn(b"bad tape magic", err.read())
                    finally:
                        if child.poll() is None:
                            child.kill()
                        child.wait(timeout=5)
                        child.stdin.close()

    def test_owned_native_exits_when_owner_pipe_closes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "large.bin"
            path.write_bytes(tape([(i, 1, i / 20) for i in range(100000)]))
            with open(os.devnull, "wb") as sink:
                child = subprocess.Popen(
                    [str(BINARY), str(path), "--owned"],
                    stdin=subprocess.PIPE,
                    stdout=sink,
                    stderr=sink,
                )
                try:
                    child.stdin.close()
                    self.assertEqual(child.wait(timeout=5), 71)
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
