"""Which method should EpiSphere use? A fair test of the candidates.

    pip install numpy scikit-learn
    python research/bakeoff.py            # prints the tables
    python research/bakeoff.py --write    # also saves them to research/results/
    python research/bakeoff.py --late 0   # the same test on reports that are never late

Every method is given the same simulated reports (see episphere/simulate.py) and
is held to the same budget of false flags. A method that flags more weeks will
always find more outbreaks, so comparing methods at their own default settings
says little. Here each method's strictness is first set, on one group of
simulated units, so that it raises the same number of false flags a year. It is
then scored on a different group of units: how many outbreaks does it find for
that price, and how soon?

Each method has ONE strictness for all four disease patterns, because a district
cannot tune a method separately for every disease. A method whose scores mean
different things for a rare disease and a common one shows up here as a wide
range of false flags between patterns.

The methods:

  the engine before this review    EpiSphere as it was: one rare week, or two fairly high weeks running
  EpiSphere                        the same rules, and a report that follows silent weeks is judged against all of them
  mean + 2 SD of 8 weeks           the rule many district spreadsheets use
  EARS C2, EARS C3                 the United States CDC's Early Aberration Reporting System
  Farrington (1996)                the regression method long used by national surveillance centres in Europe
  Improved Farrington (2013)       its successor (Noufaily et al.), the standard in England and in the R surveillance package
  seasonal regression              a Serfling-type model: trend and a yearly wave, fitted to all earlier weeks
  isolation forest                 machine learning: an unsupervised anomaly detector, one per unit
  gradient-boosted trees           machine learning: one model per disease, trained on all units together
  neural network                   machine learning: a small multi-layer network, trained the same way

The machine-learning models need numpy and scikit-learn. EpiSphere itself does
not: only this test does.
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path
from statistics import median
from typing import Callable, Dict, List

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
from episphere.detect import Settings, _Work, _seasonal_refs, scores  # noqa: E402
from episphere.simulate import HISTORY_WEEKS, SCENARIOS, SIZES, TEST_WEEKS, Series, make_district, make_series  # noqa: E402

T0, N = HISTORY_WEEKS, HISTORY_WEEKS + TEST_WEEKS
NEG = float("-inf")
Z01, Z10 = 2.3263478740408408, 1.2815515655446004
TARGET = 0.6           # false flags per unit per year that every method is held to
MIN_CASES = 3          # no method may flag fewer cases than this
Pool = List[Series]


def gate(series: Series, t: int) -> bool:
    y = series.counts[t]
    return y is not None and y >= MIN_CASES


def per_unit(fn: Callable[[Series], np.ndarray]) -> Callable[[Pool], List[np.ndarray]]:
    return lambda pool: [fn(s) for s in pool]


# ----------------------------------------------------------------- EpiSphere
def engine_before(series: Series) -> np.ndarray:
    """One rare week (1 in 100), or two weeks running above the 1-in-10 line. Worked out with the present code, old rules."""
    work = _Work(series.counts, Settings(catch_up=False))
    out = np.full(TEST_WEEKS, NEG)
    for t in range(T0, N):
        if not gate(series, t) or work.base(t) is None:
            continue
        z = work.week_z(t)
        two = NEG
        if gate(series, t - 1) and work.base(t - 1) is not None:
            two = min(z, work.week_z(t - 1)) * Z01 / Z10
        out[t - T0] = max(z, two)
    return out


def episphere(settings: Settings = Settings()) -> Callable[[Series], np.ndarray]:
    def run(series: Series) -> np.ndarray:
        return np.array(scores(series.counts, T0, settings))
    return run


# ------------------------------------------------------- established methods
def mean_2sd(series: Series) -> np.ndarray:
    out = np.full(TEST_WEEKS, NEG)
    for t in range(T0, N):
        past = [c for c in series.counts[t - 8:t] if c is not None]
        if not gate(series, t) or len(past) < 4:
            continue
        m = sum(past) / len(past)
        sd = (sum((c - m) ** 2 for c in past) / (len(past) - 1)) ** 0.5
        out[t - T0] = (series.counts[t] - m) / max(sd, 0.5)
    return out


def _c2(series: Series, t: int):
    y = series.counts[t]
    past = [c for c in series.counts[t - 9:t - 2] if c is not None]   # seven weeks, leaving out the newest two
    if y is None or len(past) < 4:
        return None
    m = sum(past) / len(past)
    sd = (sum((c - m) ** 2 for c in past) / (len(past) - 1)) ** 0.5
    return (y - m) / max(sd, 0.5)


def ears_c2(series: Series) -> np.ndarray:
    out = np.full(TEST_WEEKS, NEG)
    for t in range(T0, N):
        c = _c2(series, t)
        if gate(series, t) and c is not None:
            out[t - T0] = c
    return out


def ears_c3(series: Series) -> np.ndarray:
    out = np.full(TEST_WEEKS, NEG)
    for t in range(T0, N):
        if not gate(series, t) or _c2(series, t) is None:
            continue
        out[t - T0] = sum(max(0.0, c - 1.0) for c in (_c2(series, i) for i in (t, t - 1, t - 2)) if c is not None)
    return out


def _quasi_poisson(X: np.ndarray, y: np.ndarray, rounds: int = 2, cut: float = 1.0, renormalise: bool = False):
    """Log-linear regression for counts with extra spread, giving past outbreak weeks less weight. Returns (coefficients, spread, covariance)."""
    w = np.ones(len(y))
    beta = np.zeros(X.shape[1])
    beta[0] = np.log(max(y.mean(), 0.1))
    phi, cov = 1.0, np.eye(X.shape[1])
    for _ in range(rounds + 1):
        for _ in range(25):
            mu = np.exp(np.clip(X @ beta, -20, 20))
            W = w * mu
            z = X @ beta + (y - mu) / mu
            A = X.T @ (W[:, None] * X) + 1e-8 * np.eye(X.shape[1])
            new = np.linalg.solve(A, X.T @ (W * z))
            done = np.max(np.abs(new - beta)) < 1e-7
            beta = new
            if done:
                break
        mu = np.exp(np.clip(X @ beta, -20, 20))
        cov = np.linalg.inv(X.T @ ((w * mu)[:, None] * X) + 1e-8 * np.eye(X.shape[1]))
        phi = max(1.0, float(np.sum(w * (y - mu) ** 2 / mu) / max(w.sum() - X.shape[1], 1.0)))
        resid = 1.5 * (y ** (2 / 3) - mu ** (2 / 3)) / (mu ** (1 / 6) * np.sqrt(phi))   # Anscombe residuals
        w = np.where(resid > cut, np.maximum(resid, 1e-9) ** -2.0, 1.0)
        if renormalise:
            w = w * len(w) / w.sum()
    return beta, phi, cov * phi


def farrington(series: Series) -> np.ndarray:
    out = np.full(TEST_WEEKS, NEG)
    c = series.counts
    for t in range(T0, N):
        if not gate(series, t):
            continue
        when, seen = [], []
        for year in range(1, 6):
            for i in range(t - 52 * year - 3, t - 52 * year + 4):
                if 0 <= i < t and c[i] is not None:
                    when.append(i)
                    seen.append(c[i])
        if len(seen) < 10:
            continue
        if sum(seen) == 0:            # no case in any reference week: the score's limit as the expected count goes to 0
            out[t - T0] = float("inf")
            continue
        X = np.column_stack([np.ones(len(when)), (np.array(when) - t) / 52.0])
        beta, phi, cov = _quasi_poisson(X, np.array(seen, dtype=float))
        x0 = np.array([1.0, 0.0])
        mu0 = float(np.exp(x0 @ beta))
        if mu0 <= 0.0:                # the fit ran to an expected count that underflows: same limit
            out[t - T0] = float("inf")
            continue
        tau = phi * mu0 + mu0 * mu0 * float(x0 @ cov @ x0)
        out[t - T0] = (c[t] ** (2 / 3) - mu0 ** (2 / 3)) / ((2 / 3) * mu0 ** (-1 / 3) * np.sqrt(tau))
    return out


def improved_farrington(series: Series) -> np.ndarray:
    """Noufaily et al. (2013), as in the R surveillance package's farringtonFlexible with its recommended options.

    A quasi-Poisson regression on five years of history: a trend, and a ten-level factor for the time of
    year (the 7-week window around this week of the year, and nine periods covering the rest). The newest
    26 weeks are left out. Weeks with Anscombe residuals above 2.58 are down-weighted, the trend is kept
    only if it is significant at 5%, and the count is judged against a negative binomial with the fitted
    mean and dispersion.
    """
    from scipy.stats import nbinom, norm, poisson
    out = np.full(TEST_WEEKS, NEG)
    c = series.counts
    w, years, periods = 3, 5, 10
    for t in range(T0, N):
        if not gate(series, t):
            continue
        when, seen, level = [], [], []
        for i in range(t - 52 * years - w, t - 26):
            if i < 0 or c[i] is None:
                continue
            d = (t - i + w) % 52
            when.append(i)
            seen.append(c[i])
            level.append(0 if d <= 2 * w else 1 + (d - 2 * w - 1) * (periods - 1) // (52 - 2 * w - 1))
        if len(seen) < 52:
            continue
        y = np.array(seen, dtype=float)
        factor = np.zeros((len(level), periods - 1))
        for row, l in enumerate(level):
            if l > 0:
                factor[row, l - 1] = 1.0
        time = (np.array(when) - t) / 52.0
        X = np.column_stack([np.ones(len(y)), time, factor])
        keep = factor.sum(0) > 0
        X = X[:, np.r_[True, True, keep]]
        beta, phi, cov = _quasi_poisson(X, y, rounds=1, cut=2.58, renormalise=True)
        x0 = np.zeros(X.shape[1]); x0[0] = 1.0
        if abs(beta[1]) / np.sqrt(max(cov[1, 1], 1e-12)) < 1.96:      # trend not significant: fit again without it
            X = np.delete(X, 1, axis=1)
            beta, phi, cov = _quasi_poisson(X, y, rounds=1, cut=2.58, renormalise=True)
            x0 = np.zeros(X.shape[1]); x0[0] = 1.0
        mu = float(np.exp(x0 @ beta))
        if phi > 1.0001:
            size = mu / (phi - 1)
            tail = nbinom.sf(c[t] - 1, size, size / (size + mu))
        else:
            tail = poisson.sf(c[t] - 1, mu)
        out[t - T0] = float(norm.isf(min(max(tail, 1e-15), 1 - 1e-15)))
    return out


def seasonal_regression(series: Series) -> np.ndarray:
    out = np.full(TEST_WEEKS, NEG)
    c = series.counts
    design = lambda i: [1.0, i / 52.0, np.sin(2 * np.pi * i / 52), np.cos(2 * np.pi * i / 52)]   # noqa: E731
    beta = phi = None
    for t in range(T0, N):
        if beta is None or (t - T0) % 4 == 0:       # refitted every four weeks, on everything up to two weeks ago
            rows = [i for i in range(t - 2) if c[i] is not None]
            beta, phi, _ = _quasi_poisson(np.array([design(i) for i in rows]), np.array([c[i] for i in rows], dtype=float))
        if gate(series, t):
            mu = float(np.exp(np.array(design(t)) @ beta))
            out[t - T0] = (c[t] - mu) / np.sqrt(phi * mu)
    return out


# ---------------------------------------------------------- machine learning
def _features(c, t: int, unit_mean: float):
    """What a model may know about week t before it happens: the time of year, the recent level and the same weeks in earlier years."""
    recent = [x for x in c[t - 10:t - 2] if x is not None]
    years = [x for k in (1, 2, 3) for x in c[t - 52 * k - 1:t - 52 * k + 2] if x is not None]
    if len(recent) < 3 or len(years) < 3:
        return None
    scale = unit_mean + 0.5
    return [np.sin(2 * np.pi * t / 52), np.cos(2 * np.pi * t / 52), np.mean(recent) / scale, np.mean(years) / scale, np.log(scale)]


def _global_model(make) -> Callable[[Pool], List[np.ndarray]]:
    """One model for a disease, trained on every unit's earlier weeks, retrained at the start of each test year."""
    def run(pool: Pool) -> List[np.ndarray]:
        outs = [np.full(TEST_WEEKS, NEG) for _ in pool]
        for year in range(2):
            end = T0 + 52 * year
            X, y, means = [], [], []
            for s in pool:
                seen = [x for x in s.counts[:end] if x is not None]
                means.append(sum(seen) / len(seen))
                for t in range(170, end):
                    f = _features(s.counts, t, means[-1]) if s.counts[t] is not None else None
                    if f is not None:
                        X.append(f)
                        y.append(s.counts[t] / (means[-1] + 0.5))
            model = make()
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model.fit(np.array(X), np.array(y))
            fitted = np.maximum(model.predict(np.array(X)), 1e-3)
            scale = np.array([np.exp(f[4]) for f in X])
            pearson = np.sort((np.array(y) - fitted) ** 2 * scale / fitted)
            phi = max(1.0, float(pearson[: int(0.98 * len(pearson))].mean()))     # leaving out the largest 2%: old outbreaks
            for u, s in enumerate(pool):
                for t in range(end, end + 52):
                    f = _features(s.counts, t, means[u]) if gate(s, t) else None
                    if f is None:
                        continue
                    mu = max(float(model.predict(np.array([f]))[0]), 1e-3) * (means[u] + 0.5)
                    outs[u][t - T0] = (s.counts[t] - mu) / np.sqrt(phi * mu)
        return outs
    return run


def gradient_boosting():
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(loss="poisson", max_iter=200, learning_rate=0.06, max_leaf_nodes=15, random_state=0)


def neural_network():
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(StandardScaler(), MLPRegressor(hidden_layer_sizes=(32, 16), max_iter=400, early_stopping=True, random_state=0))


def isolation_forest(series: Series) -> np.ndarray:
    from sklearn.ensemble import IsolationForest
    out = np.full(TEST_WEEKS, NEG)
    c = series.counts

    def row(t: int):
        recent = [x for x in c[t - 10:t - 2] if x is not None]
        refs = _seasonal_refs(c, t, Settings())
        if c[t] is None or len(recent) < 3 or len(refs) < 10:
            return None
        usual = sorted(refs)[len(refs) // 2]
        return [c[t], c[t] - np.mean(recent), c[t] - usual, (c[t] + 1) / (usual + 1)], usual

    for year in range(2):
        end = T0 + 52 * year
        train = [r[0] for r in (row(t) for t in range(60, end)) if r is not None]
        forest = IsolationForest(n_estimators=100, random_state=0).fit(np.array(train))
        for t in range(end, end + 52):
            r = row(t) if gate(series, t) else None
            if r is not None and c[t] > r[1]:          # only weeks above the usual count as candidates
                out[t - T0] = -float(forest.score_samples(np.array([r[0]]))[0])
    return out


METHODS: Dict[str, Callable[[Pool], List[np.ndarray]]] = {
    "The engine before this review": per_unit(engine_before),
    "EpiSphere": per_unit(episphere()),
    "Mean + 2 SD of the last 8 weeks": per_unit(mean_2sd),
    "EARS C2": per_unit(ears_c2),
    "EARS C3": per_unit(ears_c3),
    "Farrington (1996)": per_unit(farrington),
    "Improved Farrington (Noufaily 2013)": per_unit(improved_farrington),
    "Seasonal regression": per_unit(seasonal_regression),
    "Isolation forest (machine learning)": per_unit(isolation_forest),
    "Gradient-boosted trees (machine learning)": _global_model(gradient_boosting),
    "Neural network (machine learning)": _global_model(neural_network),
}


# -------------------------------------------------------------------- scoring
LATE = 0.5   # of the weeks with no report, the share whose cases arrive with the next report


def pools(units: int, offset: int) -> List[Pool]:
    return [[make_series(sc, seed=1000 * (i + 1) + offset + u, late=LATE) for u in range(units)] for i, sc in enumerate(SCENARIOS)]


def wilson(hits: int, n: int, z: float = 1.96):
    """95% confidence interval for a proportion (Wilson, 1927)."""
    if n == 0:
        return 0.0, 1.0
    p = hits / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return centre - half, centre + half


def quiet(series: Series) -> List[int]:
    busy = set()
    for first, last, _ in series.outbreaks:
        busy.update(range(first, last + 3))     # the two weeks after an outbreak are not counted either way
    return [t for t in range(T0, N) if t not in busy]


def strictness(all_scores: List[List[np.ndarray]], all_pools: List[Pool], target: float = TARGET) -> float:
    """The cut-off at which the method raises `target` false flags per unit per year, over all four patterns together."""
    calm = np.sort(np.concatenate([sc[np.array(quiet(s)) - T0] for scs, pool in zip(all_scores, all_pools) for sc, s in zip(scs, pool)]))[::-1]
    allowed = int(round(target * len(calm) / 52))
    return float("inf") if allowed == 0 else float((calm[allowed - 1] + calm[allowed]) / 2) if np.isfinite(calm[allowed]) else float(calm[allowed - 1])


def result(all_scores: List[List[np.ndarray]], all_pools: List[Pool], cut: float) -> dict:
    found = {size: 0 for size in SIZES}
    total = {size: 0 for size in SIZES}
    delays: List[int] = []
    false_by_pattern = []
    found_by_pattern = []
    for scs, pool in zip(all_scores, all_pools):
        false = weeks = hit = n = 0
        for sc, s in zip(scs, pool):
            flags = sc >= cut
            for first, last, size in s.outbreaks:
                total[size] += 1
                n += 1
                hits = [t for t in range(first, last + 1) if flags[t - T0]]
                if hits:
                    found[size] += 1
                    hit += 1
                    delays.append(hits[0] - first + 1)
            calm = quiet(s)
            weeks += len(calm)
            false += int(flags[np.array(calm) - T0].sum())
        false_by_pattern.append(52 * false / weeks)
        found_by_pattern.append(hit / n)
    return {"found": sum(found.values()) / sum(total.values()), "ci": wilson(sum(found.values()), sum(total.values())), "n": sum(total.values()), "by_size": {k: found[k] / total[k] for k in SIZES},
            "delay": median(delays) if delays else None, "in_two": sum(d <= 2 for d in delays) / sum(total.values()),
            "false": false_by_pattern, "found_by_pattern": found_by_pattern}


def main() -> None:
    global LATE
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--units", type=int, default=60, help="simulated units per disease pattern in each group (default 60)")
    ap.add_argument("--late", type=float, default=0.5, help="share of missing weeks whose cases arrive with the next report (default 0.5)")
    ap.add_argument("--only", help="run only methods whose name contains this text")
    ap.add_argument("--write", action="store_true", help="save the table to research/results/")
    args = ap.parse_args()
    LATE = args.late
    tune, test = pools(args.units, 500), pools(args.units, 0)
    rows = []
    for name, method in METHODS.items():
        if args.only and args.only.lower() not in name.lower():
            continue
        cut = strictness([method(p) for p in tune], tune)
        r = result([method(p) for p in test], test, cut)
        rows.append((name, r))
        print(f"{name:44s} found {r['found']:.0%} ({r['ci'][0]:.0%} to {r['ci'][1]:.0%})  small {r['by_size']['small']:.0%}  medium {r['by_size']['medium']:.0%}  "
              f"large {r['by_size']['large']:.0%}  in two weeks {r['in_two']:.0%}  false flags/unit/year {min(r['false']):.1f} to {max(r['false']):.1f}", flush=True)
    if args.write:
        out = Path(__file__).parent / "results"
        out.mkdir(exist_ok=True)
        name = "late-reports.md" if LATE > 0 else "no-late-reports.md"
        (out / name).write_text(report(rows, args.units), encoding="utf-8")


def report(rows, units: int) -> str:
    head = (f"Simulated reports: {units} units for each of four disease patterns in the test group, and as many again, with other seeds, "
            f"to set each method's strictness. {'Half of the weeks with no report send their cases with the next report.' if LATE > 0 else 'No report is ever late.'} "
            f"Every method is held to {TARGET} false flags per unit per year, over all four patterns together.\n\n")
    lines = ["| Method | Outbreaks found (95% CI) | Small | Medium | Large | Found within two weeks | False flags per unit per year, by pattern |",
             "|---|---|---|---|---|---|---|"]
    for name, r in rows:
        b = r["by_size"]
        lines.append(f"| {name} | {r['found']:.0%} ({r['ci'][0]:.0%} to {r['ci'][1]:.0%}) | {b['small']:.0%} | {b['medium']:.0%} | {b['large']:.0%} | "
                     f"{r['in_two']:.0%} | {min(r['false']):.1f} to {max(r['false']):.1f} |")
    return head + "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
