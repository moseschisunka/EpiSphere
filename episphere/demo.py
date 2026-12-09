"""Made-up data for trying EpiSphere out.

Every unit and every number written by this module is invented. Nothing here
describes a real place. The file it fills is marked as a demonstration, and
every screen then carries a banner saying so.
"""
from __future__ import annotations

from math import cos, pi, sin, sqrt
from random import Random
from typing import Dict, List, Tuple

from . import ingest, review, weeks
from .simulate import _count, _poisson
from .store import Store

UNITS = [  # (made-up name, relative size, share of weeks with no report)
    ("Demo Clinic 01", 1.6, 0.02), ("Demo Clinic 02", 1.2, 0.03), ("Demo Clinic 03", 1.0, 0.02), ("Demo Clinic 04", 0.9, 0.04),
    ("Demo Health Post 05", 0.5, 0.05), ("Demo Health Post 06", 0.45, 0.22), ("Demo Health Post 07", 0.6, 0.03),
    ("Demo Health Post 08", 0.4, 0.06), ("Demo Health Centre 09", 2.2, 0.01), ("Demo Health Centre 10", 1.9, 0.02),
    ("Demo Health Post 11", 0.35, 0.05), ("Demo Health Post 12", 0.55, 0.04),
]
DISEASES = [  # (name, usual weekly cases at a unit of size 1, strength of season, bounce, week of the year it peaks)
    ("Malaria", 60, 0.65, 3.5, 8),
    ("Diarrhoea without blood", 18, 0.35, 2.0, 46),
    ("Dysentery", 3, 0.2, 1.5, 46),
    ("Typhoid fever", 1.2, 0.1, 1.3, 2),
    ("Measles", 0.12, 0.0, 1.2, 0),
    ("Cholera", 0.0, 0.0, 1.0, 0),
]
YEARS = 6


def build(seed: int = 7, last_week: int = None) -> List[Tuple[str, str, int, int]]:
    """Rows of (unit, disease, week, cases) for the demonstration."""
    rng = Random(seed)
    last = weeks.last_complete() if last_week is None else last_week
    n = YEARS * 52
    first = last - n + 1
    rows: List[Tuple[str, str, int, int]] = []
    silent_now = {"Demo Health Post 08": 1, "Demo Health Post 06": 3}  # units that stop reporting at the end, and for how many weeks
    for unit, size, miss in UNITS:
        missing = {t for t in range(n) if rng.random() < miss}
        missing |= set(range(n - silent_now.get(unit, 0), n))
        series: Dict[str, List[int]] = {}
        for name, base, season, bounce, peak in DISEASES:
            drift = rng.uniform(-0.05, 0.05)
            counts = []
            for t in range(n):
                woy = (first + t) % 52
                mean = base * size * (1 + season * cos(2 * pi * (woy - peak) / 52)) * (1 + drift) ** (t / 52)
                counts.append(_count(rng, mean, bounce) if mean > 0 else 0)
            series[name] = counts

        def outbreak(disease: str, start: int, length: int, peak_extra: float) -> None:
            for i in range(length):
                if 0 <= start + i < n:
                    series[disease][start + i] += _poisson(rng, peak_extra * sin(pi * (i + 1) / (length + 1)))

        # an old outbreak in every unit's malaria history, which must not be learned as normal
        outbreak("Malaria", rng.randrange(60, n - 120), 6, 6 * sqrt(3.5 * 60 * size))
        if unit == "Demo Clinic 03":      # rising now: the third week of a malaria outbreak
            outbreak("Malaria", n - 3, 7, 5.5 * sqrt(3.5 * 60 * size))
        if unit == "Demo Health Centre 10":  # diarrhoea and dysentery rising together
            outbreak("Diarrhoea without blood", n - 2, 6, 5 * sqrt(2.0 * 18 * size))
            outbreak("Dysentery", n - 2, 6, 14)
        if unit == "Demo Health Post 07":
            series["Measles"][n - 1] = 5
            series["Measles"][n - 2] = 2
        if unit == "Demo Health Centre 09":
            series["Cholera"][n - 1] = 2
        if unit == "Demo Clinic 02":      # an outbreak last quarter, to browse back to
            outbreak("Typhoid fever", n - 16, 6, 12)

        # Like many real units, most send a missed week's cases with their next report.
        carries = Random(f"{seed}-{unit}").random() < 0.75
        for name, counts in series.items():
            held = 0
            for t, c in enumerate(counts):
                if t in missing:
                    held += int(c) if carries else 0
                else:
                    rows.append((unit, name, first + t, int(c) + held))
                    held = 0
    return rows


def fill(store: Store, seed: int = 7) -> dict:
    """Fill an empty file with the demonstration and mark it as one."""
    if store.has_data():
        raise ValueError("That file already holds reports. The demonstration needs a file of its own.")
    rows = build(seed)
    summary = ingest.apply(store, rows, "made-up demonstration data")
    store.set("demo", "1")
    last = store.week_range()[1]
    review.ensure(store, last)
    for r in store.assessments(last):   # show what a recorded signal looks like
        if r["status"] == "signal" and r["disease"] == "Malaria":
            store.add_action(r["unit_id"], r["disease_id"], last, "checking",
                             "Demonstration note: called the unit, the count is correct. Asked for ages and villages.")
            break
    return summary
