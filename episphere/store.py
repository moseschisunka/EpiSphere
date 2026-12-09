"""Everything EpiSphere remembers, in one SQLite file.

Only weekly counts are kept: a unit, a disease, a week and a number. There is no
table for patients and nothing here can identify a person.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

SCHEMA = """
CREATE TABLE IF NOT EXISTS units (id INTEGER PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS diseases (id INTEGER PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL UNIQUE, any_case INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS reports (
  unit_id INTEGER NOT NULL, disease_id INTEGER NOT NULL, week INTEGER NOT NULL, cases INTEGER NOT NULL, batch_id INTEGER,
  PRIMARY KEY (unit_id, disease_id, week));
CREATE INDEX IF NOT EXISTS reports_unit_week ON reports (unit_id, week);
CREATE TABLE IF NOT EXISTS report_changes (
  id INTEGER PRIMARY KEY, unit_id INTEGER, disease_id INTEGER, week INTEGER, old_cases INTEGER, new_cases INTEGER, batch_id INTEGER, at TEXT);
CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY, filename TEXT, at TEXT, status TEXT, summary TEXT, rows TEXT);
CREATE TABLE IF NOT EXISTS assessments (
  unit_id INTEGER NOT NULL, disease_id INTEGER NOT NULL, week INTEGER NOT NULL, status TEXT NOT NULL,
  observed INTEGER, expected REAL, threshold INTEGER, basis TEXT, weeks_used INTEGER, rule TEXT, reason TEXT,
  first_flagged_at TEXT, PRIMARY KEY (unit_id, disease_id, week));
CREATE INDEX IF NOT EXISTS assessments_week ON assessments (week, status);
CREATE TABLE IF NOT EXISTS weeks_reviewed (week INTEGER PRIMARY KEY, version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS actions (
  id INTEGER PRIMARY KEY, unit_id INTEGER NOT NULL, disease_id INTEGER NOT NULL, week INTEGER NOT NULL,
  outcome TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

# Diseases for which a single case must be checked at once. Only a starting point:
# every country's own guideline decides, and the setting can be changed per disease.
ANY_CASE_HINTS = ("cholera", "ebola", "marburg", "haemorrhagic", "hemorrhagic", "plague", "yellow fever", "polio", "flaccid paralysis")

OUTCOMES = {
    "checking": "Being checked",
    "real": "Real rise, responding",
    "not_real": "Not an outbreak",
}


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def clean(name: str) -> str:
    return re.sub(r"\s+", " ", str(name)).strip()


def key(name: str) -> str:
    return clean(name).casefold()


class Store:
    def __init__(self, path: str = "episphere.db"):
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        if "strength" not in {r["name"] for r in self.db.execute("PRAGMA table_info(assessments)")}:
            self.db.execute("ALTER TABLE assessments ADD COLUMN strength REAL")      # files made before evidence strength was kept
        self.db.commit()
        from .detect import METHOD_VERSION
        if self.get("method") != METHOD_VERSION:      # a newer method: every week is worked out again
            self.set("method", METHOD_VERSION)
            self.bump()

    # ------------------------------------------------------------- settings
    def get(self, name: str, default: Optional[str] = None) -> Optional[str]:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (name,)).fetchone()
        return row["value"] if row else default

    def set(self, name: str, value: str) -> None:
        self.db.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (name, str(value)))
        self.db.commit()

    @property
    def version(self) -> int:
        """Goes up whenever data or settings change, so stale answers are worked out again."""
        return int(self.get("version", "0"))

    def bump(self) -> None:
        self.set("version", str(self.version + 1))

    @property
    def settings(self):
        """The method's settings, with the choices made on the Settings screen."""
        from .detect import Settings
        return Settings(catch_up=self.get("catch_up", "1") == "1")

    def real_rises(self) -> set:
        """(unit, disease, week) of every signal whose latest record says it was a real rise."""
        latest = {}
        for r in self.db.execute("SELECT unit_id, disease_id, week, outcome FROM actions ORDER BY id"):
            latest[(r["unit_id"], r["disease_id"], r["week"])] = r["outcome"]
        return {k for k, v in latest.items() if v == "real"}

    @property
    def blanks_are_zero(self) -> bool:
        """When a unit sent a report for a week but left a disease out, read that as zero cases."""
        return self.get("blanks_are_zero", "1") == "1"

    # ------------------------------------------------------ units, diseases
    def unit_id(self, name: str, create: bool = True) -> Optional[int]:
        row = self.db.execute("SELECT id FROM units WHERE key = ?", (key(name),)).fetchone()
        if row or not create:
            return row["id"] if row else None
        return self.db.execute("INSERT INTO units (name, key) VALUES (?, ?)", (clean(name), key(name))).lastrowid

    def disease_id(self, name: str, create: bool = True) -> Optional[int]:
        row = self.db.execute("SELECT id FROM diseases WHERE key = ?", (key(name),)).fetchone()
        if row or not create:
            return row["id"] if row else None
        any_case = int(any(h in key(name) for h in ANY_CASE_HINTS))
        return self.db.execute("INSERT INTO diseases (name, key, any_case) VALUES (?, ?, ?)", (clean(name), key(name), any_case)).lastrowid

    def units(self) -> List[sqlite3.Row]:
        return self.db.execute("SELECT * FROM units ORDER BY name COLLATE NOCASE").fetchall()

    def diseases(self) -> List[sqlite3.Row]:
        return self.db.execute("SELECT * FROM diseases ORDER BY name COLLATE NOCASE").fetchall()

    def unit(self, uid: int) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM units WHERE id = ?", (uid,)).fetchone()

    def disease(self, did: int) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM diseases WHERE id = ?", (did,)).fetchone()

    def set_any_case(self, did: int, any_case: bool) -> None:
        self.db.execute("UPDATE diseases SET any_case = ? WHERE id = ?", (int(any_case), did))
        self.db.commit()

    # -------------------------------------------------------------- reports
    def put_report(self, uid: int, did: int, week: int, cases: int, batch_id: Optional[int]) -> str:
        """Save one count. Returns 'new', 'same' or 'changed'. A changed count keeps its old value on record."""
        row = self.db.execute("SELECT cases FROM reports WHERE unit_id = ? AND disease_id = ? AND week = ?", (uid, did, week)).fetchone()
        if row is None:
            self.db.execute("INSERT INTO reports VALUES (?, ?, ?, ?, ?)", (uid, did, week, cases, batch_id))
            return "new"
        if row["cases"] == cases:
            return "same"
        self.db.execute("INSERT INTO report_changes (unit_id, disease_id, week, old_cases, new_cases, batch_id, at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (uid, did, week, row["cases"], cases, batch_id, now()))
        self.db.execute("UPDATE reports SET cases = ?, batch_id = ? WHERE unit_id = ? AND disease_id = ? AND week = ?", (cases, batch_id, uid, did, week))
        return "changed"

    def has_data(self) -> bool:
        return self.db.execute("SELECT 1 FROM reports LIMIT 1").fetchone() is not None

    def week_range(self) -> Tuple[Optional[int], Optional[int]]:
        row = self.db.execute("SELECT MIN(week) AS a, MAX(week) AS b FROM reports").fetchone()
        return row["a"], row["b"]

    def reported_weeks(self) -> Dict[int, Set[int]]:
        """For each unit, the weeks in which it sent anything at all."""
        out: Dict[int, Set[int]] = {}
        for row in self.db.execute("SELECT DISTINCT unit_id, week FROM reports"):
            out.setdefault(row["unit_id"], set()).add(row["week"])
        return out

    def pair_rows(self, upto: int) -> Dict[Tuple[int, int], Dict[int, int]]:
        """Every unit and disease that has ever been reported together, with its counts by week."""
        out: Dict[Tuple[int, int], Dict[int, int]] = {}
        for row in self.db.execute("SELECT unit_id, disease_id, week, cases FROM reports WHERE week <= ?", (upto,)):
            out.setdefault((row["unit_id"], row["disease_id"]), {})[row["week"]] = row["cases"]
        return out

    def rows_for(self, uid: int, did: int) -> Dict[int, int]:
        return {r["week"]: r["cases"] for r in self.db.execute("SELECT week, cases FROM reports WHERE unit_id = ? AND disease_id = ?", (uid, did))}

    def unit_weeks(self, uid: int) -> Set[int]:
        return {r["week"] for r in self.db.execute("SELECT DISTINCT week FROM reports WHERE unit_id = ?", (uid,))}

    def changes_for(self, uid: int, did: int, week: int) -> List[sqlite3.Row]:
        return self.db.execute("SELECT * FROM report_changes WHERE unit_id = ? AND disease_id = ? AND week = ? ORDER BY id", (uid, did, week)).fetchall()

    # -------------------------------------------------------------- batches
    def new_batch(self, filename: str, status: str, summary: dict, rows: list) -> int:
        cur = self.db.execute("INSERT INTO batches (filename, at, status, summary, rows) VALUES (?, ?, ?, ?, ?)",
                              (filename, now(), status, json.dumps(summary), json.dumps(rows)))
        self.db.commit()
        return cur.lastrowid

    def batch(self, bid: int) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM batches WHERE id = ?", (bid,)).fetchone()

    def finish_batch(self, bid: int, status: str, summary: Optional[dict] = None) -> None:
        if summary is None:
            self.db.execute("UPDATE batches SET status = ?, rows = '[]' WHERE id = ?", (status, bid))
        else:
            self.db.execute("UPDATE batches SET status = ?, summary = ?, rows = '[]' WHERE id = ?", (status, json.dumps(summary), bid))
        self.db.commit()

    def batches(self, limit: int = 10) -> List[sqlite3.Row]:
        return self.db.execute("SELECT * FROM batches WHERE status = 'applied' ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

    # ---------------------------------------------------------- assessments
    def save_assessments(self, week: int, rows: List[tuple]) -> None:
        """rows: (unit, disease, status, observed, expected, threshold, basis, weeks_used, rule, reason, strength)."""
        flagged = {(r["unit_id"], r["disease_id"]): r["first_flagged_at"] for r in
                   self.db.execute("SELECT unit_id, disease_id, first_flagged_at FROM assessments WHERE week = ? AND status = 'signal'", (week,))}
        self.db.execute("DELETE FROM assessments WHERE week = ?", (week,))
        stamp = now()
        self.db.executemany(
            "INSERT INTO assessments (unit_id, disease_id, week, status, observed, expected, threshold, basis, weeks_used, rule, reason, first_flagged_at, strength) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(u, d, week, status, obs, exp, thr, basis, used, rule, reason,
              (flagged.get((u, d)) or stamp) if status == "signal" else None, strength)
             for (u, d, status, obs, exp, thr, basis, used, rule, reason, strength) in rows])
        self.db.execute("INSERT INTO weeks_reviewed (week, version) VALUES (?, ?) ON CONFLICT(week) DO UPDATE SET version = excluded.version", (week, self.version))
        self.db.commit()

    def reviewed_version(self, week: int) -> Optional[int]:
        row = self.db.execute("SELECT version FROM weeks_reviewed WHERE week = ?", (week,)).fetchone()
        return row["version"] if row else None

    def assessments(self, week: int) -> List[sqlite3.Row]:
        return self.db.execute(
            "SELECT a.*, u.name AS unit, d.name AS disease, d.any_case FROM assessments a "
            "JOIN units u ON u.id = a.unit_id JOIN diseases d ON d.id = a.disease_id WHERE a.week = ?", (week,)).fetchall()

    def assessment(self, uid: int, did: int, week: int) -> Optional[sqlite3.Row]:
        return self.db.execute("SELECT * FROM assessments WHERE unit_id = ? AND disease_id = ? AND week = ?", (uid, did, week)).fetchone()

    # -------------------------------------------------------------- actions
    def add_action(self, uid: int, did: int, week: int, outcome: str, note: str) -> None:
        if outcome not in OUTCOMES:
            raise ValueError("unknown outcome")
        self.db.execute("INSERT INTO actions (unit_id, disease_id, week, outcome, note, at) VALUES (?, ?, ?, ?, ?, ?)",
                        (uid, did, week, outcome, clean(note)[:2000], now()))
        self.db.commit()

    def actions(self, uid: int, did: int, week: int) -> List[sqlite3.Row]:
        return self.db.execute("SELECT * FROM actions WHERE unit_id = ? AND disease_id = ? AND week = ? ORDER BY id", (uid, did, week)).fetchall()

    def states(self, week: int) -> Dict[Tuple[int, int], sqlite3.Row]:
        """The latest action recorded for each signal of a week."""
        out = {}
        for row in self.db.execute("SELECT * FROM actions WHERE week = ? ORDER BY id", (week,)):
            out[(row["unit_id"], row["disease_id"])] = row
        return out
