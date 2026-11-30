"""Atomic result publication and append-only review receipts in one local SQLite DB."""

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .contract import Conflict, Rejected, fields, key, text
from .source import SCENARIOS, canonical, digest


def now():
    return datetime.now(timezone.utc).isoformat()


class ClosingConnection(sqlite3.Connection):
    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS studies (
                    id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, request TEXT NOT NULL,
                    created TEXT NOT NULL, title TEXT NOT NULL, scenario TEXT NOT NULL,
                    identity TEXT NOT NULL, state TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,
                    cancel_requested INTEGER NOT NULL DEFAULT 0, error TEXT,
                    report TEXT, report_sha256 TEXT, completed TEXT);
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY, study TEXT NOT NULL REFERENCES studies(id),
                    at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS reviews (
                    seq INTEGER PRIMARY KEY, study TEXT NOT NULL REFERENCES studies(id),
                    request_key TEXT NOT NULL, request TEXT NOT NULL, at TEXT NOT NULL,
                    channel TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL,
                    revision INTEGER NOT NULL, report_sha256 TEXT NOT NULL,
                    UNIQUE(study,request_key), UNIQUE(study,channel,revision));
                CREATE TRIGGER IF NOT EXISTS no_review_update BEFORE UPDATE ON reviews BEGIN SELECT RAISE(ABORT,'immutable review'); END;
                CREATE TRIGGER IF NOT EXISTS no_review_delete BEFORE DELETE ON reviews BEGIN SELECT RAISE(ABORT,'immutable review'); END;
                CREATE TRIGGER IF NOT EXISTS no_event_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;
                CREATE TRIGGER IF NOT EXISTS no_event_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;
                CREATE TRIGGER IF NOT EXISTS no_completed_edit BEFORE UPDATE ON studies WHEN OLD.state='completed' BEGIN SELECT RAISE(ABORT,'immutable completed study'); END;
                CREATE VIEW IF NOT EXISTS signal_quality AS
                    SELECT s.id AS study_id,s.title,
                        json_extract(c.value,'$.name') AS signal,
                        json_extract(c.value,'$.rows') AS rows,
                        json_extract(c.value,'$.distinct_finite_clock_bits') AS distinct_clocks,
                        json_extract(c.value,'$.issues.clock_repeat.count') AS repeated_clocks,
                        json_extract(c.value,'$.issues.clock_regression.count') AS clock_regressions,
                        json_extract(c.value,'$.issues.nonfinite_value.count') AS nonfinite_values
                    FROM studies s,json_each(s.report,'$.native.channels') c
                    WHERE s.state='completed';
                CREATE VIEW IF NOT EXISTS release_comparison AS
                    SELECT s.id AS study_id,json_extract(c.value,'$.channel') AS signal,
                        json_extract(c.value,'$.same_value_bits') AS identical_values,
                        json_extract(c.value,'$.different_value_bits') AS changed_values
                    FROM studies s,json_each(s.report,'$.comparison') c
                    WHERE s.state='completed';
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5, factory=ClosingConnection)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    @contextmanager
    def transaction(self):
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def event(db, study, kind, detail):
        db.execute(
            "INSERT INTO events(study,at,kind,detail) VALUES(?,?,?,?)",
            (study, now(), kind, detail),
        )

    def create(self, data, identity):
        fields(data, ("request_key", "title", "scenario"))
        request_key = key(data["request_key"])
        title = text(data["title"], 100)
        if not isinstance(data["scenario"], str) or data["scenario"] not in SCENARIOS:
            raise Rejected("unknown scenario")
        request = canonical(data).decode()
        with self.transaction() as db:
            previous = db.execute(
                "SELECT id,request,identity FROM studies WHERE request_key=?",
                (request_key,),
            ).fetchone()
            if previous:
                if previous["request"] != request or previous["identity"] != identity:
                    raise Conflict(
                        "request key is already bound to different inputs or implementation"
                    )
                return previous["id"]
            if db.execute("SELECT count(*) FROM studies").fetchone()[0] >= 200:
                raise Rejected("workspace limit: 200 immutable studies")
            study = uuid.uuid4().hex
            db.execute(
                "INSERT INTO studies(id,request_key,request,created,title,scenario,identity,state) VALUES(?,?,?,?,?,?,?,'queued')",
                (study, request_key, request, now(), title, data["scenario"], identity),
            )
            self.event(db, study, "queued", "Awaiting owned worker")
            return study

    def recover(self):
        with self.transaction() as db:
            for row in db.execute(
                "SELECT id,cancel_requested FROM studies WHERE state='running'"
            ).fetchall():
                state = "cancelled" if row["cancel_requested"] else "queued"
                db.execute(
                    "UPDATE studies SET state=?,error=NULL WHERE id=?",
                    (state, row["id"]),
                )
                self.event(
                    db,
                    row["id"],
                    "interrupted",
                    "Previous owner ended before publication; " + state,
                )

    def claim(self, identity):
        with self.transaction() as db:
            rows = db.execute(
                "SELECT * FROM studies WHERE state='queued' ORDER BY created,id"
            ).fetchall()
            for row in rows:
                if row["identity"] != identity:
                    db.execute(
                        "UPDATE studies SET state='failed',error='Implementation or source changed; create a new study' WHERE id=?",
                        (row["id"],),
                    )
                    self.event(db, row["id"], "failed", "Identity mismatch on recovery")
                    continue
                attempt = row["attempt"] + 1
                db.execute(
                    "UPDATE studies SET state='running',attempt=? WHERE id=?",
                    (attempt, row["id"]),
                )
                self.event(db, row["id"], "running", f"Worker attempt {attempt}")
                return row["id"], attempt
        return None

    def publish(self, study, attempt, report, identity):
        payload = canonical(report).decode()
        sha = digest(payload.encode())
        with self.transaction() as db:
            row = db.execute("SELECT * FROM studies WHERE id=?", (study,)).fetchone()
            if (
                not row
                or row["state"] != "running"
                or row["attempt"] != attempt
                or row["identity"] != identity
            ):
                raise Conflict("stale worker cannot publish")
            if row["cancel_requested"]:
                db.execute("UPDATE studies SET state='cancelled' WHERE id=?", (study,))
                self.event(
                    db, study, "cancelled", "Cancellation won before result publication"
                )
                return False
            db.execute(
                "UPDATE studies SET state='completed',report=?,report_sha256=?,completed=? WHERE id=?",
                (payload, sha, now(), study),
            )
            self.event(db, study, "completed", "Atomic report published: " + sha)
            return True

    def fail(self, study, attempt, error):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM studies WHERE id=?", (study,)).fetchone()
            if row and row["state"] == "running" and row["attempt"] == attempt:
                state = "cancelled" if row["cancel_requested"] else "failed"
                db.execute(
                    "UPDATE studies SET state=?,error=? WHERE id=?",
                    (state, str(error)[:1000], study),
                )
                self.event(db, study, state, str(error)[:1000])

    def cancel(self, study):
        with self.transaction() as db:
            row = db.execute(
                "SELECT state,cancel_requested FROM studies WHERE id=?", (study,)
            ).fetchone()
            if not row:
                raise Rejected("unknown study")
            if row["state"] not in ("queued", "running"):
                raise Conflict("study is already terminal")
            if not row["cancel_requested"]:
                db.execute(
                    "UPDATE studies SET cancel_requested=1,state=CASE WHEN state='queued' THEN 'cancelled' ELSE state END WHERE id=?",
                    (study,),
                )
                self.event(
                    db,
                    study,
                    "cancel_requested",
                    "No completed result will be replaced",
                )

    def list(self):
        with self.connect() as db:
            return [
                dict(x)
                for x in db.execute(
                    "SELECT id,created,title,scenario,state,attempt,error,cancel_requested,report_sha256 FROM studies ORDER BY created DESC,id DESC"
                )
            ]

    def get(self, study):
        with self.connect() as db:
            row = db.execute("SELECT * FROM studies WHERE id=?", (study,)).fetchone()
            if not row:
                raise Rejected("unknown study")
            result = dict(row)
            result["events"] = [
                dict(x)
                for x in db.execute(
                    "SELECT * FROM events WHERE study=? ORDER BY seq", (study,)
                )
            ]
            result["reviews"] = [
                dict(x)
                for x in db.execute(
                    "SELECT * FROM reviews WHERE study=? ORDER BY seq", (study,)
                )
            ]
            if result["report"]:
                if digest(result["report"].encode()) != result["report_sha256"]:
                    raise RuntimeError("stored report hash mismatch")
                result["report"] = json.loads(result["report"])
            return result

    def review(self, study, data):
        fields(data, ("request_key", "channel", "expected_revision", "status", "note"))
        key(data["request_key"])
        if (
            type(data["expected_revision"]) is not int
            or not 0 <= data["expected_revision"] < 100
        ):
            raise Rejected("invalid review revision")
        if not isinstance(data["status"], str) or data["status"] not in (
            "investigate",
            "explained",
            "excluded",
        ):
            raise Rejected("invalid disposition")
        note = text(data["note"], 1000)
        request = canonical(data).decode()
        with self.transaction() as db:
            previous = db.execute(
                "SELECT * FROM reviews WHERE study=? AND request_key=?",
                (study, data["request_key"]),
            ).fetchone()
            if previous:
                if previous["request"] != request:
                    raise Conflict("review request key changed inputs")
                return dict(previous)
            row = db.execute("SELECT * FROM studies WHERE id=?", (study,)).fetchone()
            if not row or row["state"] != "completed":
                raise Conflict("only completed immutable reports can be reviewed")
            report = json.loads(row["report"])
            if not isinstance(data["channel"], str) or data["channel"] not in {
                x["name"] for x in report["native"]["channels"]
            }:
                raise Rejected("unknown analyzed channel")
            revision = db.execute(
                "SELECT coalesce(max(revision),0) FROM reviews WHERE study=? AND channel=?",
                (study, data["channel"]),
            ).fetchone()[0]
            if revision != data["expected_revision"]:
                raise Conflict(
                    "review changed in another session; refresh before saving"
                )
            if revision >= 99:
                raise Rejected("channel review history limit reached")
            db.execute(
                "INSERT INTO reviews(study,request_key,request,at,channel,status,note,revision,report_sha256) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    study,
                    data["request_key"],
                    request,
                    now(),
                    data["channel"],
                    data["status"],
                    note,
                    revision + 1,
                    row["report_sha256"],
                ),
            )
            return dict(
                db.execute(
                    "SELECT * FROM reviews WHERE seq=last_insert_rowid()"
                ).fetchone()
            )
