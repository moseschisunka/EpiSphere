"""Simulated weekly counts with outbreaks whose dates we know.

Real outbreak records with exact start dates are rare, so a detection method is
first tested on simulated data, where the truth is known. Each series is one
health unit reporting one disease for seven years: five years of history and two
years in which the method is tested. The numbers are made up. They are built to
behave like real reports: a season, a slow drift, more bounce than chance alone
gives, some weeks with no report, late reports that arrive with the next one,
and an old outbreak in the history.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import cos, exp, pi, sin, sqrt
from random import Random
from typing import List, Optional, Tuple

HISTORY_WEEKS = 5 * 52
TEST_WEEKS = 2 * 52
SIZES = {"small": 2.0, "medium": 4.0, "large": 8.0}  # peak excess, in usual weekly spreads


@dataclass(frozen=True)
class Scenario:
    name: str
    describes: str
    base: float       # usual cases per week
    season: float     # how strongly the count follows the season (0 = not at all)
    spread: float     # how much more counts bounce than chance alone (1 = chance alone)


SCENARIOS = [
    Scenario("common", "a common seasonal disease in a district, about 120 cases a week", 120, 0.6, 4.0),
    Scenario("moderate", "a steady disease, about 20 cases a week", 20, 0.3, 2.0),
    Scenario("low", "a few cases most weeks, about 3", 3, 0.2, 1.5),
    Scenario("rare", "a case every few weeks", 0.3, 0.0, 1.2),
]


@dataclass
class Series:
    scenario: Scenario
    counts: List[Optional[int]]                 # None = no report that week
    outbreaks: List[Tuple[int, int, str]]       # (first week, last week, size) in the test years


def _poisson(rng: Random, lam: float) -> int:
    if lam <= 0:
        return 0
    if lam > 50:
        return max(0, round(rng.gauss(lam, sqrt(lam))))
    limit, k, p = exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _count(rng: Random, mean: float, spread: float) -> int:
    if spread <= 1.0001:
        return _poisson(rng, mean)
    shape = mean / (spread - 1)
    return _poisson(rng, rng.gammavariate(shape, spread - 1))


def make_series(scenario: Scenario, seed: int, missing: float = 0.08, late: float = 0.5,
                shared: Optional[List[Tuple[int, int, float]]] = None, peak: Optional[int] = None,
                scale: float = 1.0, starts: int = 0) -> Series:
    """One unit and one disease for seven years.

    missing  the share of weeks with no report
    late     of those, the share whose cases arrive added to the unit's next report
    shared   outbreaks given from outside as (first week, length, size), in place of the unit's own two.
             Used to build an outbreak spread thinly over several units of a district.
    peak     the week of the year when the season peaks. Units of one district share it; by default each unit has its own.
    scale    the unit's size compared with the pattern's usual count
    starts   the first week the unit reported; earlier weeks have no report. Used for units that are new.
    """
    rng = Random(seed)
    weeks = HISTORY_WEEKS + TEST_WEEKS
    own_peak = rng.randrange(52)
    peak = own_peak if peak is None else peak
    drift = rng.uniform(-0.08, 0.08)  # change per year
    usual = [scale * scenario.base * (1 + scenario.season * cos(2 * pi * (t - peak) / 52)) * (1 + drift) ** (t / 52) for t in range(weeks)]
    counts: List[Optional[int]] = [_count(rng, m, scenario.spread) for m in usual]

    def add_outbreak(start: int, size: float, length: Optional[int] = None) -> int:
        length = length or rng.randint(4, 8)
        for i in range(length):
            t = start + i
            sd = sqrt(scenario.spread * usual[t])
            counts[t] += _poisson(rng, max(size * sd, 2.0) * sin(pi * (i + 1) / (length + 1)))
        return start + length - 1

    first = max(52, starts)        # an old outbreak the method must not learn as normal
    add_outbreak(rng.randrange(first, HISTORY_WEEKS - 60 if first < HISTORY_WEEKS - 80 else HISTORY_WEEKS - 10), 6.0)

    outbreaks = []
    if shared is None:
        sizes = list(SIZES)
        for year in range(2):
            size = sizes[(seed + year) % len(sizes)]
            start = HISTORY_WEEKS + year * 52 + rng.randrange(4, 40)
            outbreaks.append((start, add_outbreak(start, SIZES[size]), size))
    else:
        for start, length, size in shared:
            outbreaks.append((start, add_outbreak(start, size, length), "spread thin"))

    carried = 0
    for t in range(weeks):
        if rng.random() < missing:
            if rng.random() < late:
                carried += counts[t]      # the unit sends this week's cases with its next report
            counts[t] = None
        elif carried:
            counts[t] += carried
            carried = 0
    for t in range(min(starts, weeks)):
        counts[t] = None
    return Series(scenario, counts, outbreaks)


def make_district(scenario: Scenario, seed: int, units: int = 12, share: float = 0.5, size: float = 1.0) -> List[Series]:
    """A district in which an outbreak is spread thinly: a small rise in several units at once, twice in the test years.

    No unit has an outbreak of its own, so a method that looks at one unit at a time has little to see.
    """
    rng = Random(seed * 7919 + 13)
    plan = []
    for year in range(2):
        start = HISTORY_WEEKS + year * 52 + rng.randrange(4, 40)
        plan.append((start, rng.randint(5, 8), size))
    hit = set(rng.sample(range(units), max(1, round(units * share))))
    return [make_series(scenario, seed * 100 + u, shared=plan if u in hit else []) for u in range(units)]
