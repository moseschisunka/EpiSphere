"""The weekly review: every unit and disease, one answer each."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .detect import Settings, _limits, assess
from .district import District
from .store import Store

HISTORY = 330          # weeks of history handed to the detector; it looks back five years
ACTIVE_WITHIN = 26     # a unit silent for longer than this is treated as no longer reporting


def series(rows: Dict[int, int], reported: set, upto: int, blanks_are_zero: bool, first: Optional[int] = None) -> Tuple[int, List[Optional[int]]]:
    """A unit's weekly counts for one disease, oldest first, with None where there was no report.

    A week in which the unit sent a report but did not mention this disease is read as
    zero cases if the setting says so. A week in which the unit sent nothing is never zero.
    """
    start = max(min(rows) if first is None else first, upto - HISTORY + 1)
    counts: List[Optional[int]] = []
    for week in range(start, upto + 1):
        if week in rows:
            counts.append(rows[week])
        elif blanks_are_zero and week in reported:
            counts.append(0)
        else:
            counts.append(None)
    return start, counts


def districts(store: Store, week: int, settings: Optional[Settings] = None) -> Dict[int, Tuple[District, Dict[int, Tuple[int, List[Optional[int]]]]]]:
    """For each disease: every unit's counts up to `week`, and the district model built from them all.

    The district model tells a unit with too little history of its own what is usual,
    going by the season in the district's other units (see district.py).
    """
    settings = settings or store.settings
    reported = store.reported_weeks()
    blanks = store.blanks_are_zero
    grouped: Dict[int, Dict[int, Tuple[int, List[Optional[int]]]]] = {}
    for (uid, did), rows in store.pair_rows(week).items():
        grouped.setdefault(did, {})[uid] = series(rows, reported.get(uid, set()), week, blanks)
    return {did: (District(units, settings), units) for did, units in grouped.items()}


def run(store: Store, week: int, settings: Optional[Settings] = None) -> int:
    """Assess every unit and disease for one week and save the answers. Returns how many were assessed."""
    settings = settings or store.settings
    any_case = {d["id"]: bool(d["any_case"]) for d in store.diseases()}
    out = []
    for did, (district, units) in districts(store, week, settings).items():
        for uid, (_, counts) in units.items():
            a = assess(counts, settings=settings, any_case=any_case.get(did, False), district=district.provider(uid))
            out.append((uid, did, a.status, a.observed, a.expected, a.threshold, a.basis, a.weeks_used, a.rule, a.reason, a.strength))
    store.save_assessments(week, out)
    return len(out)


def ensure(store: Store, week: int) -> None:
    """Work the week out again if data or settings changed since it was last reviewed."""
    if store.reviewed_version(week) != store.version:
        run(store, week)


@dataclass
class Silent:
    unit_id: int
    unit: str
    weeks_silent: int        # how many weeks in a row, counting this one
    usual_rate: float        # share of the 12 weeks before the silence in which it reported


@dataclass
class Summary:
    week: int
    signals: List[dict]
    silent: List[Silent]
    expected_units: int
    reporting_units: int
    assessed: int
    too_little_history: int
    within_usual: int

    @property
    def completeness(self) -> Optional[float]:
        return self.reporting_units / self.expected_units if self.expected_units else None


def summary(store: Store, week: int) -> Summary:
    ensure(store, week)
    rows = store.assessments(week)
    states = store.states(week)
    signals = []
    for r in rows:
        if r["status"] != "signal":
            continue
        action = states.get((r["unit_id"], r["disease_id"]))
        over = (r["observed"] / max(r["threshold"], 1)) if r["threshold"] is not None else 1.0
        signals.append({**dict(r), "state": action["outcome"] if action else "new", "over": over})
    order = {"new": 0, "checking": 1, "real": 2, "not_real": 3}
    signals.sort(key=lambda s: (order[s["state"]], -s["over"], s["unit"].casefold()))

    reported = store.reported_weeks()
    names = {u["id"]: u["name"] for u in store.units()}
    silent: List[Silent] = []
    expected = reporting = 0
    for uid, seen in reported.items():
        earlier = [w for w in seen if w <= week]
        if not earlier:
            continue                      # this unit had not started reporting yet
        last = max(earlier)
        if week - last > ACTIVE_WITHIN:
            continue                      # long silent: no longer counted as a reporting unit
        expected += 1
        if last == week:
            reporting += 1
            continue
        before = range(last - 11, last + 1)
        silent.append(Silent(uid, names[uid], week - last, sum(w in seen for w in before) / 12))
    silent.sort(key=lambda s: (-s.usual_rate, s.unit.casefold()))

    return Summary(week, signals, silent, expected, reporting,
                   assessed=sum(r["status"] in ("signal", "expected") for r in rows),
                   too_little_history=sum(r["status"] == "too_little_history" for r in rows),
                   within_usual=sum(r["status"] == "expected" for r in rows))


def history(store: Store, uid: int, did: int, upto: int, span: int = 104, settings: Optional[Settings] = None) -> List[dict]:
    """The last `span` weeks of one unit and disease, each with what was usual and where the line was."""
    settings = settings or store.settings
    found = districts(store, upto, settings).get(did)
    if not found or uid not in found[1]:
        return []
    district, units = found
    disease = store.disease(did)
    start, counts = units[uid]
    usual = district.provider(uid)
    out = []
    for t in range(max(0, len(counts) - span), len(counts)):
        a = assess(counts, t, settings, bool(disease["any_case"]), district=usual)
        limits = None if disease["any_case"] else _limits(counts, t, settings, usual)
        out.append({"week": start + t, "cases": counts[t], "status": a.status,
                    "expected": limits[0] if limits else None, "line": limits[1] if limits else None,
                    "held": limits[4] if limits else 1})
    return out
