"""The confirmatory trials set out in research/TRIALS.md.

    pip install numpy scipy scikit-learn
    python research/trials.py              # every trial; writes research/results/trials.md and trials.json
    python research/trials.py --only T1    # one trial (results are not saved)
    python research/trials.py --check      # rerun one replication and confirm it matches the saved results

Read TRIALS.md first: it says what each trial tests, what it is compared with
and what counts as success, and it was written before these results existed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from dataclasses import replace
from math import comb, sqrt
from pathlib import Path
from random import Random
from typing import Callable, Dict, List, Tuple

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import bakeoff as B  # noqa: E402
from episphere.detect import Settings, scores  # noqa: E402
from episphere.district import district_baselines  # noqa: E402
from episphere.simulate import SCENARIOS, Series, make_series  # noqa: E402

SEED = 1_000_000      # no seed below this was used while EpiSphere was developed
UNITS = 25            # simulated units per disease pattern in each group of a replication
MARGIN = 0.03         # non-inferiority margin: three percentage points
T_975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 9: 2.262}   # t distribution, 97.5th centile, by degrees of freedom

Method = Callable[[List[Series]], List[np.ndarray]]


# ------------------------------------------------------------------ methods
def episphere(**changes) -> Method:
    s = replace(Settings(), **changes)
    return lambda pool: [np.array(scores(x.counts, B.T0, s)) for x in pool]


def episphere_with_district(pool):
    found = district_baselines([x.counts for x in pool], B.T0)
    return [np.array(scores(x.counts, B.T0, Settings(), district=found[u])) for u, x in enumerate(pool)]


EPISPHERE = "EpiSphere"
COMPARATORS: Dict[str, Method] = {
    "EpiSphere without the catch-up rule": episphere(catch_up=False),
    "EpiSphere learning from every report": episphere(clean_history=False),
    "Improved Farrington (Noufaily et al., 2013)": B.METHODS["Improved Farrington (Noufaily 2013)"],
    "Seasonal regression (Serfling type)": B.METHODS["Seasonal regression"],
    "Farrington (1996)": B.METHODS["Farrington (1996)"],
    "EARS C2": B.METHODS["EARS C2"],
    "Gradient-boosted trees (machine learning)": B.METHODS["Gradient-boosted trees (machine learning)"],
    "Neural network (machine learning)": B.METHODS["Neural network (machine learning)"],
    "Isolation forest (machine learning)": B.METHODS["Isolation forest (machine learning)"],
}


# ------------------------------------------------------------------- trials
def standard_pools(missing: float, late: float, seed: int = SEED):
    def make(rep: int, group: int) -> List[List[Series]]:
        base = seed + rep * 10_000 + group * 5_000
        return [[make_series(sc, seed=base + 1000 * i + u, missing=missing, late=late) for u in range(UNITS)] for i, sc in enumerate(SCENARIOS)]
    return make


def new_unit_pools(rep: int, group: int):
    """Districts of 12 units sharing one season; the first four started reporting a year before the test years."""
    pools, keep = [], []
    for i, sc in enumerate(SCENARIOS[:3]):           # the fourth pattern (a case every few weeks) has no season to borrow
        districts = []
        for d in range(UNITS // 4 + 1):
            rng = Random(SEED + 500_000 + rep * 10_000 + group * 5_000 + 1000 * i + d)
            peak = rng.randrange(52)
            districts.append([make_series(sc, rng.randrange(10 ** 9), peak=peak, scale=rng.uniform(0.5, 2.0), starts=B.T0 - 52 if u < 4 else 0)
                              for u in range(12)])
        pools.append(districts)
    return pools


def score_new_units(method: Method, districts_by_pattern):
    all_scores, all_pools = [], []
    for districts in districts_by_pattern:
        sc, pool = [], []
        for units in districts:
            got = method(units)
            sc += got[:4]
            pool += units[:4]
        all_scores.append(sc)
        all_pools.append(pool)
    return all_scores, all_pools


TRIALS = [
    {"id": "T1", "title": "The catch-up rule", "reps": 10, "ours": EPISPHERE, "against": ["EpiSphere without the catch-up rule"],
     "conditions": [{"label": f"{int(late * 100)}% of missed weeks' cases carried", "missing": 0.08, "late": late} for late in (0.0, 0.25, 0.5, 0.75, 1.0)],
     "hypothesis": lambda c, name: "As good" if c["late"] == 0 else "Better"},
    {"id": "T2", "title": "Leaving catch-up reports out of the baseline", "reps": 10, "ours": EPISPHERE, "against": ["EpiSphere learning from every report"],
     "conditions": [{"label": f"{int(late * 100)}% of missed weeks' cases carried", "missing": 0.08, "late": late} for late in (0.5, 1.0)],
     "hypothesis": lambda c, name: "As good or Better", "nominal": True},
    {"id": "T3", "title": "EpiSphere against established methods", "reps": 10, "ours": EPISPHERE,
     "against": ["Improved Farrington (Noufaily et al., 2013)", "Seasonal regression (Serfling type)", "Farrington (1996)", "EARS C2"],
     "conditions": [{"label": f"{'no late reports' if late == 0 else 'half of missed weeks carried'}, {int(missing * 100)}% of weeks missing", "missing": missing, "late": late}
                    for late in (0.0, 0.5) for missing in (0.03, 0.15)],
     "hypothesis": lambda c, name: "Better" if c["late"] > 0 or name in ("Farrington (1996)", "EARS C2") else "As good"},
    {"id": "T4", "title": "Units with less than two years of reports", "reps": 10, "ours": "EpiSphere with the district's season",
     "against": ["EpiSphere on the unit alone"], "conditions": [{"label": "districts of 12 units, 4 of them new", "new_units": True}],
     "hypothesis": lambda c, name: "Better"},
    {"id": "T5", "title": "Machine learning", "reps": 3, "ours": EPISPHERE,
     "against": ["Gradient-boosted trees (machine learning)", "Neural network (machine learning)", "Isolation forest (machine learning)"],
     "conditions": [{"label": "half of missed weeks carried, 8% of weeks missing", "missing": 0.08, "late": 0.5}],
     "hypothesis": lambda c, name: "As good or Better"},
]
TRIALS.append(
    {"id": "T6", "title": "A floor on what counts as a past outbreak (amendment 1)", "reps": 10, "ours": "EpiSphere with the outlier floor",
     "against": [EPISPHERE], "family": "amendment 1", "nominal": True,
     "conditions": [{"label": f"{'no late reports' if late == 0 else 'half of missed weeks carried'}, 8% of weeks missing", "missing": 0.08, "late": late} for late in (0.0, 0.5)],
     "hypothesis": lambda c, name: "As good or Better"})
TRIALS.append(
    {"id": "T7", "title": "EpiSphere set as its model checks advise (amendment 2)", "reps": 10, "ours": "EpiSphere, catch-up rule off",
     "against": ["Improved Farrington (Noufaily et al., 2013)", "Seasonal regression (Serfling type)"], "family": "amendment 2", "seed": SEED + 700_000,
     "conditions": [{"label": f"no late reports, {int(m * 100)}% of weeks missing", "missing": m, "late": 0.0} for m in (0.03, 0.15)],
     "hypothesis": lambda c, name: "As good"})
METHODS: Dict[str, Method] = {"EpiSphere, catch-up rule off": episphere(catch_up=False), "EpiSphere with the outlier floor": episphere(outlier_floor=3.0), EPISPHERE: episphere(), "EpiSphere with the district's season": episphere_with_district,
                              "EpiSphere on the unit alone": episphere(), **COMPARATORS}


# ---------------------------------------------------------------- statistics
def mcnemar(b: int, c: int) -> float:
    """Exact two-sided McNemar test: b pairs found only by ours, c only by the comparator."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def holm(ps: List[float]) -> List[float]:
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    out, running = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(ps) - rank) * ps[i]))
        out[i] = running
    return out


def verdict(diff: float, lo: float, hi: float, p_holm: float, ahead: float) -> str:
    if diff > 0 and p_holm < 0.05 and ahead >= 0.8:
        return "Better"
    if lo > -MARGIN:
        return "As good"
    if hi < 0:
        return "Worse"
    return "Inconclusive"


def meets(found: str, hoped: str) -> bool:
    """Better also meets a hypothesis of As good: a Better result is non-inferior too."""
    allowed = set(hoped.split(" or "))
    if "As good" in allowed:
        allowed.add("Better")
    return found in allowed


# ------------------------------------------------------------------ running
def found_flags(all_scores, all_pools, cut: float) -> Tuple[List[bool], float]:
    """For each planted outbreak, in a fixed order: was it flagged while still going on? And false flags per unit per year."""
    flags, false, weeks = [], 0, 0
    for scs, pool in zip(all_scores, all_pools):
        for sc, s in zip(scs, pool):
            on = sc >= cut
            for first, last, _ in s.outbreaks:
                flags.append(bool(on[first - B.T0: last - B.T0 + 1].any()))
            calm = np.array(B.quiet(s)) - B.T0
            false += int(on[calm].sum())
            weeks += len(calm)
    return flags, 52 * false / weeks


def nominal_rate(all_scores, all_pools, pattern=None) -> float:
    """Share of ordinary weeks above EpiSphere's own single-week line, at its stated setting (1 in 100). Optionally for one pattern only."""
    above = weeks = 0
    for i, (scs, pool) in enumerate(zip(all_scores, all_pools)):
        if pattern is not None and i != pattern:
            continue
        for sc, s in zip(scs, pool):
            calm = np.array(B.quiet(s)) - B.T0
            vals = sc[calm]
            above += int((vals >= B.Z01).sum())
            weeks += len(calm)
    return above / weeks


def run_condition(trial, cond, reps: int, log=print):
    names = [trial["ours"], *trial["against"]]
    per_rep = []
    for rep in range(reps):
        if cond.get("new_units"):
            tune_d, test_d = new_unit_pools(rep, 0), new_unit_pools(rep, 1)
        else:
            maker = standard_pools(cond["missing"], cond["late"], trial.get("seed", SEED))
            tune, test = maker(rep, 0), maker(rep, 1)
        row = {}
        for name in names:
            method = METHODS[name]
            if cond.get("new_units"):
                tsc, tpo = score_new_units(method, tune_d)
                ssc, spo = score_new_units(method, test_d)
            else:
                tsc, tpo = [method(p) for p in tune], tune
                ssc, spo = [method(p) for p in test], test
            cut = B.strictness(tsc, tpo)
            flags, false = found_flags(ssc, spo, cut)
            row[name] = {"flags": flags, "false": false}
            if trial.get("nominal"):
                row[name]["nominal"] = nominal_rate(ssc, spo)
                row[name]["nominal_rarest"] = nominal_rate(ssc, spo, pattern=len(spo) - 1)
        per_rep.append(row)
        log(f"  {trial['id']} {cond['label']}: replication {rep + 1} of {reps} " +
            "  ".join(f"{n[:28]} {np.mean(row[n]['flags']):.0%}" for n in names))
    return per_rep


def summarise(trial, cond, per_rep) -> List[dict]:
    ours = trial["ours"]
    reps = len(per_rep)
    t = T_975[reps - 1]

    def share(name):
        vals = [np.mean(r[name]["flags"]) for r in per_rep]
        return float(np.mean(vals)), float(np.std(vals, ddof=1) / sqrt(reps)), vals

    o_mean, o_se, o_vals = share(ours)
    out = []
    for name in trial["against"]:
        c_mean, c_se, c_vals = share(name)
        diffs = [a - b for a, b in zip(o_vals, c_vals)]
        d = float(np.mean(diffs))
        half = t * float(np.std(diffs, ddof=1)) / sqrt(reps)
        b = sum(x and not y for r in per_rep for x, y in zip(r[ours]["flags"], r[name]["flags"]))
        c = sum(y and not x for r in per_rep for x, y in zip(r[ours]["flags"], r[name]["flags"]))
        entry = {"trial": trial["id"], "condition": cond["label"], "ours": ours, "comparator": name, "replications": reps,
                 "outbreaks": sum(len(r[ours]["flags"]) for r in per_rep),
                 "ours_found": o_mean, "ours_mcse": o_se, "comparator_found": c_mean, "comparator_mcse": c_se,
                 "difference": d, "ci": [d - half, d + half], "only_ours": b, "only_comparator": c, "p": mcnemar(b, c),
                 "ahead": sum(x > 0 for x in diffs) / reps, "ours_by_rep": o_vals, "comparator_by_rep": c_vals,
                 "false_flags": [float(np.mean([r[ours]["false"] for r in per_rep])), float(np.mean([r[name]["false"] for r in per_rep]))],
                 "hypothesis": trial["hypothesis"](cond, name)}
        if trial.get("nominal"):
            entry["nominal"] = [float(np.mean([r[ours]["nominal"] for r in per_rep])), float(np.mean([r[name]["nominal"] for r in per_rep]))]
            if "nominal_rarest" in per_rep[0][ours]:
                entry["nominal_rarest"] = [float(np.mean([r[ours]["nominal_rarest"] for r in per_rep])), float(np.mean([r[name]["nominal_rarest"] for r in per_rep]))]
        out.append(entry)
    return out


def family(trial_id: str) -> str:
    return next((t.get("family", "main") for t in TRIALS if t["id"] == trial_id), "main")


def finish(results: List[dict]) -> None:
    """Holm correction within each family: the main protocol (T1-T5), and each amendment on its own."""
    for fam in {family(r["trial"]) for r in results}:
        rows = [r for r in results if family(r["trial"]) == fam]
        for r, p in zip(rows, holm([r["p"] for r in rows])):
            r["p_holm"] = p
            r["verdict"] = verdict(r["difference"], r["ci"][0], r["ci"][1], p, r["ahead"])
            r["as_hoped"] = meets(r["verdict"], r["hypothesis"])


def provenance(results) -> dict:
    def version(mod):
        try:
            return __import__(mod).__version__
        except Exception:
            return "not installed"
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip() or "unknown"
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "episphere", "research", ":(exclude)research/results"], cwd=HERE.parent, capture_output=True, text=True).stdout.strip())
    except Exception:
        commit, dirty = "unknown", True
    body = json.dumps([r for r in results if family(r["trial"]) == "main"] or results, sort_keys=True).encode()   # the main protocol; amendments get their own
    return {"python": platform.python_version(), "numpy": version("numpy"), "scipy": version("scipy"), "sklearn": version("sklearn"),
            "commit": commit, "uncommitted_changes": dirty, "seed": SEED, "units_per_pattern": UNITS, "sha256": hashlib.sha256(body).hexdigest()}


# ------------------------------------------------------------------ writing
def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def pts(x: float) -> str:
    return f"{100 * x:+.1f}"


def table(results: List[dict]) -> str:
    out = []
    for trial in TRIALS:
        rows = [r for r in results if r["trial"] == trial["id"]]
        if not rows:
            continue
        out.append(f"\n### {trial['id']}. {trial['title']}\n")
        out.append("| Condition | Comparator | Outbreaks | Ours found (MCSE) | Comparator found (MCSE) | Difference, points (95% CI) | Found only by ours / only by comparator | p (Holm) | Ours ahead in | Hypothesis | Verdict |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            out.append(f"| {r['condition']} | {r['comparator']} | {r['outbreaks']:,} | {pct(r['ours_found'])} ({100 * r['ours_mcse']:.1f}) | "
                       f"{pct(r['comparator_found'])} ({100 * r['comparator_mcse']:.1f}) | {pts(r['difference'])} ({pts(r['ci'][0])} to {pts(r['ci'][1])}) | "
                       f"{r['only_ours']} / {r['only_comparator']} | {r['p_holm']:.2g} | {r['ahead']:.0%} of {r['replications']} | {r['hypothesis']} | "
                       f"**{r['verdict']}**{'' if r['as_hoped'] else ' (not as hoped)'} |")
        nominal = [r for r in rows if "nominal" in r]
        if nominal:
            out.append("\nSecondary outcome: share of ordinary weeks above the single-week line at the stated setting, where 1% is promised.\n")
            out.append("| Condition | Ours | Comparator | Rarest pattern: ours | Rarest pattern: comparator |")
            out.append("|---|---|---|---|---|")
            for r in nominal:
                rare = r.get("nominal_rarest")
                out.append(f"| {r['condition']} | {r['nominal'][0]:.2%} | {r['nominal'][1]:.2%} | "
                           f"{f'{rare[0]:.2%}' if rare else '—'} | {f'{rare[1]:.2%}' if rare else '—'} |")
    return "\n".join(out) + "\n"


def write(results, prov) -> None:
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / "trials.json").write_text(json.dumps({"provenance": prov, "results": results}, indent=1), encoding="utf-8")
    (out / "trials.md").write_text(report(results, prov), encoding="utf-8")


def report(results, prov) -> str:
    """The human-readable results, written only from the saved results."""
    def counts(rows):
        met = sum(r["as_hoped"] for r in rows)
        return f"{len(rows)} pre-specified comparisons; {met} came out as the protocol hoped, {len(rows) - met} did not"

    def made(p):
        return (f"Python {p['python']}, numpy {p['numpy']}, scipy {p['scipy']}, scikit-learn {p['sklearn']}, "
                f"from commit {p['commit'][:12]}{' (flagged as having uncommitted changes; see protocol deviation 4)' if p['uncommitted_changes'] else ''}")

    main = [r for r in results if family(r["trial"]) == "main"]
    lines = ["# Trial results", "",
             "On trial: simulated reports only. Protocol: [TRIALS.md](../TRIALS.md).", "",
             f"**Main protocol (T1–T5):** {counts(main)}. Produced by `python research/trials.py` with {made(prov)}. "
             f"Seeds from {prov['seed']:,}. Checksum of these results (SHA-256): `{prov['sha256'][:16]}`."]
    for tid, p in sorted(prov.get("amendments", {}).items()):
        rows = [r for r in results if r["trial"] == tid]
        fam = family(tid)
        lines.append(f"\n**{tid} ({fam}):** {counts(rows)}. Added with `python research/trials.py --add {tid}` with {made(p)}. "
                     f"Checksum (SHA-256): `{p['sha256'][:16]}`.")
    lines += ["", f"Every method is held to {B.TARGET} false flags per unit per year, set on separate simulated units. "
              "MCSE: Monte Carlo standard error, in points. p: exact McNemar test on the outbreaks the two methods disagreed on, "
              "corrected with the Holm method within its family: the main protocol, and each amendment on its own."]
    return "\n".join(lines) + "\n" + table(results)


def verify(saved: dict) -> bool:
    """Recompute each family's checksum. The main run's checksum was recorded before protocol deviation 3,
    under which a Better verdict did not count as meeting an As good hypothesis; that one field is set back first."""
    def digest(rows):
        return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    res, prov = saved["results"], saved["provenance"]
    main = [dict(r) for r in res if family(r["trial"]) == "main"]
    for r in main:
        if r["verdict"] == "Better" and r["hypothesis"] == "As good":
            r["as_hoped"] = False
    checks = [("Main protocol (T1-T5)", digest(main), prov["sha256"])]
    checks += [(tid, digest([r for r in res if r["trial"] == tid]), a["sha256"]) for tid, a in sorted(prov.get("amendments", {}).items())]
    for name, got, want in checks:
        print(f"{name}: {'matches' if got == want else 'DOES NOT MATCH'} ({got[:16]}, recorded {want[:16]})")
    return all(got == want for _, got, want in checks)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", help="run only the trial with this id, e.g. T1 (results are not saved)")
    ap.add_argument("--add", help="run one trial (an amendment) and add it to the saved results, e.g. T6")
    ap.add_argument("--reps", type=int, help="replications for a quick look (results are not saved)")
    ap.add_argument("--verify", action="store_true", help="recompute the checksums of the saved results and compare them with the recorded ones")
    ap.add_argument("--write", action="store_true", help="rewrite results/trials.md from the saved results/trials.json (runs nothing)")
    ap.add_argument("--check", action="store_true", help="rerun the first replication of T1's first condition and compare with the saved results")
    args = ap.parse_args()
    if args.verify:
        sys.exit(0 if verify(json.loads((HERE / "results" / "trials.json").read_text())) else 1)
    if args.write:
        saved = json.loads((HERE / "results" / "trials.json").read_text())
        (HERE / "results" / "trials.md").write_text(report(saved["results"], saved["provenance"]), encoding="utf-8")
        return
    if args.check:
        saved = json.loads((HERE / "results" / "trials.json").read_text())
        trial = TRIALS[0]
        cond = trial["conditions"][0]
        again = run_condition(trial, cond, 1, log=lambda *_: None)[0]
        want = next(r for r in saved["results"] if r["trial"] == "T1" and r["condition"] == cond["label"])
        ok = True
        for name, key in ((trial["ours"], "ours_by_rep"), (want["comparator"], "comparator_by_rep")):
            got, then = float(np.mean(again[name]["flags"])), want[key][0]
            same = got == then
            ok &= same
            print(f"{name}: {got:.6f} now, {then:.6f} saved: {'same' if same else 'DIFFERENT'}")
        print("Saved results: commit", saved["provenance"]["commit"][:12], "Python", saved["provenance"]["python"], "numpy", saved["provenance"]["numpy"])
        sys.exit(0 if ok else 1)
    if args.add:
        path = HERE / "results" / "trials.json"
        saved = json.loads(path.read_text())
        trial = next(t for t in TRIALS if t["id"] == args.add)
        print(f"{trial['id']}. {trial['title']}", flush=True)
        added = []
        for cond in trial["conditions"]:
            added += summarise(trial, cond, run_condition(trial, cond, trial["reps"], log=lambda m: print(m, flush=True)))
        results = [r for r in saved["results"] if r["trial"] != args.add] + added
        finish(results)
        prov = saved["provenance"]
        prov.setdefault("amendments", {})[args.add] = {k: v for k, v in provenance(added).items() if k != "amendments"}
        write(results, prov)
        print(table(added))
        return
    results = []
    for trial in TRIALS:
        if args.only and trial["id"] != args.only:
            continue
        print(f"{trial['id']}. {trial['title']}", flush=True)
        for cond in trial["conditions"]:
            per_rep = run_condition(trial, cond, args.reps or trial["reps"], log=lambda m: print(m, flush=True))
            results += summarise(trial, cond, per_rep)
        if not args.only and not args.reps:          # keep what is finished, in case a later trial stops
            (HERE / "results").mkdir(exist_ok=True)
            (HERE / "results" / "trials-partial.json").write_text(json.dumps(results), encoding="utf-8")
    finish(results)
    print(table(results))
    if not args.only and not args.reps:
        prov = provenance(results)
        for t in TRIALS:
            if t.get("family") and any(r["trial"] == t["id"] for r in results):
                prov.setdefault("amendments", {})[t["id"]] = {k: v for k, v in provenance([r for r in results if r["trial"] == t["id"]]).items() if k != "amendments"}
        write(results, prov)
        (HERE / "results" / "trials-partial.json").unlink(missing_ok=True)
        print("checksum", prov["sha256"])


if __name__ == "__main__":
    main()
