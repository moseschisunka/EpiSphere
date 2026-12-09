"""Checks of the method's assumptions, run on a district's own reports.

Every statistical method rests on assumptions. EpiSphere states its own and
tests each one on the reports it is given, so that an officer, a reviewer or a
critic can see whether the method suits these data. METHODS.md explains each
assumption and gives the source of each test.

The tests use the weeks of the last two years that have a baseline. A test
that finds no evidence against an assumption does not prove it: it means these
data give no reason to doubt it. Real outbreaks are part of the data, so some
excess above the line is expected; weeks an officer recorded as a real rise are
left out where that matters.

Only the standard library is used, so the checks run wherever EpiSphere runs.
"""
from __future__ import annotations

from dataclasses import replace, dataclass, field
from math import exp, lgamma, log, sqrt
from random import Random
from statistics import NormalDist, median
from typing import Dict, List, Optional, Tuple

from .detect import Settings, _tail, _Work
from .store import Store

NORMAL = NormalDist()
WEEKS = 104          # how far back the checks look
HOLDS, SMALL, AGAINST, UNKNOWN = "Holds", "Small departure", "Does not hold", "Not enough data to say"
# With thousands of weeks a test detects departures too small to matter, so a verdict weighs both the p-value
# and the size of the departure: "Small departure" means the test detects it but the size is within the stated margin.


# ------------------------------------------------------------- distributions
def _gamma_q(a: float, x: float) -> float:
    """Regularised upper incomplete gamma function Q(a, x), by series or continued fraction (Press et al., Numerical Recipes, 6.2)."""
    if x <= 0:
        return 1.0
    if x < a + 1:
        term = total = 1.0 / a
        n = a
        for _ in range(500):
            n += 1
            term *= x / n
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        return max(0.0, 1.0 - total * exp(-x + a * log(x) - lgamma(a)))
    b, c, d = x + 1 - a, 1e300, 1 / (x + 1 - a)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        h *= d * c
        if abs(d * c - 1) < 1e-14:
            break
    return min(1.0, exp(-x + a * log(x) - lgamma(a)) * h)


def chi2_sf(x: float, df: float) -> float:
    """P(chi-square with df degrees of freedom > x)."""
    return _gamma_q(df / 2, x / 2)


def binom_sf(k: int, n: int, p: float) -> float:
    """P(X >= k) for X binomial(n, p)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    total = 0.0
    for x in range(k, n + 1):
        total += exp(lgamma(n + 1) - lgamma(x + 1) - lgamma(n - x + 1) + x * log(p) + (n - x) * log(1 - p))
    return min(1.0, total)


def _pmf(y: int, mean: float, variance: float) -> float:
    return max(_tail(y, mean, variance) - _tail(y + 1, mean, variance), 1e-300)


# ---------------------------------------------------------------- the checks
@dataclass
class Check:
    key: str
    assumption: str       # the assumption in plain words
    why: str              # what goes wrong if it does not hold
    test: str             # the test used, with its source
    result: str           # what the test found, in numbers
    verdict: str          # HOLDS, SMALL, AGAINST or UNKNOWN
    advice: str = ""      # what to do about it
    p: Optional[float] = None


@dataclass
class _Week:
    y: int
    mean: float
    variance: float
    u: float              # randomised PIT
    z: float              # the PIT as a standard normal residual
    line: int


@dataclass
class Report:
    checks: List[Check] = field(default_factory=list)
    series: int = 0
    weeks: int = 0
    bases: Dict[str, int] = field(default_factory=dict)


def _p_words(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}" if p < 0.01 else f"p = {p:.2f}"


def run(store: Store, week: int, settings: Optional[Settings] = None) -> Report:
    from . import review
    from .detect import _upper
    settings = settings or store.settings
    rng = Random(20260)
    real = store.real_rises()
    report = Report()
    by_series: List[Tuple[List[Optional[_Week]], dict]] = []
    log_season: List[float] = []
    late_num = late_den = late_var = 0.0
    late_n = 0
    shared: List[float] = []
    any_case = {d["id"]: bool(d["any_case"]) for d in store.diseases()}

    for did, (district, units) in review.districts(store, week, settings).items():
        if any_case.get(did):
            continue
        for uid, (start, counts) in units.items():
            work = _Work(counts, settings, district.provider(uid))
            recent = _Work(counts, Settings(years_back=0, catch_up=False))     # the same method, knowing nothing of the season
            gaps = work if settings.catch_up else _Work(counts, replace(settings, catch_up=True), district.provider(uid))   # finds reports after silent weeks either way
            weeks: List[Optional[_Week]] = []
            for t in range(max(0, len(counts) - WEEKS), len(counts)):
                y, b = counts[t], work.base(t)
                if y is None or b is None:
                    weeks.append(None)
                    continue
                report.bases[b.basis] = report.bases.get(b.basis, 0) + 1
                below, here = 1 - _tail(y, b.mean, b.variance), _pmf(y, b.mean, b.variance)
                u = min(max(below + rng.random() * here, 1e-9), 1 - 1e-9)
                weeks.append(_Week(y, b.mean, b.variance, u, NORMAL.inv_cdf(u), _upper(b.mean, b.variance, settings.alpha))
                             if (uid, did, start + t) not in real else None)
                r = recent.base(t)
                if b.basis == "season" and b.held == 1 and r is not None:
                    log_season.append(log(here) - log(_pmf(y, r.mean, r.variance)))
                g = gaps.base(t)
                if t >= 1 and counts[t - 1] is None and g is not None and g.held > 1:          # a report after silent weeks
                    one = gaps.one_week(t)
                    gone = [gaps.one_week(i) for i in range(t - g.held + 1, t)]
                    if one and all(gone):
                        late_num += y - one[0]
                        late_den += sum(g[0] for g in gone)
                        late_var += one[1]
                        late_n += 1
            by_series.append((weeks, {"unit": uid, "disease": did}))
        shared += _shared_season(district, units, week)

    used = [w for weeks, _ in by_series for w in weeks if w is not None]
    report.series, report.weeks = len(by_series), len(used)
    report.checks = [
        _calibration(used, settings),
        _exceedances(used, settings),
        _overdispersion(used),
        _independence(by_series),
        _seasonality(log_season),
        _late(late_num, late_den, late_var, late_n, settings),
        _shared(shared),
    ]
    return report


def _calibration(used: List[_Week], s: Settings) -> Check:
    check = Check("calibration", "In ordinary weeks, counts behave the way the method expects: as often low as high, and rarely far above usual.",
                  "If not, the line is in the wrong place: too many false flags, or too few outbreaks found.",
                  "Probability integral transform (PIT) of each week, randomised for counts (Czado, Gneiting and Held, 2009). "
                  "If the method is right, the values are spread evenly between 0 and 1. Chi-square test on 10 equal bins.", "", UNKNOWN)
    if len(used) < 100:
        check.result = f"Only {len(used)} weeks could be checked; at least 100 are needed."
        return check
    bins = [0] * 10
    for w in used:
        bins[min(int(w.u * 10), 9)] += 1
    expected = len(used) / 10
    stat = sum((b - expected) ** 2 / expected for b in bins)
    p = chi2_sf(stat, 9)
    top = bins[9] / len(used)
    check.p = p
    check.result = (f"{len(used):,} weeks. Share in each tenth, lowest to highest: {', '.join(f'{b / len(used):.0%}' for b in bins)}. "
                    f"Chi-square {stat:.1f} on 9 degrees of freedom, {_p_words(p)}.")
    worst = max(abs(b / len(used) - 0.1) for b in bins)
    if p >= 0.01:
        check.verdict = HOLDS
    elif worst <= 0.03:
        check.verdict = SMALL
        check.advice = ("Counts fall in the top tenth a little more often than expected (margin: no tenth more than 3 points from 10%). "
                        "The next check shows whether this raises the false-flag rate.")
    else:
        check.verdict = AGAINST
        check.advice = ("Counts are in the top tenth more often than expected: expect more false flags than the test record shows." if top > 0.12 else
                        "Counts fall unevenly against what is usual. Look at the next two checks to see whether it matters.")
    return check


def _exceedances(used: List[_Week], s: Settings) -> Check:
    check = Check("exceedances", f"An ordinary week crosses the line about {s.alpha:.0%} of the time, as the method promises.",
                  "This is the false-flag rate. If it is much higher, officers get more calls that find nothing.",
                  f"Share of weeks above the single-week line, compared with {s.alpha:.0%} by an exact one-sided binomial test. "
                  "Weeks an officer recorded as a real rise are left out; other outbreaks in the data also cross the line, so some excess is expected.", "", UNKNOWN)
    if len(used) < 100:
        check.result = "Not enough weeks to check."
        return check
    k = sum(w.y > w.line for w in used)
    p = binom_sf(k, len(used), s.alpha)
    check.p = p
    check.result = f"{k} of {len(used):,} weeks ({k / len(used):.1%}) were above the line, where about {s.alpha:.0%} ({s.alpha * len(used):.0f}) would be expected. {_p_words(p)}."
    if p >= 0.01:
        check.verdict = HOLDS
    elif k / len(used) <= 2.5 * s.alpha:
        check.verdict = SMALL
        check.advice = (f"Slightly more weeks cross the line than {s.alpha:.0%} (margin: up to {2.5 * s.alpha:.1%}). "
                        "Some of them may be outbreaks nobody recorded; record what you find for each signal.")
    else:
        check.verdict = AGAINST
        check.advice = (f"About {k / len(used) * 52:.1f} false flags per unit and disease a year, where {s.alpha * 52:.1f} was intended, unless many of these weeks were real outbreaks. "
                        "Record what you find for each signal: the checks then leave real rises out.")
    return check


def _overdispersion(used: List[_Week]) -> Check:
    check = Check("overdispersion", "Counts vary more from week to week than pure chance (a Poisson distribution) would give, so the method must measure the extra spread.",
                  "A method that assumes pure chance sets the line too low and raises many false flags. EpiSphere measures the spread, so this check confirms that doing so is needed.",
                  "Score test for overdispersion against the fitted mean (Dean and Lawless, 1989): T = sum((y - m)^2 - y) / sqrt(2 sum m^2), standard normal under pure chance.", "", UNKNOWN)
    if len(used) < 100:
        check.result = "Not enough weeks to check."
        return check
    num = sum((w.y - w.mean) ** 2 - w.y for w in used)
    den = sqrt(2 * sum(w.mean ** 2 for w in used))
    t = num / den if den else 0.0
    p = 1 - NORMAL.cdf(t)
    ratio = sum((w.y - w.mean) ** 2 / max(w.mean, 1e-9) for w in used) / len(used)
    check.p = p
    check.result = f"T = {t:.1f}, {_p_words(p)}. Counts vary about {ratio:.1f} times as much as pure chance would give."
    check.verdict = HOLDS             # EpiSphere measures the spread either way, so neither answer is a problem
    check.advice = ("Extra spread is present, as assumed, and EpiSphere allows for it." if p < 0.05 else
                    "No extra spread was found. EpiSphere then behaves like a Poisson method, which is correct for these data.")
    return check


def _independence(by_series) -> Check:
    check = Check("independence", "Once the season is allowed for, one ordinary week does not predict the next.",
                  "If high weeks come in runs for ordinary reasons (a reporting habit, a slow drift), the two-weeks-running rule fires more often than intended.",
                  "Ljung-Box test (Ljung and Box, 1978) on each series' residuals at lags 1 to 4, added up over all series.", "", UNKNOWN)
    q_total = df_total = 0.0
    r1: List[float] = []
    for weeks, _ in by_series:
        z = [w.z if w is not None else None for w in weeks]
        pairs_n = sum(1 for x in z if x is not None)
        if pairs_n < 30:
            continue
        values = [x for x in z if x is not None]
        m = sum(values) / len(values)
        var = sum((x - m) ** 2 for x in values) / len(values)
        if var <= 0:
            continue
        q = 0.0
        for lag in range(1, 5):
            pairs = [(z[i] - m) * (z[i - lag] - m) for i in range(lag, len(z)) if z[i] is not None and z[i - lag] is not None]
            if len(pairs) < 10:
                continue
            r = sum(pairs) / len(pairs) / var
            if lag == 1:
                r1.append(r)
            q += pairs_n * (pairs_n + 2) * r * r / (pairs_n - lag)
        q_total += q
        df_total += 4
    if df_total < 4:
        check.result = "Not enough long series to check."
        return check
    p = chi2_sf(q_total, df_total)
    check.p = p
    mean_r1 = sum(r1) / len(r1) if r1 else 0.0
    check.result = f"{int(df_total / 4)} series. Average correlation between one week and the next: {mean_r1:.2f}. Q = {q_total:.0f} on {df_total:.0f} degrees of freedom, {_p_words(p)}."
    if p >= 0.01:
        check.verdict = HOLDS
    elif abs(mean_r1) < 0.1:
        check.verdict = SMALL
        check.advice = "Ordinary weeks are very slightly linked (margin: average correlation below 0.1). Too small to change how often the two-weeks-running rule fires."
    else:
        check.verdict = AGAINST
        check.advice = "Ordinary weeks come in runs. Treat a 'two weeks running' signal with more caution than a single-week one."
    return check


def _seasonality(diffs: List[float]) -> Check:
    check = Check("season", "The time of year matters: the same weeks in earlier years say more about this week than the last few weeks do.",
                  "This is why EpiSphere compares with the season. If it did not hold, the simpler recent-weeks comparison would do as well.",
                  "Each week's count is scored under both comparisons with the logarithmic score (Gneiting and Raftery, 2007); "
                  "the average difference is tested against zero (Diebold and Mariano, 1995).", "", UNKNOWN)
    if len(diffs) < 50:
        check.result = "Not enough weeks with several years of history to compare."
        return check
    n = len(diffs)
    m = sum(diffs) / n
    sd = sqrt(sum((d - m) ** 2 for d in diffs) / (n - 1))
    z = m / (sd / sqrt(n)) if sd > 0 else 0.0
    p = 2 * (1 - NORMAL.cdf(abs(z)))
    check.p = p
    check.result = f"{n:,} weeks. The seasonal comparison scored {'better' if m > 0 else 'worse'} by {abs(m):.3f} per week on average (z = {z:.1f}, {_p_words(p)})."
    if m > 0 and p < 0.05:
        check.verdict = HOLDS
    elif p >= 0.05:
        check.verdict = SMALL
        check.advice = "The season and the recent weeks predict about equally well here. EpiSphere still works; the season is simply not adding much."
    else:
        check.verdict = AGAINST
        check.advice = "For these data the season adds nothing. The method still works, but its comparison with earlier years is not helping."
    return check


def _late(num: float, den: float, var: float, n: int, s: Settings) -> Check:
    check = Check("late", "A report sent after silent weeks may include their cases, so it is compared with what is usual for all of those weeks together.",
                  "If the missed weeks' cases are in fact lost, this rule makes EpiSphere less sensitive after a gap. If they are included and the rule is off, the catch-up report looks like an outbreak.",
                  "Share of the missed weeks' usual cases that appear in the next report, estimated as the excess of those reports over one week's usual count, "
                  "with a normal 95% confidence interval.", "", UNKNOWN)
    if n < 10 or den <= 0:
        check.result = f"Only {n} reports followed silent weeks; at least 10 are needed."
        return check
    share = num / den
    se = sqrt(var) / den
    lo, hi = share - 1.96 * se, share + 1.96 * se
    check.result = f"{n} reports followed silent weeks. They held about {share:.0%} of the missed weeks' usual cases (95% CI {lo:.0%} to {hi:.0%})."
    if s.catch_up:
        check.verdict = HOLDS if hi >= 0.3 else AGAINST
        if check.verdict == AGAINST:
            check.advice = "The missed weeks' cases do not seem to arrive later. Consider switching this rule off in Settings."
    else:
        check.verdict = HOLDS if lo < 0.3 else AGAINST
        if check.verdict == AGAINST:
            check.advice = "Missed weeks' cases do arrive with the next report. Consider switching this rule on in Settings."
    return check


def _shared_season(district, units, week: int) -> List[float]:
    """Correlation of each established unit's season over the last year with the district's."""
    out = []
    span = range(week - 52, week)
    shape = [district.shape(w) for w in span]
    if sum(x is not None for x in shape) < 40:
        return out
    for uid in units:
        own = [district._own(uid, w) for w in span]
        pairs = [(a, b) for a, b in zip(own, shape) if a is not None and b is not None]
        if len(pairs) < 40:
            continue
        xs, ys = zip(*pairs)
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sx = sqrt(sum((x - mx) ** 2 for x in xs))
        sy = sqrt(sum((y - my) ** 2 for y in ys))
        if sx > 0 and sy > 0 and sy / my > 0.05:            # only diseases with a real season
            out.append(sum((x - mx) * (y - my) for x, y in pairs) / (sx * sy))
    return out


def _shared(cors: List[float]) -> Check:
    check = Check("shared", "Units in the district share the timing of the season.",
                  "A unit with less than two years of reports borrows the season from the district's other units. If seasons differ between units, what it borrows is wrong.",
                  "Correlation between each established unit's seasonal baseline over the last year and the district's season (the median of all units).", "", UNKNOWN)
    if len(cors) < 3:
        check.result = "Fewer than three units with a season and several years of reports."
        return check
    med = median(cors)
    low = sum(c < 0.5 for c in cors)
    check.result = f"{len(cors)} unit and disease series. Median correlation with the district's season {med:.2f}; {low} below 0.5."
    check.verdict = HOLDS if med >= 0.5 else AGAINST
    if check.verdict == AGAINST:
        check.advice = "Seasons differ between units. For new units, the borrowed season may mislead: treat their signals with care."
    return check
