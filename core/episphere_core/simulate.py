"""Simulated weekly counts with outbreaks whose dates we know.

Real outbreak records with exact start dates are rare, so a detection method is
first tested on simulated data, where the truth is known. Each series is one
health unit reporting one disease for seven years: five years of history and two
years in which the method is tested. The numbers are made up. They are built to
behave like real reports: a season, a slow drift, more bounce than chance alone
gives, some weeks with no report, and an old outbreak in the history.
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


def make_series(scenario: Scenario, seed: int, missing: float = 0.08) -> Series:
    rng = Random(seed)
    weeks = HISTORY_WEEKS + TEST_WEEKS
    peak = rng.randrange(52)
    drift = rng.uniform(-0.08, 0.08)  # change per year
    usual = [scenario.base * (1 + scenario.season * cos(2 * pi * (t - peak) / 52)) * (1 + drift) ** (t / 52) for t in range(weeks)]
    counts: List[Optional[int]] = [_count(rng, m, scenario.spread) for m in usual]

    def add_outbreak(start: int, size: float) -> int:
        length = rng.randint(4, 8)
        for i in range(length):
            t = start + i
            sd = sqrt(scenario.spread * usual[t])
            counts[t] += _poisson(rng, max(size * sd, 2.0) * sin(pi * (i + 1) / (length + 1)))
        return start + length - 1

    add_outbreak(rng.randrange(52, HISTORY_WEEKS - 60), 6.0)  # an old outbreak the method must not learn as normal

    outbreaks = []
    sizes = list(SIZES)
    for year in range(2):
        size = sizes[(seed + year) % len(sizes)]
        start = HISTORY_WEEKS + year * 52 + rng.randrange(4, 40)
        outbreaks.append((start, add_outbreak(start, SIZES[size]), size))

    for t in range(weeks):
        if rng.random() < missing:
            counts[t] = None
    return Series(scenario, counts, outbreaks)
