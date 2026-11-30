import copy
import importlib.util
import tempfile
import unittest
from pathlib import Path

from motion.engine import Engine
from motion.source import sample

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "independent_oracle", ROOT / "scripts/verify_study.py"
)
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)


class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.engine = Engine(cls.temp.name)
        cls.publisher = cls.engine.analyze("publisher")
        cls.faults = cls.engine.analyze("authored-faults")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_both_full_native_reports_match_independent_hdf_oracle(self):
        for report in (self.publisher, self.faults):
            result = oracle.verify(report)
            self.assertEqual(result["native_rows_reconciled"], 7509249)
            self.assertEqual(result["identical_can_value_bits"], 2850045)

    def test_oracle_rejects_missing_signal_wrong_count_and_changed_method(self):
        bad = copy.deepcopy(self.publisher)
        bad["native"]["channels"].pop()
        with self.assertRaises(AssertionError):
            oracle.verify(bad)
        bad = copy.deepcopy(self.publisher)
        bad["native"]["channels"][0]["issues"]["clock_repeat"]["count"] += 1
        with self.assertRaises(AssertionError):
            oracle.verify(bad)
        bad = copy.deepcopy(self.publisher)
        bad["binding"]["source_identity"] = "0" * 64
        with self.assertRaises(AssertionError):
            oracle.verify(bad)

    def test_exact_bits_and_authored_lineage(self):
        publisher = sample(self.engine.catalog, "revised", "CAN/VehicleSpeed", 5000)
        authored = sample(
            self.engine.catalog, "revised", "CAN/VehicleSpeed", 5000, "authored-faults"
        )
        self.assertFalse(publisher["value"]["nonfinite"])
        self.assertTrue(authored["value"]["nonfinite"])
        self.assertEqual(authored["source_ordinal"], 5000)
        original = sample(self.engine.catalog, "original", "CAN/VehicleSpeed", 5000)
        self.assertEqual(original["value"]["bits"], publisher["value"]["bits"])
        self.assertEqual(original["clock"]["next_float_spacing"], 0.00390625)

    def test_method_change_before_execution_rejected(self):
        self.engine.sources = {}
        try:
            with self.assertRaisesRegex(RuntimeError, "method changed"):
                self.engine.analyze("publisher")
        finally:
            from motion.engine import inventory

            self.engine.sources = inventory()

    def test_source_metadata_conflict_is_visible(self):
        meta = next(
            item
            for item in self.engine.catalog.channels["revised"]
            if item["name"] == "CAN/VehicleSpeed"
        )
        self.assertEqual(
            meta["attrs"]["Description"], ["Column 0: Time  Column 1: Data"]
        )
        self.assertEqual(self.publisher["binding"]["profile"]["value_column"], 0)

    def test_changed_cache_cannot_replace_accepted_source_bytes(self):
        from unittest.mock import patch

        expected = sample(self.engine.catalog, "original", "CAN/VehicleSpeed", 42)
        with patch.object(
            Path, "read_bytes", side_effect=AssertionError("must use accepted bytes")
        ):
            actual = sample(self.engine.catalog, "original", "CAN/VehicleSpeed", 42)
        self.assertEqual(actual, expected)
        path = self.engine.catalog.paths["original"]
        previous = path.read_bytes()
        try:
            path.write_bytes(b"changed after source verification")
            self.assertEqual(
                sample(self.engine.catalog, "original", "CAN/VehicleSpeed", 42),
                expected,
            )
        finally:
            path.write_bytes(previous)

    def test_actual_native_timeout_is_reaped_then_next_scan_works(self):
        import subprocess
        from unittest.mock import patch

        original = subprocess.Popen
        children = []

        def launch(*args, **kwargs):
            child = original(*args, **kwargs)
            children.append(child)
            return child

        with patch("motion.engine.subprocess.Popen", side_effect=launch):
            with self.assertRaisesRegex(RuntimeError, "deadline"):
                self.engine.analyze("publisher", deadline=0)
        self.assertEqual(len(children), 1)
        self.assertIsNotNone(children[0].poll())
        self.assertEqual(
            self.engine.analyze("publisher")["native"]["total_rows"], 7509249
        )


if __name__ == "__main__":
    unittest.main()
