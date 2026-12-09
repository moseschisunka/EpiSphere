"""Measure how well a detection method finds outbreaks, and what it costs.

    python core/benchmark.py              the new core and common practice
    python core/benchmark.py --legacy     also the engine in backend/app/ml (needs numpy, pandas, scikit-learn)
    python core/benchmark.py --units 100  more simulated units per scenario
    python core/benchmark.py --write      save the table to core/BENCHMARK.md

For every method the same three questions are asked:
  1. Of the outbreaks that happened, how many did it flag while they were under way?
  2. How many weeks after the start did the first flag come?
  3. How many false flags does one unit raise in a year when nothing is happening?
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path
from random import Random
from statistics import median
from typing import Callable, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent))
from episphere_core import assess  # noqa: E402
from episphere_core.simulate import HISTORY_WEEKS, SCENARIOS, SIZES, TEST_WEEKS, Series, make_series  # noqa: E402

Flags = List[bool]


def new_core(series: Series) -> Flags:
    return [assess(series.counts, t).status == "signal" for t in range(HISTORY_WEEKS, len(series.counts))]


def common_practice(series: Series) -> Flags:
    """Flag a week above the mean plus two standard deviations of the eight weeks before it."""
    flags = []
    for t in range(HISTORY_WEEKS, len(series.counts)):
        y = series.counts[t]
        past = [c for c in series.counts[t - 8:t] if c is not None]
        if y is None or len(past) < 4:
            flags.append(False)
            continue
        mean = sum(past) / len(past)
        sd = (sum((c - mean) ** 2 for c in past) / (len(past) - 1)) ** 0.5
        flags.append(y >= 3 and y > mean + 2 * sd)
    return flags


def legacy_engine() -> Callable[[Series], Flags]:
    """The engine in backend/app/ml, run the way its service runs it: every day, on the last 60 days."""
    sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
    from app.ml.outbreak_detection import OutbreakDetectionEngine

    engine = OutbreakDetectionEngine(window_size=14)
    share = [1, 1, 1, 1, 1, 0.5, 0.5]  # fewer reports at weekends
    start = date(2015, 1, 5)

    def run(series: Series) -> Flags:
        rng = Random(len(series.counts) + sum(c or 0 for c in series.counts))
        days: Dict[date, int] = {}
        for t, c in enumerate(series.counts):
            if c is None:
                continue  # no report: no rows for those days, which the engine then reads as zero
            daily = [0] * 7
            for _ in range(c):
                daily[rng.choices(range(7), share)[0]] += 1
            for d in range(7):
                days[start + timedelta(days=7 * t + d)] = daily[d]
        flags = []
        for t in range(HISTORY_WEEKS, len(series.counts)):
            flagged = False
            for d in range(7):
                end = start + timedelta(days=7 * t + d)
                window = [end - timedelta(days=i) for i in range(60, -1, -1)]
                dates = [x for x in window if x in days]
                if len(dates) < 30:
                    continue
                if engine.detect_outbreak(dates, [days[x] for x in dates], "", "").get("alert_triggered"):
                    flagged = True
                    break
            flags.append(flagged)
        return flags

    return run


def score(method: Callable[[Series], Flags], units: int):
    rows = []
    for scenario in SCENARIOS:
        found = {size: 0 for size in SIZES}
        total = {size: 0 for size in SIZES}
        delays: List[int] = []
        false_flags = quiet_weeks = 0
        for unit in range(units):
            series = make_series(scenario, seed=1000 * (SCENARIOS.index(scenario) + 1) + unit)
            flags = method(series)
            busy = set()
            for first, last, size in series.outbreaks:
                total[size] += 1
                hits = [t for t in range(first, last + 1) if flags[t - HISTORY_WEEKS]]
                if hits:
                    found[size] += 1
                    delays.append(hits[0] - first + 1)
                busy.update(range(first, last + 3))  # the two weeks after an outbreak are not counted either way
            for t in range(HISTORY_WEEKS, HISTORY_WEEKS + TEST_WEEKS):
                if t not in busy:
                    quiet_weeks += 1
                    false_flags += flags[t - HISTORY_WEEKS]
        rows.append({
            "scenario": scenario,
            "found": {size: found[size] / total[size] for size in SIZES},
            "found_all": sum(found.values()) / sum(total.values()),
            "delay": median(delays) if delays else None,
            "false_per_year": 52 * false_flags / quiet_weeks,
        })
    return rows


def table(results) -> str:
    out = []
    for name, rows in results:
        out.append(f"### {name}\n")
        out.append("| Disease pattern | Outbreaks found | Small | Medium | Large | Weeks to first flag | False flags per unit per year |")
        out.append("|---|---|---|---|---|---|---|")
        for r in rows:
            f = r["found"]
            out.append(f"| {r['scenario'].describes} | {r['found_all']:.0%} | {f['small']:.0%} | {f['medium']:.0%} | {f['large']:.0%} | "
                       f"{r['delay'] if r['delay'] is not None else 'n/a'} | {r['false_per_year']:.1f} |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--units", type=int, default=60)
    ap.add_argument("--legacy", action="store_true")
    ap.add_argument("--legacy-units", type=int, default=12)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()

    results = [("New core", score(new_core, args.units)),
               ("Common practice: mean plus two standard deviations of the last eight weeks", score(common_practice, args.units))]
    if args.legacy:
        results.append((f"Current EpiSphere engine (backend/app/ml), {args.legacy_units} units per pattern", score(legacy_engine(), args.legacy_units)))
    text = table(results)
    print(text)
    if args.write:
        head = (f"# Detection benchmark\n\nSimulated data: {args.units} health units per disease pattern, each with five years of history and two test years "
                f"containing two outbreaks of known date and size. About 8% of weekly reports are missing. "
                f"These are not real surveillance data. Re-run with `python core/benchmark.py --write`.\n\n"
                f"Sizes are the peak of the outbreak measured in the unit's usual week-to-week spread: small is 2, medium 4, large 8.\n\n")
        (Path(__file__).parent / "BENCHMARK.md").write_text(head + text + "\n")
