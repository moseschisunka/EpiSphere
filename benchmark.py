"""Measure how well a detection method finds outbreaks, and what it costs.

    python benchmark.py              EpiSphere and common practice
    python benchmark.py --units 100  more simulated units per disease pattern
    python benchmark.py --write      save the result to BENCHMARK.md and episphere/record.json

For every method the same three questions are asked:
  1. Of the outbreaks that happened, how many did it flag while they were under way?
  2. How many weeks after the start did the first flag come?
  3. How many false flags does one unit raise in a year when nothing is happening?
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import median
from typing import Callable, List

sys.path.insert(0, str(Path(__file__).parent))
from episphere import assess  # noqa: E402
from episphere.simulate import HISTORY_WEEKS, SCENARIOS, SIZES, TEST_WEEKS, Series, make_series  # noqa: E402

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


# The engine EpiSphere shipped before this rewrite (backend/app/ml at commit 65b928d) was measured once
# with this same test, on 10 simulated units per pattern, before it was removed. It was run the way its
# own service ran it: every day, on the last 60 days of daily counts. It needed numpy, pandas and
# scikit-learn and about 20 minutes, so its result is kept here as a record instead of being re-run.
# The script that measured it is in the history of this repository at commit bc45515 (core/benchmark.py --legacy).
OLD_ENGINE = {
    "units": 10,
    "rows": [  # pattern, outbreaks found, weeks to first flag, false flags per unit per year
        ("common", 1.00, 1.0, 41.4), ("moderate", 1.00, 1.0, 37.2), ("low", 1.00, 1.0, 22.0), ("rare", 1.00, 1.0, 9.8),
    ],
}
DISTRICT_SERIES = 200  # a district officer watching 20 units and 10 diseases follows 200 series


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


def spread(values, digits=1) -> str:
    low, high = min(values), max(values)
    return f"{low:.{digits}f}" if round(low, digits) == round(high, digits) else f"{low:.{digits}f} to {high:.{digits}f}"


def percent_spread(values) -> str:
    low, high = round(100 * min(values)), round(100 * max(values))
    return f"{low}%" if low == high else f"{low}% to {high}%"


def record(results, units: int) -> dict:
    """The short form of the result that the 'How it works' screen shows."""
    methods = []
    for name, rows in results:
        false = [r["false_per_year"] for r in rows]
        methods.append({
            "name": name,
            "found": percent_spread([r["found_all"] for r in rows]),
            "delay": spread([r["delay"] for r in rows if r["delay"] is not None], 0),
            "false_flags": spread(false),
            "district": spread([f * DISTRICT_SERIES / 52 for f in false], 0),
            "district_range": [round(min(false) * DISTRICT_SERIES / 52, 1), round(max(false) * DISTRICT_SERIES / 52, 1)],
        })
    old = OLD_ENGINE["rows"]
    methods.append({
        "name": "The engine EpiSphere used before (removed)",
        "found": percent_spread([r[1] for r in old]),
        "delay": spread([r[2] for r in old], 0),
        "false_flags": spread([r[3] for r in old]),
        "district": spread([r[3] * DISTRICT_SERIES / 52 for r in old], 0),
        "district_range": [round(min(r[3] for r in old) * DISTRICT_SERIES / 52, 1), round(max(r[3] for r in old) * DISTRICT_SERIES / 52, 1)],
    })
    return {
        "methods": methods,
        "note": (f"Measured on simulated reports, not real ones: {units} made-up health units for each of four disease patterns, five years of history "
                 f"and two test years holding two outbreaks of known date and size, with about 8% of weekly reports missing. "
                 f"The earlier engine was measured on {OLD_ENGINE['units']} units per pattern before it was removed. "
                 f"A test on real historical reports is the next step and has not been done yet."),
    }


def old_engine_table() -> str:
    by_name = {s.name: s for s in SCENARIOS}
    out = [f"### The engine EpiSphere used before (removed), {OLD_ENGINE['units']} units per pattern\n",
           "| Disease pattern | Outbreaks found | Weeks to first flag | False flags per unit per year |", "|---|---|---|---|"]
    for name, found, delay, false in OLD_ENGINE["rows"]:
        out.append(f"| {by_name[name].describes} | {found:.0%} | {delay} | {false:.1f} |")
    return "\n".join(out) + "\n"


READING = """## How to read this

A district officer watching 20 units and 10 diseases follows 200 series. At 0.6 false flags per series per year that is about two false flags a week across the district, which a person can check. At 3 to 5 it is twelve to twenty a week, and at 20 to 40 it is more than a hundred a week, which nobody can.

The earlier engine found every outbreak only because it flagged most weeks. It was run the way its own service ran it: every day, on the last 60 days of daily counts, with a week counted as flagged if any of its days was. Its figures are a record: the engine has been removed, and the script that measured it is in this repository's history at commit bc45515.

Small outbreaks, whose peak is only twice the usual week-to-week spread, are hard for any method to see in a single unit. EpiSphere finds about half to two thirds of them; common practice finds a few more at five to eight times the false flags for the three commoner patterns.

## What this does not show

These are simulated reports. They were built to behave like real ones (a season, a slow drift, more bounce than chance alone gives, missing weeks, an old outbreak in the history), but real reports are messier: late reporting, changes in who counts and how, and outbreaks that do not rise and fall smoothly. Until the same test is run on real historical reports with outbreaks of known date, these figures say the method is sound, not that it is proven in the field.
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Measure how well EpiSphere finds outbreaks in simulated reports, and what it costs.")
    ap.add_argument("--units", type=int, default=60, help="simulated units per disease pattern")
    ap.add_argument("--write", action="store_true", help="save the result to BENCHMARK.md and episphere/record.json")
    args = ap.parse_args()

    results = [("EpiSphere", score(new_core, args.units)),
               ("Common practice: mean plus two standard deviations of the last eight weeks", score(common_practice, args.units))]
    text = table(results)
    print(text)
    if args.write:
        here = Path(__file__).parent
        head = (f"# Detection benchmark\n\nSimulated data: {args.units} health units per disease pattern, each with five years of history and two test years "
                f"containing two outbreaks of known date and size. About 8% of weekly reports are missing. "
                f"These are not real surveillance data. Re-run with `python benchmark.py --write`.\n\n"
                f"Sizes are the peak of the outbreak measured in the unit's usual week-to-week spread: small is 2, medium 4, large 8.\n\n")
        (here / "BENCHMARK.md").write_text(head + text + "\n" + old_engine_table() + "\n" + READING)
        (here / "episphere" / "record.json").write_text(json.dumps(record(results, args.units), indent=2) + "\n")
        print("Saved BENCHMARK.md and episphere/record.json")
