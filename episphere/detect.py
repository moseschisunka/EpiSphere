"""One question, answered every week.

A health unit reports how many cases of a disease it saw each week. Given those
weekly counts, does this week's count need a person to look?

The answer is worked out in steps, each of which can be explained to the
officer who has to act on it:

1. What is usual? Take the same weeks of the year in earlier years (three weeks
   either side), because most diseases have a season. Where there is less than
   about two years of reports, use the last few weeks instead.
2. Past outbreaks should not raise the bar. Weeks that were themselves far above
   the rest are given less weight.
3. How much do counts normally bounce around? Disease counts vary more than
   simple chance predicts, so the spread is measured from the unit's own history.
4. Where is the line? The count that an ordinary week would exceed only about
   once in 100 weeks. Above it is a signal. Two weeks running above a lower
   line (about once in 10 weeks) is also a signal, which catches outbreaks that
   build slowly.

Rules that protect against the commonest mistakes in surveillance:

* A missing report is never treated as zero cases. A silent unit is reported as
  silent, and its silent weeks are left out of what counts as usual.
* A report that follows silent weeks may hold their cases as well. It is judged
  against what would be usual for all of those weeks together.
* A signal is a reason to check, not a declared outbreak.

This module uses only the Python standard library, so it runs anywhere.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp, log, sqrt
from statistics import NormalDist
from typing import Dict, List, Optional, Sequence, Tuple

WEEKS_PER_YEAR = 52
METHOD_VERSION = "2026.12.2"   # change whenever the method changes, so saved answers are worked out again
Counts = Sequence[Optional[int]]
_NORMAL = NormalDist()


@dataclass(frozen=True)
class Settings:
    """Every number the method depends on, in one place."""

    years_back: int = 5            # earlier years used to learn the season
    half_window: int = 3           # weeks either side of the same week of the year
    min_seasonal_weeks: int = 10   # fewer than this and the season is not trusted
    recent_weeks: int = 8          # fallback: how many recent weeks to compare with
    recent_gap: int = 2            # fallback: skip the newest weeks, which may be part of the rise
    min_recent_weeks: int = 4
    alpha: float = 0.01            # chance that an ordinary week crosses the line
    min_cases: int = 3             # never signal on fewer cases than this
    level_span: int = 26           # weeks used to see whether the unit now reports more or less than it used to
    level_guard: int = 4           # newest weeks left out of that comparison
    level_prior: float = 20.0      # how many cases of evidence it takes to move the level
    sustained_alpha: float = 0.10  # the lower line used for two weeks running
    catch_up: bool = True          # a report after silent weeks is compared with what is usual for all those weeks
    catch_up_weeks: int = 3        # at most this many silent weeks are counted in
    clean_history: bool = True     # with catch_up, reports that followed silent weeks are left out of every baseline
    outlier_floor: float = 0.0     # tested in trial T6 and not adopted (kept for re-testing): down-weight a past week only if at least this many cases above the mean


@dataclass(frozen=True)
class Assessment:
    status: str                 # 'signal', 'expected', 'no_report' or 'too_little_history'
    observed: Optional[int]
    expected: Optional[float]   # what would be usual this week
    threshold: Optional[int]    # counts above this are unusual
    basis: Optional[str]        # 'season' or 'recent weeks'
    weeks_used: int             # how many earlier weeks the answer rests on
    rule: Optional[str]         # 'single week', 'two weeks running' or 'any case'
    reason: str                 # the answer in a sentence
    strength: Optional[float] = None   # how far beyond chance, in standard units: larger is stronger evidence
    excess: Optional[float] = None     # cases above what is usual (over both weeks, for 'two weeks running')


def _one_week_report(counts: Counts, i: int, s: Settings) -> bool:
    """Can week i's report be used to learn what one week looks like?

    With the catch-up rule on, a report that followed a silent week may hold
    that week's cases too, so it says little about a single week and is left
    out of every baseline. Without this, past catch-up reports raise what is
    usual and the spread, and the line sits too high.
    """
    return counts[i] is not None and not (s.catch_up and s.clean_history and i > 0 and counts[i - 1] is None)


def _seasonal_refs(counts: Counts, t: int, s: Settings) -> List[int]:
    refs: List[int] = []
    for year in range(1, s.years_back + 1):
        centre = t - year * WEEKS_PER_YEAR
        for i in range(centre - s.half_window, centre + s.half_window + 1):
            if 0 <= i < t and _one_week_report(counts, i, s):
                refs.append(counts[i])
    return refs


def _robust(refs: Sequence[int], floor: float = 0.0) -> Tuple[float, float, float]:
    """Mean and spread of earlier weeks, with past outbreak weeks counting for less.

    The first guess comes from the middle value and from the weeks below it,
    which an old outbreak cannot have inflated. Weeks far above that guess are
    then given less weight, and the mean and spread are worked out again.
    """
    n = len(refs)
    ordered = sorted(refs)
    middle = (ordered[(n - 1) // 2] + ordered[n // 2]) / 2
    mean = max(middle, 0.5 / n)
    below = [r for r in refs if r < middle]
    spread = max(1.0, sum((r - middle) ** 2 for r in below) / (len(below) * mean)) if below else 1.0
    weights = [1.0] * n
    for _ in range(2):
        sd = sqrt(spread * mean)
        cut = max(2.58 * sd, floor)       # with `floor`, a week fewer than `floor` cases above the mean is never treated as an outbreak
        weights = [1.0 if r - mean <= cut else (cut / (r - mean)) ** 2 for r in refs]
        total = sum(weights)
        mean = max(sum(w * r for w, r in zip(weights, refs)) / total, 0.5 / n)
        spread = max(1.0, sum(w * (r - mean) ** 2 for w, r in zip(weights, refs)) / (mean * max(total - 1.0, 1.0)))
    return mean, spread, sum(weights)


def _upper(mean: float, variance: float, alpha: float) -> int:
    """The largest count an ordinary week would reach with probability 1 - alpha."""
    if mean > 150:
        return int(mean + NormalDist().inv_cdf(1 - alpha) * sqrt(variance))
    target = 1 - alpha
    x = 0
    if variance <= mean * 1.0001:  # no extra spread: Poisson
        p = exp(-mean)
        cdf = p
        while cdf < target and x < 100000:
            x += 1
            p *= mean / x
            cdf += p
        return x
    k = mean * mean / (variance - mean)  # extra spread: negative binomial
    q = k / (k + mean)
    p = exp(k * log(q))
    cdf = p
    while cdf < target and x < 100000:
        p *= (x + k) / (x + 1) * (1 - q)
        x += 1
        cdf += p
    return x


def _tail(y: int, mean: float, variance: float, mid: bool = False) -> float:
    """The chance that an ordinary week has `y` cases or more. With `mid`, half of the chance of exactly `y` is left out."""
    if y <= 0:
        p0 = exp(-mean) if variance <= mean * 1.0001 else exp((mean * mean / (variance - mean)) * log((mean * mean / (variance - mean)) / (mean * mean / (variance - mean) + mean)))
        return 1.0 - 0.5 * p0 if mid else 1.0
    if mean > 150:
        z = (y - (0.0 if mid else 0.5) - mean) / sqrt(variance)
        return 1.0 - _NORMAL.cdf(z)
    if variance <= mean * 1.0001:        # no extra spread: Poisson
        p = exp(-mean)
        below = 0.0
        for x in range(y):
            below += p
            p *= mean / (x + 1)
    else:                                # extra spread: negative binomial
        k = mean * mean / (variance - mean)
        q = k / (k + mean)
        p = exp(k * log(q))
        below = 0.0
        for x in range(y):
            below += p
            p *= (x + k) / (x + 1) * (1 - q)
    upper = max(1.0 - below, 0.0)
    return max(upper - 0.5 * p, 0.0) if mid else upper


def _z(p: float) -> float:
    """A chance turned into standard units, so that evidence from different weeks can be added up."""
    return -_NORMAL.inv_cdf(min(max(p, 1e-15), 1 - 1e-15))


@dataclass(frozen=True)
class _Base:
    mean: float
    variance: float
    basis: str
    used: int
    held: int      # how many weeks of cases this report may hold: 1, or more after silent weeks


class _Work:
    """One unit and disease, with everything already worked out kept, so that looking at many weeks is quick."""

    def __init__(self, counts: Counts, s: Settings, district=None):
        self.c, self.s = counts, s
        self.district = district      # what is usual going by the district's other units, for a unit with too little history of its own
        self._season: Dict[int, Optional[Tuple[float, float, float, int]]] = {}
        self._base: Dict[int, Optional[_Base]] = {}

    def season(self, t: int) -> Optional[Tuple[float, float, float, int]]:
        if t not in self._season:
            refs = _seasonal_refs(self.c, t, self.s)
            self._season[t] = (*_robust(refs, self.s.outlier_floor), len(refs)) if len(refs) >= self.s.min_seasonal_weeks else None
        return self._season[t]

    def level(self, t: int) -> float:
        """Does this unit now report more or less than its own past would suggest?

        Populations grow and reporting improves, so the season learned from earlier
        years is scaled by how the last half-year compared with it. The newest weeks
        are left out so that a rise in progress does not raise its own bar.
        """
        s = self.s
        seen = usual = 0.0
        weeks = 0
        for i in range(t - s.level_guard - s.level_span, t - s.level_guard):
            if i < 0 or not _one_week_report(self.c, i, s):
                continue
            found = self.season(i)
            if found is None:
                continue
            seen += self.c[i]
            usual += found[0]
            weeks += 1
        if weeks < 13:
            return 1.0
        return min(2.0, max(0.5, (seen + s.level_prior) / (usual + s.level_prior)))

    def one_week(self, t: int) -> Optional[Tuple[float, float, str, int]]:
        """What is usual for week t alone: (mean, variance, basis, weeks used)."""
        s = self.s
        found = self.season(t)
        if found is not None:
            mean, spread, n, used = found
            mean *= self.level(t)
            basis = "season"
        elif self.district is not None and self.district(t) is not None:
            return self.district(t)
        else:
            recent = [self.c[i] for i in range(max(0, t - s.recent_gap - s.recent_weeks), max(0, t - s.recent_gap)) if _one_week_report(self.c, i, s)]
            if len(recent) < s.min_recent_weeks:
                return None
            mean, spread, n = _robust(recent, s.outlier_floor)
            used, basis = len(recent), "recent weeks"
        return mean, spread * mean * (1 + 1 / n), basis, used

    def base(self, t: int) -> Optional[_Base]:
        if t not in self._base:
            one = self.one_week(t)
            if one is None:
                self._base[t] = None
            else:
                mean, variance, basis, used = one
                held = 1
                if self.s.catch_up:     # silent weeks just before this report: it may hold their cases too
                    i = t - 1
                    while i >= 0 and self.c[i] is None and held <= self.s.catch_up_weeks:
                        gone = self.one_week(i)
                        if gone is None:
                            break
                        mean, variance, held = mean + gone[0], variance + gone[1], held + 1
                        i -= 1
                    if i < 0:           # nothing was ever reported before the silence: not a catch-up
                        mean, variance, held = one[0], one[1], 1
                self._base[t] = _Base(mean, variance, basis, used, held)
        return self._base[t]

    def line(self, t: int, alpha: float) -> Optional[int]:
        b = self.base(t)
        return None if b is None else _upper(b.mean, b.variance, alpha)

    def week_z(self, t: int, mid: bool = False) -> Optional[float]:
        """How unusual week t is on its own, in standard units. None where it cannot be judged."""
        y, b = self.c[t], self.base(t)
        if y is None or b is None:
            return None
        return _z(_tail(y, b.mean, b.variance, mid))


def _limits(counts: Counts, t: int, s: Settings, district=None):
    """(expected, single-week line, basis, weeks used, weeks held) or None. Kept for the chart, which draws the line week by week.
    Weeks held is 1, or more for a report that followed silent weeks and is judged against all of those weeks together."""
    b = _Work(counts, s, district).base(t)
    return None if b is None else (b.mean, _upper(b.mean, b.variance, s.alpha), b.basis, b.used, b.held)


def _fmt(x: float) -> str:
    return f"{x:.0f}" if x >= 10 else f"{x:.1f}".replace(".0", "")


def _usual(x: float) -> str:
    """What is usual, said the way a person would say it."""
    if x < 0.05:
        return "Almost none would be usual"
    if x < 0.95:
        return "Less than one case would be usual"
    return f"About {_fmt(x)} would be usual"


_Z_SINGLE, _Z_TWO = -_NORMAL.inv_cdf(Settings().alpha), -_NORMAL.inv_cdf(Settings().sustained_alpha)


def how_rare(strength: Optional[float]) -> str:
    """Strength of evidence in words an officer can weigh."""
    if strength is None:
        return ""
    if strength >= 3.7:
        return "Very strong"
    if strength >= 3.0:
        return "Strong"
    return "Moderate"


def _assess(work: _Work, t: int, any_case: bool) -> Assessment:
    s, counts = work.s, work.c
    y = counts[t]

    if y is None:
        before = counts[max(0, t - 12): t]
        usually = len(before) >= 8 and sum(c is not None for c in before) >= 0.8 * len(before)
        return Assessment("no_report", None, None, None, None, 0, None,
                          "No report received this week. That is not the same as zero cases."
                          + (" This unit usually reports, so its silence is worth a call." if usually else ""))

    if any_case:
        if y >= 1:
            return Assessment("signal", y, None, 0, None, 0, "any case",
                              f"{y} {'case' if y == 1 else 'cases'} reported. For this disease every case must be checked at once.",
                              strength=4.0, excess=float(y))
        return Assessment("expected", 0, None, 0, None, 0, None, "No cases reported.")

    b = work.base(t)
    if b is None:
        return Assessment("too_little_history", y, None, None, None, 0, None,
                          f"{y} {'case' if y == 1 else 'cases'} reported, but there are too few earlier reports to say what is usual here.")
    line = _upper(b.mean, b.variance, s.alpha)
    usual = {"season": "for this week of the year", "district season": "for this week of the year, going by the season in the district's other units"}.get(b.basis, "going by recent weeks")
    if b.held > 1:
        gone = b.held - 1
        usual = f"for these {b.held} weeks together, because the {'week' if gone == 1 else f'{gone} weeks'} before had no report and this count may include {'its' if gone == 1 else 'their'} cases"
    z = work.week_z(t)

    if y >= s.min_cases and y > line:
        return Assessment("signal", y, b.mean, line, b.basis, b.used, "single week",
                          f"{y} cases reported. {_usual(b.mean)} {usual}, and more than {line} is rare.",
                          strength=z, excess=y - b.mean)

    lower = _upper(b.mean, b.variance, s.sustained_alpha)
    prev, before = (counts[t - 1], work.base(t - 1)) if t >= 1 else (None, None)
    if (y >= s.min_cases and y > lower and b.held == 1 and prev is not None and before is not None
            and prev >= s.min_cases and prev > _upper(before.mean, before.variance, s.sustained_alpha)):
        return Assessment("signal", y, b.mean, line, b.basis, b.used, "two weeks running",
                          f"{y} cases this week after {prev} last week. {_usual(b.mean)} {usual}. "
                          f"Neither week alone is rare, but two high weeks running are.",
                          strength=min(z, work.week_z(t - 1)) * _Z_SINGLE / _Z_TWO, excess=y + prev - b.mean - before.mean)

    return Assessment("expected", y, b.mean, line, b.basis, b.used, None,
                      f"{y} {'case' if y == 1 else 'cases'} reported, within the usual range {usual} (up to {line}).")


def scores(counts: Counts, start: int = 0, settings: Settings = Settings(), district=None) -> List[float]:
    """For testing the method: each week's evidence, on one scale, with every other rule applied.

    A week is a signal when its evidence reaches the single-week line, which is the
    same as either rule firing. Weeks that cannot be a signal are -inf.
    """
    work, s, out = _Work(counts, settings, district), settings, []
    z_single, z_two = -_NORMAL.inv_cdf(s.alpha), -_NORMAL.inv_cdf(s.sustained_alpha)
    for t in range(start, len(counts)):
        y, b = counts[t], work.base(t)
        if y is None or b is None or y < s.min_cases:
            out.append(float("-inf"))
            continue
        z, two = work.week_z(t), float("-inf")
        if t >= 1 and b.held == 1 and counts[t - 1] is not None and counts[t - 1] >= s.min_cases and work.base(t - 1) is not None:
            two = min(z, work.week_z(t - 1)) * z_single / z_two
        out.append(max(z, two))
    return out


def assess(counts: Counts, week: Optional[int] = None, settings: Settings = Settings(), any_case: bool = False, district=None) -> Assessment:
    """Assess one week of a unit's weekly counts for one disease.

    counts    Weekly counts, oldest first. Use None for a week with no report.
    week      Position of the week to assess. Defaults to the newest.
    any_case  True for diseases where a single case must be reported at once
              (for example cholera or a viral haemorrhagic fever).
    district  for a unit with too little history: what is usual going by the district's other units (see district.py)
    """
    t = len(counts) - 1 if week is None else week
    if t < 0 or t >= len(counts):
        raise IndexError("week is outside the counts given")
    return _assess(_Work(counts, settings, district), t, any_case)


def scan(counts: Counts, start: int = 0, settings: Settings = Settings(), any_case: bool = False, district=None) -> List[Assessment]:
    """Assess every week from `start` to the newest, each using only earlier weeks."""
    work = _Work(counts, settings, district)
    return [_assess(work, t, any_case) for t in range(start, len(counts))]
