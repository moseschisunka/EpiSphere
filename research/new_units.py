"""Units with little history: can a model that learns from the whole district do better?

    pip install numpy scikit-learn
    python research/new_units.py

A unit that has reported for only a year has no earlier years to say what is
usual at this time of year, so EpiSphere falls back to its last few weeks and
cannot tell a season from an outbreak. Other units in the same district, which
have reported for years, do know the season. A model fitted to all units of a
district together (a "global" model) can carry that knowledge across.

Each simulated district has 12 units with one shared season (they share a
climate) but different sizes. Four of them started reporting one year before
the test years. Every method is held to the same false-flag budget on the new
units, set on separate districts, and scored on how many of the new units'
outbreaks it finds.
"""
from __future__ import annotations

import sys
from pathlib import Path
from random import Random

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))
from bakeoff import NEG, T0, TEST_WEEKS, N, _global_model, gradient_boosting, gate, result, strictness  # noqa: E402
from episphere.detect import Settings, scores  # noqa: E402
from episphere.district import district_baselines  # noqa: E402
from episphere.simulate import SCENARIOS, make_series  # noqa: E402

UNITS, NEW = 12, 4


def district(scenario, seed: int):
    rng = Random(seed)
    peak = rng.randrange(52)
    units = []
    for u in range(UNITS):
        new = u < NEW
        units.append(make_series(scenario, seed * 100 + u, peak=peak, scale=rng.uniform(0.5, 2.0), starts=T0 - 52 if new else 0))
    return units


def episphere_alone(pool):
    return [np.array(scores(s.counts, T0)) for s in pool]


def episphere_with_district(pool):
    """EpiSphere, where a unit without enough history of its own uses the season learned from the district."""
    found = district_baselines([s.counts for s in pool], T0)
    return [np.array(scores(s.counts, T0, Settings(), district=found[u])) for u, s in enumerate(pool)]


def run(units_per_pattern: int = 15):
    methods = {"EpiSphere, the unit alone": episphere_alone,
               "EpiSphere with the district's season": episphere_with_district,
               "Gradient-boosted trees across the district (machine learning)": _global_model(gradient_boosting)}
    for name, method in methods.items():
        def new_only(seed0):
            pools, outs = [], []
            for i, sc in enumerate(SCENARIOS[:3]):          # a disease with a case every few weeks has no season to borrow
                pool, out = [], []
                for d in range(units_per_pattern // 3 + 1):
                    units = district(sc, seed0 + 1000 * i + d)
                    got = method(units)
                    pool += units[:NEW]
                    out += got[:NEW]
                pools.append(pool)
                outs.append(out)
            return outs, pools
        tune_scores, tune = new_only(70000)
        test_scores, test = new_only(90000)
        cut = strictness(tune_scores, tune)
        r = result(test_scores, test, cut)
        print(f"{name:62s} found {r['found']:.0%}  small {r['by_size']['small']:.0%}  medium {r['by_size']['medium']:.0%}  large {r['by_size']['large']:.0%}  "
              f"in two weeks {r['in_two']:.0%}  false flags/unit/year {min(r['false']):.1f} to {max(r['false']):.1f}", flush=True)


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 15)
