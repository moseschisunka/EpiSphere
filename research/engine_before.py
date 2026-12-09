"""One question, answered every week.

A health unit reports how many cases of a disease it saw each week. Given those
weekly counts, does this week's count need a person to look?

The answer is worked out in four steps, each of which can be explained to the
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
   line is also a signal, which catches outbreaks that build slowly.

Two rules protect against the commonest mistakes in surveillance:

* A missing report is never treated as zero cases. A silent unit is reported as
  silent, and its silent weeks are left out of what counts as usual.
* A signal is a reason to check, not a declared outbreak.

This module uses only the Python standard library, so it runs anywhere.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp, log, sqrt
from statistics import NormalDist
from typing import List, Optional, Sequence, Tuple

WEEKS_PER_YEAR = 52
Counts = Sequence[Optional[int]]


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
    sustained_alpha: float = 0.10  # the lower line used for two weeks running
    min_cases: int = 3             # never signal on fewer cases than this
    level_span: int = 26           # weeks used to see whether the unit now reports more or less than it used to
    level_guard: int = 4           # newest weeks left out of that comparison
    level_prior: float = 20.0      # how many cases of evidence it takes to move the level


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


def _seasonal_refs(counts: Counts, t: int, s: Settings) -> List[int]:
    refs: List[int] = []
    for year in range(1, s.years_back + 1):
        centre = t - year * WEEKS_PER_YEAR
        for i in range(centre - s.half_window, centre + s.half_window + 1):
            if 0 <= i < t and counts[i] is not None:
                refs.append(counts[i])
    return refs


def _robust(refs: Sequence[int]) -> Tuple[float, float, float]:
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
        weights = [1.0 if r - mean <= 2.58 * sd else (2.58 * sd / (r - mean)) ** 2 for r in refs]
        total = sum(weights)
        mean = max(sum(w * r for w, r in zip(weights, refs)) / total, 0.5 / n)
        spread = max(1.0, sum(w * (r - mean) ** 2 for w, r in zip(weights, refs)) / (mean * max(total - 1.0, 1.0)))
    return mean, spread, sum(weights)


def _level(counts: Counts, t: int, s: Settings) -> float:
    """Does this unit now report more or less than its own past would suggest?

    Populations grow and reporting improves, so the season learned from earlier
    years is scaled by how the last half-year compared with it. The newest weeks
    are left out so that a rise in progress does not raise its own bar.
    """
    seen = usual = 0.0
    weeks = 0
    for i in range(t - s.level_guard - s.level_span, t - s.level_guard):
        if i < 0 or counts[i] is None:
            continue
        refs = _seasonal_refs(counts, i, s)
        if len(refs) < s.min_seasonal_weeks:
            continue
        seen += counts[i]
        usual += _robust(refs)[0]
        weeks += 1
    if weeks < 13:
        return 1.0
    return min(2.0, max(0.5, (seen + s.level_prior) / (usual + s.level_prior)))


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


def _limits(counts: Counts, t: int, s: Settings):
    """(expected, single-week line, two-week line, basis, weeks used) or None."""
    refs = _seasonal_refs(counts, t, s)
    if len(refs) >= s.min_seasonal_weeks:
        mean, spread, n = _robust(refs)
        mean *= _level(counts, t, s)
        basis = "season"
    else:
        recent = [c for c in counts[max(0, t - s.recent_gap - s.recent_weeks): max(0, t - s.recent_gap)] if c is not None]
        if len(recent) < s.min_recent_weeks:
            return None
        mean, spread, n = _robust(recent)
        refs = recent
        basis = "recent weeks"
    variance = spread * mean * (1 + 1 / n)
    return mean, _upper(mean, variance, s.alpha), _upper(mean, variance, s.sustained_alpha), basis, len(refs)


def _fmt(x: float) -> str:
    return f"{x:.0f}" if x >= 10 else f"{x:.1f}".replace(".0", "")


def _usual(x: float) -> str:
    """What is usual, said the way a person would say it."""
    if x < 0.05:
        return "Almost none would be usual"
    if x < 0.95:
        return "Less than one case would be usual"
    return f"About {_fmt(x)} would be usual"


def assess(counts: Counts, week: Optional[int] = None, settings: Settings = Settings(), any_case: bool = False) -> Assessment:
    """Assess one week of a unit's weekly counts for one disease.

    counts    Weekly counts, oldest first. Use None for a week with no report.
    week      Position of the week to assess. Defaults to the newest.
    any_case  True for diseases where a single case must be reported at once
              (for example cholera or a viral haemorrhagic fever).
    """
    s = settings
    t = len(counts) - 1 if week is None else week
    if t < 0 or t >= len(counts):
        raise IndexError("week is outside the counts given")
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
                              f"{y} {'case' if y == 1 else 'cases'} reported. For this disease every case must be checked at once.")
        return Assessment("expected", 0, None, 0, None, 0, None, "No cases reported.")

    limits = _limits(counts, t, s)
    if limits is None:
        return Assessment("too_little_history", y, None, None, None, 0, None,
                          f"{y} {'case' if y == 1 else 'cases'} reported, but there are too few earlier reports to say what is usual here.")
    expected, line, lower_line, basis, used = limits
    usual = "for this week of the year" if basis == "season" else "going by recent weeks"

    if y >= s.min_cases and y > line:
        return Assessment("signal", y, expected, line, basis, used, "single week",
                          f"{y} cases reported. {_usual(expected)} {usual}, and more than {line} is rare.")

    if y >= s.min_cases and y > lower_line and t >= 1 and counts[t - 1] is not None:
        prev = _limits(counts, t - 1, s)
        if prev is not None and counts[t - 1] >= s.min_cases and counts[t - 1] > prev[2]:
            return Assessment("signal", y, expected, line, basis, used, "two weeks running",
                              f"{y} cases this week after {counts[t - 1]} last week. {_usual(expected)} {usual}. "
                              f"Neither week alone is rare, but two high weeks running are.")

    return Assessment("expected", y, expected, line, basis, used, None,
                      f"{y} {'case' if y == 1 else 'cases'} reported, within the usual range {usual} (up to {line}).")


def scan(counts: Counts, start: int = 0, settings: Settings = Settings(), any_case: bool = False) -> List[Assessment]:
    """Assess every week from `start` to the newest, each using only earlier weeks."""
    return [assess(counts, t, settings, any_case) for t in range(start, len(counts))]
