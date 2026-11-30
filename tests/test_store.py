import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from motion.contract import Conflict, Rejected, decode
from motion.store import Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "db.sqlite")
        self.data = {
            "request_key": "same-key",
            "title": "Recorded drive",
            "scenario": "publisher",
        }

    def queued(self):
        return self.store.create(self.data, "method-v1")

    def complete(self):
        study = self.queued()
        _, attempt = self.store.claim("method-v1")
        self.store.publish(
            study,
            attempt,
            {"native": {"channels": [{"name": "original:CAN/VehicleSpeed"}]}},
            "method-v1",
        )
        return study

    def test_concurrent_idempotent_create(self):
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda _: self.queued(), range(24)))
        self.assertEqual(len(set(results)), 1)
        self.assertEqual(len(self.store.list()), 1)

    def test_key_conflict_and_method_change(self):
        self.queued()
        with self.assertRaises(Conflict):
            self.store.create({**self.data, "title": "changed"}, "method-v1")
        with self.assertRaises(Conflict):
            self.store.create(self.data, "method-v2")

    def test_recovery_fences_old_attempt(self):
        study = self.queued()
        _, old = self.store.claim("method-v1")
        self.store.recover()
        _, new = self.store.claim("method-v1")
        with self.assertRaises(Conflict):
            self.store.publish(study, old, {}, "method-v1")
        self.store.publish(study, new, {"done": True}, "method-v1")
        self.assertEqual(self.store.get(study)["attempt"], 2)

    def test_cancel_wins_before_publication(self):
        study = self.queued()
        _, attempt = self.store.claim("method-v1")
        self.store.cancel(study)
        self.assertFalse(self.store.publish(study, attempt, {}, "method-v1"))
        self.assertIsNone(self.store.get(study)["report"])

    def test_publication_wins_before_cancel(self):
        study = self.complete()
        with self.assertRaises(Conflict):
            self.store.cancel(study)
        with self.assertRaises(sqlite3.IntegrityError), self.store.connect() as db:
            db.execute("UPDATE studies SET title='changed' WHERE id=?", (study,))

    def test_old_method_fails_closed_on_recovery(self):
        study = self.queued()
        self.assertIsNone(self.store.claim("method-v2"))
        self.assertEqual(self.store.get(study)["state"], "failed")

    def review(self, key="review-1", revision=0):
        return {
            "request_key": key,
            "channel": "original:CAN/VehicleSpeed",
            "expected_revision": revision,
            "status": "explained",
            "note": "Publisher clock precision is limited.",
        }

    def test_review_compare_and_swap_has_one_winner(self):
        study = self.complete()

        def submit(index):
            try:
                return self.store.review(study, self.review(str(index)))["revision"]
            except Conflict:
                return "conflict"

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(submit, range(8)))
        self.assertEqual(results.count(1), 1)
        self.assertEqual(results.count("conflict"), 7)
        self.assertEqual(len(self.store.get(study)["reviews"]), 1)

    def test_review_retry_is_original_receipt(self):
        study = self.complete()
        first = self.store.review(study, self.review())
        self.store.review(study, self.review("review-2", 1))
        self.assertEqual(self.store.review(study, self.review()), first)
        with self.assertRaises(Conflict):
            self.store.review(study, {**self.review(), "note": "changed"})

    def test_review_type_and_json_rejection(self):
        study = self.complete()
        for value in ([], {}, None, True):
            with self.assertRaises(Rejected):
                self.store.review(study, {**self.review(), "status": value})
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}', b"{}{}"):
            with self.assertRaises(Rejected):
                decode(raw)

    def test_terminal_review_and_events_are_immutable(self):
        study = self.complete()
        self.store.review(study, self.review())
        for query in (
            "DELETE FROM reviews",
            "UPDATE reviews SET note='x'",
            "DELETE FROM events",
        ):
            with self.assertRaises(sqlite3.IntegrityError), self.store.connect() as db:
                db.execute(query)

    def test_real_cancel_publish_race_exposes_exactly_one_terminal_outcome(self):
        for index in range(12):
            study = self.store.create(
                {**self.data, "request_key": f"race-{index}"}, "method-v1"
            )
            _, attempt = self.store.claim("method-v1")
            gate = threading.Barrier(2)

            def publish():
                gate.wait()
                return self.store.publish(study, attempt, {"done": True}, "method-v1")

            def cancel():
                gate.wait()
                try:
                    self.store.cancel(study)
                except Conflict:
                    pass

            with ThreadPoolExecutor(2) as pool:
                a = pool.submit(publish)
                b = pool.submit(cancel)
                published = a.result()
                b.result()
            final = self.store.get(study)
            self.assertEqual(final["state"], "completed" if published else "cancelled")
            self.assertEqual(final["report"] is not None, published)


if __name__ == "__main__":
    unittest.main()
