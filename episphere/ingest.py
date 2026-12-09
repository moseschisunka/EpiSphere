"""Reading weekly counts from a file.

The file is a table with one count per row: which unit, which disease, which
week, how many cases. Nothing is guessed. A row that cannot be read is refused
and listed with the reason, and the rest of the file is still accepted.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Tuple

from . import weeks
from .store import Store, clean, key

COLUMNS = {
    "unit": ("unit", "facility", "health facility", "orgunit", "org unit", "organisation unit", "organization unit", "district", "site"),
    "disease": ("disease", "condition", "data element", "dataelement", "data", "indicator"),
    "week": ("week", "period", "epi week", "epiweek", "week starting", "date"),
    "cases": ("cases", "value", "count", "number", "total"),
}
MAX_CASES = 1_000_000
MAX_ERRORS_KEPT = 200


@dataclass
class Parsed:
    rows: List[Tuple[str, str, int, int]] = field(default_factory=list)  # unit, disease, week, cases
    errors: List[Tuple[int, str]] = field(default_factory=list)         # line number, what is wrong
    error_count: int = 0
    blanks: int = 0        # rows with no number: read as "no report", never as zero
    duplicates: int = 0    # rows repeated with the same number
    problem: Optional[str] = None  # set when the file as a whole cannot be read

    def refuse(self, line: int, why: str) -> None:
        self.error_count += 1
        if len(self.errors) < MAX_ERRORS_KEPT:
            self.errors.append((line, why))


def parse(text: str, this_week: Optional[int] = None) -> Parsed:
    out = Parsed()
    text = text.lstrip("﻿")
    if not text.strip():
        out.problem = "The file is empty."
        return out
    first = text.splitlines()[0]
    delimiter = max(",;\t", key=first.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        header = [clean(h).casefold() for h in next(reader)]
    except (StopIteration, csv.Error):
        out.problem = "The file could not be read as a table."
        return out
    where: Dict[str, int] = {}
    for name, aliases in COLUMNS.items():
        found = [i for i, h in enumerate(header) if h in aliases]
        if not found:
            out.problem = f'No column for the {name}. Name it "{name}". The columns found were: {", ".join(h or "(blank)" for h in header)}.'
            return out
        where[name] = found[0]

    this_week = weeks.index(date.today()) if this_week is None else this_week
    seen: Dict[Tuple[str, str, int], Tuple[int, int]] = {}  # -> (cases, line)
    clash = set()
    try:
        for line, row in enumerate(reader, start=2):
            if not any(cell.strip() for cell in row):
                continue
            cell = lambda name: row[where[name]].strip() if where[name] < len(row) else ""  # noqa: E731
            unit, disease, week_text, value = clean(cell("unit")), clean(cell("disease")), cell("week"), cell("cases")
            if not unit:
                out.refuse(line, "The unit is blank.")
                continue
            if not disease:
                out.refuse(line, "The disease is blank.")
                continue
            try:
                week = weeks.parse(week_text)
            except ValueError as err:
                out.refuse(line, str(err))
                continue
            if week > this_week:
                out.refuse(line, f"{weeks.label(week)} has not happened yet.")
                continue
            if week < weeks.parse("1990W01"):
                out.refuse(line, f"{weeks.label(week)} is too long ago to be a surveillance report.")
                continue
            if value == "":
                out.blanks += 1
                continue
            try:
                number = float(value.replace(" ", ""))
            except ValueError:
                out.refuse(line, f'"{value}" is not a number.')
                continue
            if number != int(number):
                out.refuse(line, f"{value} is not a whole number of cases.")
                continue
            cases = int(number)
            if cases < 0:
                out.refuse(line, "A count cannot be below zero.")
                continue
            if cases > MAX_CASES:
                out.refuse(line, f"{cases:,} cases in one week is too large to be believed.")
                continue
            ident = (key(unit), key(disease), week)
            if ident in seen:
                earlier, earlier_line = seen[ident]
                if earlier == cases:
                    out.duplicates += 1
                else:
                    clash.add(ident)
                    out.refuse(line, f"{unit}, {disease}, {weeks.label(week)} appears twice with different counts ({earlier} on line {earlier_line}, {cases} here). Neither was accepted.")
                continue
            seen[ident] = (cases, line)
            out.rows.append((unit, disease, week, cases))
    except csv.Error:
        out.problem = "The file could not be read as a table."
        return out
    if clash:
        out.rows = [r for r in out.rows if (key(r[0]), key(r[1]), r[2]) not in clash]
    if not out.rows and not out.error_count:
        out.problem = "The file has column headings but no counts."
    return out


def preview(store: Store, parsed: Parsed) -> dict:
    """What accepting this file would change, without changing anything."""
    new_units = sorted({r[0] for r in parsed.rows if store.unit_id(r[0], create=False) is None}, key=str.casefold)
    new_diseases = sorted({r[1] for r in parsed.rows if store.disease_id(r[1], create=False) is None}, key=str.casefold)
    new = same = changed = 0
    for unit, disease, week, cases in parsed.rows:
        uid, did = store.unit_id(unit, create=False), store.disease_id(disease, create=False)
        row = None
        if uid is not None and did is not None:
            row = store.db.execute("SELECT cases FROM reports WHERE unit_id = ? AND disease_id = ? AND week = ?", (uid, did, week)).fetchone()
        if row is None:
            new += 1
        elif row["cases"] == cases:
            same += 1
        else:
            changed += 1
    span = (min(r[2] for r in parsed.rows), max(r[2] for r in parsed.rows)) if parsed.rows else (None, None)
    return {"accepted": len(parsed.rows), "new": new, "same": same, "changed": changed, "refused": parsed.error_count,
            "blanks": parsed.blanks, "duplicates": parsed.duplicates, "new_units": new_units, "new_diseases": new_diseases,
            "first_week": span[0], "last_week": span[1]}


def apply(store: Store, rows: List[Tuple[str, str, int, int]], filename: str = "", batch_id: Optional[int] = None) -> dict:
    """Save the accepted rows. All of them are saved, or none."""
    counts = {"new": 0, "same": 0, "changed": 0}
    if batch_id is None:
        batch_id = store.new_batch(filename, "applying", {}, [])
    try:
        for unit, disease, week, cases in rows:
            counts[store.put_report(store.unit_id(unit), store.disease_id(disease), int(week), int(cases), batch_id)] += 1
    except Exception:
        store.db.rollback()
        store.finish_batch(batch_id, "failed")
        raise
    store.db.commit()
    summary = {"accepted": len(rows), **counts}
    store.finish_batch(batch_id, "applied", summary)
    store.bump()
    return summary
