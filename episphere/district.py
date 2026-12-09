"""What is usual for a unit that is new, going by the district's other units.

A unit that has reported for less than about two years has no earlier years of
its own to say what is usual at this time of year. EpiSphere would fall back to
the unit's last few weeks, and so could not tell a season from an outbreak.

The district's other units usually can. Units in one district share a climate
and so, for most diseases, a season. This module learns the shape of that
season from the units that have years of reports, and the size of the new unit
from its own recent weeks:

    usual this week  =  the new unit's level  x  the district's season this week

  * The district's season for a week is the middle (median) of the established
    units' own seasonal baselines for that week, each divided by that unit's
    average over the year before. The median is used so that one unit with an
    outbreak, or an odd season, does not pull the shape.
  * The new unit's level is a robust mean of its last 26 reported weeks (leaving
    out the newest two, which may be part of a rise), each first divided by the
    district's season for that week.
  * How much the new unit's counts bounce is measured from those same weeks.

Assumption, which the checks screen tests on real data: the units of a district
share the timing of the season. Where they do not, this model is no better
than the unit's own recent weeks.

In statistical terms this is a multiplicative model with a shared seasonal
component and a unit-specific level: a simple "global" model, fitted across a
group of series instead of to each series alone. Only the standard library is
used, so it runs everywhere EpiSphere does.
"""
from __future__ import annotations

from statistics import median
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .detect import Counts, Settings, _robust, _Work, _one_week_report

MIN_UNITS = 3        # the season is learned only from at least this many established units
LEVEL_WEEKS = 26     # weeks of the new unit's own reports used for its level
GUARD = 2            # newest weeks left out of the level, which may be part of a rise
MIN_LEVEL_WEEKS = 8  # the new unit needs at least this many reported weeks


class District:
    """All units of one disease in one district. Weeks are counted the same way for every unit."""

    def __init__(self, series: Dict[object, Tuple[int, Counts]], settings: Settings = Settings()):
        """series: for each unit, (the absolute week of its first count, its counts)."""
        self.s = settings
        self.series = series
        self.works = {u: _Work(c, settings) for u, (_, c) in series.items()}
        self._shape: Dict[int, Optional[float]] = {}
        self._yearly: Dict[Tuple[object, int], Optional[float]] = {}

    def _own(self, u, week: int) -> Optional[float]:
        """Unit u's own seasonal baseline for an absolute week, or None where it has too little history."""
        start, counts = self.series[u]
        t = week - start
        if t < 0 or t >= len(counts):
            return None
        found = self.works[u].season(t)
        return None if found is None else found[0]

    def _year_average(self, u, week: int) -> Optional[float]:
        key = (u, week)
        if key not in self._yearly:
            values = [v for v in (self._own(u, w) for w in range(week - 52, week)) if v is not None]
            self._yearly[key] = sum(values) / len(values) if len(values) >= 40 else None
        return self._yearly[key]

    def shape(self, week: int) -> Optional[float]:
        """The district's season for an absolute week, as a multiple of the year's average. None if too few units know it."""
        if week not in self._shape:
            ratios = []
            for u in self.series:
                own, year = self._own(u, week), self._year_average(u, week)
                if own is not None and year:
                    ratios.append(own / year)
            self._shape[week] = median(ratios) if len(ratios) >= MIN_UNITS else None
        return self._shape[week]

    def usual(self, u, t: int) -> Optional[Tuple[float, float, str, int]]:
        """For unit u at its own week t: (mean, variance, basis, weeks used), or None."""
        start, counts = self.series[u]
        week = start + t
        here = self.shape(week)
        if here is None:
            return None
        scaled, used = [], []
        for i in range(max(0, t - GUARD - LEVEL_WEEKS), max(0, t - GUARD)):
            g = self.shape(start + i)
            if _one_week_report(counts, i, self.s) and g:
                scaled.append(counts[i] / g)
                used.append((counts[i], g))
        if len(scaled) < MIN_LEVEL_WEEKS:
            return None
        level, _, n = _robust(scaled)
        pearson = [(y - level * g) ** 2 / max(level * g, 1e-9) for y, g in used]
        spread = max(1.0, sorted(pearson)[int(0.9 * (len(pearson) - 1))] / 2.706)   # from the 90th centile, so that an old outbreak does not inflate it
        mean = level * here
        return mean, spread * mean * (1 + 1 / n), "district season", len(scaled)

    def provider(self, u) -> Callable[[int], Optional[Tuple[float, float, str, int]]]:
        cache: Dict[int, Optional[Tuple[float, float, str, int]]] = {}

        def usual(t: int):
            if t not in cache:
                cache[t] = self.usual(u, t)
            return cache[t]
        return usual


def district_baselines(all_counts: Sequence[Counts], start: int = 0, settings: Settings = Settings()) -> List[Callable]:
    """For units whose counts all begin in the same week: one provider for each, to hand to assess() or scores()."""
    d = District({u: (0, c) for u, c in enumerate(all_counts)}, settings)
    return [d.provider(u) for u in range(len(all_counts))]
