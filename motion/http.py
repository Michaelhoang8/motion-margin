import mimetypes
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import numpy as np

from .contract import Conflict, Rejected, decode, fields
from .source import ROOT, canonical, records, sample

DRIVE = "/drive/"
SAME_ORIGIN = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
# The drive is one closed file: its own script and fonts, and no way to talk to anything.
ONE_FILE = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; frame-ancestors 'none'"


class Service:
    def __init__(self, store, engine):
        self.store, self.engine = store, engine
        self.catalog = engine.catalog
        self.assets = {"/": (ROOT / "web/index.html", "text/html")}
        self.assets["/legacy/"] = (ROOT / "legacy/index.html", "text/html")
        for name, content in (
            ("style.css", "text/css"),
            ("app.js", "text/javascript"),
            ("core.js", "text/javascript"),
        ):
            self.assets["/legacy/" + name] = (ROOT / "legacy" / name, content)
        self.assets[DRIVE] = (ROOT / "drive/index.html", "text/html")
        for font in ("OleoScript.woff2", "Saira.woff2"):
            self.assets["/fonts/" + font] = (ROOT / "drive/page" / font, "font/woff2")
        for file in (ROOT / "web").rglob("*"):
            if file.is_file() and file.suffix in (".css", ".js", ".ttf", ".woff2"):
                self.assets["/" + file.relative_to(ROOT / "web").as_posix()] = (
                    file,
                    mimetypes.guess_type(file.name)[0] or "application/octet-stream",
                )

    def source_bound(self, study):
        row = self.store.get(study)
        if row["state"] != "completed":
            raise Conflict("study has no published result")
        if row["report"]["binding"]["source_identity"] != self.catalog.identity:
            raise Conflict("study uses different publisher bytes")
        return row

    def plot(self, study, query):
        row = self.source_bound(study)
        variant = one(query, "variant")
        channel = one(query, "channel")
        start = integer(one(query, "start", "0"), 0, 24782)
        end = integer(one(query, "end", "24783"), start + 1, 24783)
        data = self.catalog.array(variant, channel)
        ordinals, values = records(data, row["scenario"], variant, channel)
        selected = set()
        stride = max(1, int(np.ceil((end - start) / 600)))
        for left in range(start, end, stride):
            right = min(left + stride, end)
            selected.update((left, right - 1))
            part = values[left:right, 0] if values.ndim == 2 else values[left:right]
            finite = np.flatnonzero(np.isfinite(part))
            if len(finite):
                selected.add(left + int(finite[np.argmin(part[finite])]))
                selected.add(left + int(finite[np.argmax(part[finite])]))
        points = []
        for index in sorted(selected):
            value = float(values[index, 0] if values.ndim == 2 else values[index])
            clock = float(values[index, 1]) if values.ndim == 2 else None
            points.append(
                [
                    index,
                    int(ordinals[index]),
                    value if np.isfinite(value) else None,
                    clock if clock is None or np.isfinite(clock) else None,
                ]
            )
        return {
            "variant": variant,
            "channel": channel,
            "start": start,
            "end": end,
            "total_rows": len(values),
            "points": points,
            "sampling": "First, last, minimum and maximum value per contiguous bucket; raw sample inspection remains exact",
        }


def one(query, key, default=None):
    values = query.get(key, [default])
    if len(values) != 1 or values[0] is None:
        raise Rejected("missing or repeated query parameter: " + key)
    return values[0]


def integer(value, minimum, maximum):
    if not re.fullmatch(r"[0-9]{1,8}", value):
        raise Rejected("invalid integer query")
    result = int(value)
    if not minimum <= result <= maximum:
        raise Rejected("integer outside range")
    return result


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, service):
        self.service = service
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(address, Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            request.close()
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def log_message(self, *_):
        pass

    def check_origin(self):
        host = self.headers.get_all("Host", [])
        accepted = {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }
        if len(host) != 1 or host[0] not in accepted:
            raise Rejected("loopback Host required")
        origin = self.headers.get_all("Origin", [])
        if origin and (
            len(origin) != 1 or origin[0] not in {"http://" + x for x in accepted}
        ):
            raise Rejected("same-origin request required")
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            raise Rejected("cross-site request rejected")

    def send(self, status, value, content="application/json", attachment=None):
        body = value if isinstance(value, bytes) else canonical(value)
        self.send_response(status)
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            ONE_FILE if self.path.split("?")[0] == DRIVE else SAME_ORIGIN,
        )
        if attachment:
            self.send_header(
                "Content-Disposition", f'attachment; filename="{attachment}"'
            )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def body(self):
        if (
            self.headers.get_all("Transfer-Encoding")
            or len(self.headers.get_all("Content-Length", [])) != 1
        ):
            raise Rejected("one bounded Content-Length required")
        length = integer(self.headers["Content-Length"], 1, 16384)
        if (
            self.headers.get("Content-Type", "").split(";")[0].strip()
            != "application/json"
        ):
            raise Rejected("JSON content type required")
        chunks = []
        deadline = time.monotonic() + 2
        remaining = length
        while remaining:
            budget = deadline - time.monotonic()
            if budget <= 0:
                raise TimeoutError("body deadline exceeded")
            self.connection.settimeout(budget)
            chunk = self.rfile.read1(min(4096, remaining))
            if not chunk:
                raise Rejected("truncated body")
            chunks.append(chunk)
            remaining -= len(chunk)
        return decode(b"".join(chunks))

    def dispatch(self):
        self.check_origin()
        if len(self.path) > 2048:
            raise Rejected("request target too long")
        split = urlsplit(self.path)
        path = unquote(split.path)
        query = parse_qs(split.query, keep_blank_values=True, max_num_fields=12)
        service = self.server.service
        if self.command in ("GET", "HEAD"):
            if path in service.assets:
                file, content = service.assets[path]
                return self.send(200, file.read_bytes(), content)
            if path == "/api/source":
                return self.send(200, service.catalog.public())
            if path == "/api/studies":
                return self.send(200, service.store.list())
            match = re.fullmatch(
                r"/api/studies/([0-9a-f]{32})(?:/(plot|sample|export))?", path
            )
            if match:
                study, action = match.groups()
                if action == "plot":
                    return self.send(200, service.plot(study, query))
                if action == "sample":
                    row = service.source_bound(study)
                    return self.send(
                        200,
                        sample(
                            service.catalog,
                            one(query, "variant"),
                            one(query, "channel"),
                            integer(one(query, "row"), 0, 24782),
                            row["scenario"],
                        ),
                    )
                result = service.store.get(study)
                return self.send(
                    200,
                    result,
                    attachment=f"motion-margin-{study}.json"
                    if action == "export"
                    else None,
                )
        if self.command == "POST":
            data = self.body()
            if path == "/api/studies":
                return self.send(
                    201, {"id": service.store.create(data, service.engine.identity)}
                )
            match = re.fullmatch(r"/api/studies/([0-9a-f]{32})/(review|cancel)", path)
            if match:
                study, action = match.groups()
                if action == "review":
                    return self.send(200, service.store.review(study, data))
                fields(data, ())
                service.store.cancel(study)
                return self.send(200, {"state": "cancellation requested"})
        return self.send(404, {"error": "route not found"})

    def handle_request(self):
        try:
            self.dispatch()
        except Rejected as error:
            self.send(error.status, {"error": str(error)})
        except (ValueError, KeyError) as error:
            self.send(400, {"error": str(error)})
        except (TimeoutError, socket.timeout):
            self.send(408, {"error": "request body deadline exceeded"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self.send(503, {"error": "local service could not complete the request"})

    do_GET = handle_request
    do_HEAD = handle_request
    do_POST = handle_request
