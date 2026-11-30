import http.client
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from motion.http import Server, Service
from motion.store import Store


class DummyCatalog:
    def public(self):
        return {"source": "fixture catalog; HTTP contract test"}


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name) / "db.sqlite")
        self.server = Server(
            ("127.0.0.1", 0),
            Service(
                self.store,
                SimpleNamespace(identity="test-method", catalog=DummyCatalog()),
            ),
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def request(self, path="/api/studies", method="GET", body=None, headers=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=5
        )
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            raw = response.read()
            return response.status, dict(response.headers), raw
        finally:
            connection.close()

    def post(self, body, path="/api/studies"):
        return self.request(
            path, "POST", json.dumps(body), {"Content-Type": "application/json"}
        )

    def test_actual_create_export_and_head(self):
        request = {
            "request_key": "http-1",
            "title": "HTTP fixture",
            "scenario": "publisher",
        }
        status, _, raw = self.post(request)
        self.assertEqual(status, 201)
        study = json.loads(raw)["id"]
        self.assertEqual(json.loads(self.post(request)[2])["id"], study)
        status, headers, raw = self.request(f"/api/studies/{study}/export")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        status, head, body = self.request(f"/api/studies/{study}/export", "HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertEqual(int(head["Content-Length"]), len(raw))

    def test_strict_json_and_types(self):
        for body in (
            '{"request_key":"a","request_key":"b","title":"x","scenario":"publisher"}',
            '{"x":NaN}',
            "{}{}",
        ):
            self.assertEqual(
                self.request(
                    method="POST",
                    body=body,
                    headers={"Content-Type": "application/json"},
                )[0],
                400,
            )
        for value in ([], {}, None, True):
            self.assertEqual(
                self.post({"request_key": "x", "title": "x", "scenario": value})[0], 400
            )

    def test_cross_origin_host_and_asset_allowlist(self):
        for headers in (
            {"Origin": "https://evil.example"},
            {"Host": "evil.example"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            self.assertEqual(self.request(headers=headers)[0], 400)
        for path in (
            "/.runtime/demo/studies.sqlite",
            "/../motion/store.py",
            "/fonts/../app.js",
        ):
            self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(self.request("/")[0], 200)

    def test_review_invalid_nested_type_returns_400(self):
        study = self.store.create(
            {"request_key": "x", "title": "test", "scenario": "publisher"},
            "test-method",
        )
        self.store.claim("test-method")
        self.store.publish(
            study,
            1,
            {"native": {"channels": [{"name": "original:test"}]}},
            "test-method",
        )
        payload = {
            "request_key": "r",
            "channel": "original:test",
            "expected_revision": 0,
            "status": [],
            "note": "test",
        }
        self.assertEqual(self.post(payload, f"/api/studies/{study}/review")[0], 400)

    def test_drip_body_is_bounded_by_absolute_deadline(self):
        connection = socket.create_connection(
            ("127.0.0.1", self.server.server_port), timeout=4
        )
        try:
            headers = f"POST /api/studies HTTP/1.1\r\nHost: 127.0.0.1:{self.server.server_port}\r\nContent-Type: application/json\r\nContent-Length: 100\r\n\r\n"
            connection.sendall(headers.encode())
            start = time.monotonic()

            def drip():
                try:
                    for _ in range(25):
                        connection.sendall(b" ")
                        time.sleep(0.1)
                except OSError:
                    pass

            thread = threading.Thread(target=drip)
            thread.start()
            response = connection.recv(4096)
            self.assertIn(b" 408 ", response)
            self.assertLess(time.monotonic() - start, 3)
            connection.close()
            thread.join(timeout=3)
            self.assertFalse(thread.is_alive())
        finally:
            connection.close()


if __name__ == "__main__":
    unittest.main()
