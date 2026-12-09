"""Partner trial: EpiSphere and established methods on a partner's own weekly reports, scored against outbreaks the partner recorded.

    pip install numpy scipy
    python research/partner.py --reports reports.csv --outbreaks outbreaks.csv --evaluate-from 2025W01 --out research/partner/SITE
    python research/partner.py --rehearse --out /tmp/rehearsal      # the whole analysis on simulated reports, to practise

This is the analysis of the partner trial protocol, research/PARTNER_TRIAL.md. It was
written, tested and committed before any partner's reports were seen, and it is
run unchanged on each partner's data. A change after that is a protocol deviation
and is listed in the protocol, with its reason.

Inputs
  reports.csv    weekly counts in any layout EpiSphere reads (unit, disease, week, cases).
                 A blank cell is "no report", never zero.
  outbreaks.csv  the reference standard, one row per outbreak, written by the partner's
                 review panel without seeing any method's output:
                 unit, disease, first_week, last_week, recognised_week, source
                 (recognised_week: the week the district first acted on it; may be blank).

Design, in one paragraph
  The weeks before --evaluate-from are the calibration period, the rest the evaluation
  period. On the calibration period only, EpiSphere's model check for late cases
  decides the catch-up setting, and each method's strictness is set so that it raises
  as many alarms outside reference outbreaks as EpiSphere does at its stated 1-in-100
  line (an equal alarm budget). The evaluation period is then scored once: the share of
  reference outbreaks each method flags while they are going on (sensitivity), how
  early, how many alarms it raises outside outbreaks, and what share of its alarms fall
  in an outbreak (positive predictive value). Every method only ever sees weeks up to
  the one it judges.

Output
  results.json and results.md: totals only, safe to publish once the partner agrees.
  detail.csv: one row per reference outbreak, with unit and disease names. It stays with
  the partner unless they decide otherwise.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import platform
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from statistics import median
from types import SimpleNamespace
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import bakeoff as B  # noqa: E402
from trials import holm, mcnemar  # noqa: E402

from episphere import checks, ingest, review, weeks  # noqa: E402
from episphere.detect import METHOD_VERSION, Settings, scores  # noqa: E402
from episphere.store import Store  # noqa: E402

CALIBRATION_WEEKS = 104      # the two years before evaluation set each method's strictness
AFTER = 2                    # weeks after an outbreak counted neither as hit nor as false alarm
BUDGETS = (0.5, 1.0, 2.0)    # sensitivity analysis: the alarm budget as a multiple of EpiSphere's own
MARGIN = 0.10                # non-inferiority margin, in proportion of outbreaks found
BOOT = 2000                  # bootstrap resamples, by unit
SEED = 20261209

PRIMARY = "Common district rule (mean + 2 SD of the last 8 weeks)"
EPISPHERE = "EpiSphere"
COMPARATORS = {
    PRIMARY: B.mean_2sd,
    "Improved Farrington (Noufaily et al., 2013)": B.improved_farrington,
    "Seasonal regression (Serfling type)": B.seasonal_regression,
    "Farrington (1996)": B.farrington,
    "EARS C2": B.ears_c2,
}


# ------------------------------------------------------------------ reading
def read_outbreaks(text: str) -> List[dict]:
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    out = []
    for i, r in enumerate(rows, start=2):
        r = {k.strip().casefold().replace(" ", "_"): (v or "").strip() for k, v in r.items() if k}
        try:
            first, last = weeks.parse(r["first_week"]), weeks.parse(r["last_week"])
            recognised = weeks.parse(r["recognised_week"]) if r.get("recognised_week") else None
        except (KeyError, ValueError) as e:
            raise SystemExit(f"outbreaks file, line {i}: {e}")
        if last < first:
            raise SystemExit(f"outbreaks file, line {i}: last_week is before first_week")
        out.append({"unit": r["unit"], "disease": r["disease"], "first": first, "last": last, "recognised": recognised, "source": r.get("source", "")})
    return out


def load(reports: str) -> Tuple[Store, Path]:
    parsed = ingest.parse(reports)
    if parsed.problem:
        raise SystemExit(f"reports file: {parsed.problem}")
    if parsed.error_count:
        raise SystemExit(f"reports file: {parsed.error_count} rows could not be read, e.g. line {parsed.errors[0][0]}: {parsed.errors[0][1]}")
    folder = Path(tempfile.mkdtemp(prefix="episphere-partner-"))
    store = Store(str(folder / "reports.db"))
    ingest.apply(store, parsed.rows, "partner reports")
    return store, folder


# ----------------------------------------------------------------- methods
@contextmanager
def window(t0: int, n: int):
    """The established methods score weeks t0..n-1 of a series; set the window they read."""
    saved = B.T0, B.N, B.TEST_WEEKS
    B.T0, B.N, B.TEST_WEEKS = t0, n, n - t0
    try:
        yield
    finally:
        B.T0, B.N, B.TEST_WEEKS = saved


def score_all(counts: List[Optional[int]], t0: int, settings: Settings, district) -> Dict[str, np.ndarray]:
    """Each method's evidence for weeks t0 onwards, on its own scale; -inf where it cannot flag."""
    out = {EPISPHERE: np.array(scores(counts, t0, settings, district=district))}
    series = SimpleNamespace(counts=counts, outbreaks=[])
    with window(t0, len(counts)):
        for name, method in COMPARATORS.items():
            out[name] = np.asarray(method(series), dtype=float)
    return out


def choose_setting(store: Store, last_calibration_week: int) -> Tuple[Settings, str]:
    """The catch-up rule, chosen by the model check for late cases on the calibration period only (protocol 6.3)."""
    report = checks.run(store, last_calibration_week, Settings(catch_up=True))
    late = next(c for c in report.checks if c.key == "late")
    on = late.verdict != checks.AGAINST
    return Settings(catch_up=on), f"{late.verdict}: {late.result} Catch-up rule {'on' if on else 'off'}."


# ---------------------------------------------------------------- analysis
def analyse(store: Store, outbreaks: List[dict], evaluate_from: int) -> dict:
    last_week = store.week_range()[1]
    settings, why = choose_setting(store, evaluate_from - 1)
    start_cal = evaluate_from - CALIBRATION_WEEKS
    any_case = {d["id"] for d in store.diseases() if d["any_case"]}

    by_pair: Dict[Tuple[int, int], List[dict]] = {}
    unknown = []
    for o in outbreaks:
        uid, did = store.unit_id(o["unit"], create=False), store.disease_id(o["disease"], create=False)
        if uid is None or did is None:
            unknown.append(o)
            continue
        by_pair.setdefault((uid, did), []).append(o)

    series = []        # (uid, did, weeks scored, {method: scores}, outbreaks)
    for did, (district, units) in review.districts(store, last_week, settings).items():
        if did in any_case:
            continue
        for uid, (start, counts) in units.items():
            t0 = max(start_cal - start, 0)
            if t0 >= len(counts):
                continue
            sc = score_all(counts, t0, settings, district.provider(uid))
            weeks_scored = list(range(start + t0, start + len(counts)))
            reported = [counts[w - start] is not None for w in weeks_scored]
            series.append({"unit": uid, "disease": did, "weeks": weeks_scored, "reported": reported, "scores": sc,
                           "outbreaks": by_pair.get((uid, did), [])})

    def busy(s) -> set:
        out = set()
        for o in s["outbreaks"]:
            out.update(range(o["first"], o["last"] + AFTER + 1))
        return out

    def calm_scores(name: str, period: Callable[[int], bool]) -> Tuple[np.ndarray, float]:
        vals, unit_years = [], 0.0
        for s in series:
            b = busy(s)
            keep = [i for i, w in enumerate(s["weeks"]) if period(w) and w not in b and s["reported"][i]]
            vals.append(s["scores"][name][keep])
            unit_years += len(keep) / 52
        return (np.concatenate(vals) if vals else np.array([])), unit_years

    calibration = lambda w: start_cal <= w < evaluate_from      # noqa: E731
    evaluation = lambda w: w >= evaluate_from                    # noqa: E731

    def budget_in(period) -> float:
        """How often EpiSphere, at its stated 1-in-100 line, alarms outside reference outbreaks in a period, per unit-year."""
        calm, years = calm_scores(EPISPHERE, period)
        return float((calm >= B.Z01).sum() / years) if years else float("nan")

    def cut_for(name: str, alarms_per_unit_year: float, period) -> float:
        vals, years = calm_scores(name, period)
        allowed = int(round(alarms_per_unit_year * years))
        ordered = np.sort(vals[np.isfinite(vals)])[::-1]
        if allowed <= 0 or len(ordered) == 0:
            return float("inf")
        if allowed >= len(ordered):
            return float(ordered[-1])
        return float((ordered[allowed - 1] + ordered[allowed]) / 2)

    def score(name: str, cut: float) -> dict:
        hits, early, delays, leads, rows = [], [], [], [], []
        false = calm_weeks = alarms = in_outbreak = 0
        for s in series:
            on = s["scores"][name] >= cut
            b = busy(s)
            for i, w in enumerate(s["weeks"]):
                if not evaluation(w) or not s["reported"][i]:
                    continue
                if on[i]:
                    alarms += 1
                    in_outbreak += w in b
                if w not in b:
                    calm_weeks += 1
                    false += bool(on[i])
            for o in s["outbreaks"]:
                if o["first"] < evaluate_from:
                    continue
                flagged = [w for i, w in enumerate(s["weeks"]) if o["first"] <= w <= o["last"] and on[i]]
                hit = bool(flagged)
                hits.append(hit)
                if hit:
                    delays.append(flagged[0] - o["first"] + 1)
                if o["recognised"] is not None:
                    before = hit and flagged[0] <= o["recognised"]
                    early.append(before)
                    if hit:
                        leads.append(o["recognised"] - flagged[0])
                rows.append({"unit": s["unit"], "disease": s["disease"], "first": o["first"], "found": hit,
                             "first_flag": flagged[0] if hit else None})
        n = len(hits)
        return {"found": sum(hits), "outbreaks": n, "sensitivity": sum(hits) / n if n else None,
                "ci": list(B.wilson(sum(hits), n)) if n else None, "hits": hits,
                "median_weeks_to_flag": median(delays) if delays else None,
                "flagged_by_recognition": (sum(early) / len(early)) if early else None, "with_recognition_week": len(early),
                "median_lead_over_recognition": median(leads) if leads else None,
                "false_alarms_per_unit_year": 52 * false / calm_weeks if calm_weeks else None,
                "ppv": in_outbreak / alarms if alarms else None, "alarms": alarms, "rows": rows}

    names = [EPISPHERE, *COMPARATORS]
    budgets = {"matched": budget_in(evaluation), "prospective": budget_in(calibration)}
    results: Dict[str, Dict[float, Dict[str, dict]]] = {}
    for basis, period in (("matched", evaluation), ("prospective", calibration)):
        results[basis] = {}
        for multiple in (BUDGETS if basis == "matched" else (1.0,)):
            cuts = {name: (B.Z01 if (name == EPISPHERE and multiple == 1.0) else cut_for(name, budgets[basis] * multiple, period)) for name in names}
            results[basis][multiple] = {name: {**score(name, cuts[name]), "cut": cuts[name]} for name in names}

    return {"setting": {"catch_up": settings.catch_up, "why": why}, "budgets": budgets, "evaluate_from": weeks.code(evaluate_from),
            "calibration_from": weeks.code(start_cal), "last_week": weeks.code(last_week), "series": len(series),
            "units": len({s["unit"] for s in series}), "diseases": len({s["disease"] for s in series}),
            "unmatched_outbreaks": len(unknown), "results": results,
            "comparisons": {basis: compare(results[basis][1.0]) for basis in results}}


def compare(main: Dict[str, dict]) -> List[dict]:
    """EpiSphere against each comparator on the same outbreaks: the primary test alone, the others Holm-corrected together."""
    ours = main[EPISPHERE]
    unit_of = [r["unit"] for r in ours["rows"]]
    out = []
    for name in COMPARATORS:
        theirs = main[name]
        b = sum(o and not t for o, t in zip(ours["hits"], theirs["hits"]))
        c = sum(t and not o for o, t in zip(ours["hits"], theirs["hits"]))
        diff = (ours["found"] - theirs["found"]) / ours["outbreaks"] if ours["outbreaks"] else None
        out.append({"comparator": name, "only_ours": b, "only_comparator": c, "difference": diff,
                    "ci": bootstrap(ours["hits"], theirs["hits"], unit_of), "p": mcnemar(b, c)})
    secondary = [c for c in out if c["comparator"] != PRIMARY]
    for c, p in zip(secondary, holm([c["p"] for c in secondary])):
        c["p_holm"] = p
    for c in out:
        c.setdefault("p_holm", c["p"])           # the primary comparison is a single pre-specified test
        c["verdict"] = verdict(c)
    return out


def bootstrap(ours: List[bool], theirs: List[bool], units: List[int]) -> Optional[List[float]]:
    """95% percentile interval for the difference in sensitivity, resampling units (outbreaks in one unit are not independent)."""
    if not ours:
        return None
    rng = np.random.default_rng(SEED)
    groups: Dict[int, List[int]] = {}
    for i, u in enumerate(units):
        groups.setdefault(u, []).append(i)
    keys = list(groups)
    o, t = np.array(ours, dtype=float), np.array(theirs, dtype=float)
    diffs = []
    for _ in range(BOOT):
        idx = np.concatenate([groups[k] for k in rng.choice(keys, size=len(keys), replace=True)])
        diffs.append(o[idx].mean() - t[idx].mean())
    return [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))]


def verdict(c: dict) -> str:
    """Rules fixed in the protocol (section 8.3)."""
    if c["difference"] is None or c["ci"] is None:
        return "Not enough outbreaks"
    lo, hi = c["ci"]
    if c["difference"] > 0 and c["p_holm"] < 0.05 and lo > 0:
        return "Better"
    if hi < 0 and c["p_holm"] < 0.05:
        return "Worse"
    if lo > -MARGIN:
        return "As good"
    return "Inconclusive"


def outbreaks_needed(p_ours_only: float, p_theirs_only: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Outbreaks needed for a paired comparison of sensitivity with McNemar's test (Connor, 1987)."""
    from math import ceil, sqrt
    from statistics import NormalDist
    za, zb = NormalDist().inv_cdf(1 - alpha / 2), NormalDist().inv_cdf(power)
    disc, diff = p_ours_only + p_theirs_only, p_ours_only - p_theirs_only
    return ceil((za * sqrt(disc) + zb * sqrt(disc - diff ** 2)) ** 2 / diff ** 2)


# ------------------------------------------------------------------ output
def provenance(files: Dict[str, bytes]) -> dict:
    def version(mod):
        try:
            return __import__(mod).__version__
        except Exception:
            return "not installed"
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip() or "unknown"
        dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "episphere", "research/partner.py", "research/bakeoff.py"],
                                    cwd=HERE.parent, capture_output=True, text=True).stdout.strip())
    except Exception:
        commit, dirty = "unknown", True
    return {"commit": commit, "uncommitted_changes": dirty, "method_version": METHOD_VERSION, "python": platform.python_version(),
            "numpy": version("numpy"), "scipy": version("scipy"),
            "inputs_sha256": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}


def pct(x: Optional[float]) -> str:
    return "—" if x is None else f"{100 * x:.1f}%"


def report(r: dict, prov: dict, site: str) -> str:
    def outcomes(main: Dict[str, dict]) -> List[str]:
        out = ["| Method | Outbreaks found (95% CI) | Flagged by the week the district acted | Median weeks to first flag | Alarms per unit-year outside outbreaks | Share of alarms in an outbreak |",
               "|---|---|---|---|---|---|"]
        for name, m in main.items():
            ci = f"{pct(m['ci'][0])} to {pct(m['ci'][1])}" if m["ci"] else "—"
            weeks_to = "—" if m["median_weeks_to_flag"] is None else f"{m['median_weeks_to_flag']:g}"
            false = "—" if m["false_alarms_per_unit_year"] is None else f"{m['false_alarms_per_unit_year']:.2f}"
            out.append(f"| {name} | {m['found']} of {m['outbreaks']}, {pct(m['sensitivity'])} ({ci}) | {pct(m['flagged_by_recognition'])} of {m['with_recognition_week']} | "
                       f"{weeks_to} | {false} | {pct(m['ppv'])} |")
        return out

    def paired(rows: List[dict]) -> List[str]:
        out = ["| Comparator | Found only by EpiSphere / only by comparator | Difference, points (95% CI, bootstrap by unit) | p | Verdict |", "|---|---|---|---|---|"]
        for c in rows:
            d = "—" if c["difference"] is None else f"{100 * c['difference']:+.1f}"
            ci = "—" if c["ci"] is None else f"{100 * c['ci'][0]:+.1f} to {100 * c['ci'][1]:+.1f}"
            tag = " (primary)" if c["comparator"] == PRIMARY else ""
            out.append(f"| {c['comparator']}{tag} | {c['only_ours']} / {c['only_comparator']} | {d} ({ci}) | {c['p_holm']:.2g} | **{c['verdict']}** |")
        return out

    lines = [f"# Partner trial results: {site}", "",
             "Protocol: research/PARTNER_TRIAL.md. Analysis: research/partner.py.", "",
             f"Evaluation period {r['evaluate_from']} to {r['last_week']}; calibration period from {r['calibration_from']}. "
             f"{r['units']} units, {r['diseases']} diseases, {r['series']} unit-disease series. "
             f"Reference outbreaks not matched to any series: {r['unmatched_outbreaks']}.", "",
             f"Catch-up rule, chosen on the calibration period: {r['setting']['why']}", "",
             "## 1. Primary analysis: every method at the same alarm rate in the evaluation period", "",
             f"Each method's strictness is set so that it raises {r['budgets']['matched']:.2f} alarms per unit-disease per year outside "
             "reference outbreaks: the rate EpiSphere gives at its stated 1-in-100 line.", "",
             *outcomes(r["results"]["matched"][1.0]), "", *paired(r["comparisons"]["matched"]), "",
             "## 2. Secondary analysis: strictness set on the calibration period, as it would be in use", "",
             f"Each method's strictness is set on the calibration period to {r['budgets']['prospective']:.2f} alarms per unit-disease per year, "
             "EpiSphere's rate there, and then used unchanged in the evaluation period. Alarm rates can drift between periods, so they are shown.", "",
             *outcomes(r["results"]["prospective"][1.0]), "", *paired(r["comparisons"]["prospective"]), "",
             "## 3. Sensitivity analysis: other alarm rates (as in section 1)", "",
             "| Method | " + " | ".join(f"{m:g}× the rate" for m in BUDGETS) + " |", "|---|" + "---|" * len(BUDGETS)]
    for name in r["results"]["matched"][1.0]:
        lines.append(f"| {name} | " + " | ".join(pct(r["results"]["matched"][m][name]["sensitivity"]) for m in BUDGETS) + " |")
    lines += ["", f"Produced from commit {prov['commit'][:12]}{' with uncommitted changes' if prov['uncommitted_changes'] else ''}, "
              f"EpiSphere method {prov['method_version']}, Python {prov['python']}, numpy {prov['numpy']}, scipy {prov['scipy']}. "
              "Inputs (SHA-256): " + ", ".join(f"{k} `{v[:16]}`" for k, v in prov["inputs_sha256"].items()) + "."]
    return "\n".join(lines) + "\n"


def write(r: dict, prov: dict, out: Path, site: str, names: Dict[Tuple[str, int], str]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    public = {k: v for k, v in r.items() if k != "results"}
    public["results"] = {basis: {str(m): {name: {k: v for k, v in res.items() if k not in ("hits", "rows")} for name, res in by.items()}
                                 for m, by in per.items()} for basis, per in r["results"].items()}
    (out / "results.json").write_text(json.dumps({"provenance": prov, **public}, indent=1, default=str), encoding="utf-8")
    (out / "results.md").write_text(report(r, prov, site), encoding="utf-8")
    main = r["results"]["matched"][1.0]
    with open(out / "detail.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["unit", "disease", "first_week", *[f"{n}: first flag" for n in main]])
        for group in zip(*[main[n]["rows"] for n in main]):
            first = group[0]
            w.writerow([names[("unit", first["unit"])], names[("disease", first["disease"])], weeks.code(first["first"]),
                        *[weeks.code(g["first_flag"]) if g["found"] else "" for g in group]])


# ---------------------------------------------------------------- rehearsal
def rehearsal_data() -> Tuple[str, str, int]:
    """Simulated reports and a reference standard made from the planted outbreaks, in the partner file formats.
    Each unit reports one disease, so that a week with no number is a week with no report, as in a real district."""
    from episphere.simulate import SCENARIOS, make_series
    base = weeks.parse("2019-W01")
    reports, outbreaks = ["unit,disease,week,cases"], ["unit,disease,first_week,last_week,recognised_week,source"]
    for d, sc in enumerate(SCENARIOS[:3]):
        for u in range(12):
            s = make_series(sc, seed=9_000_000 + 100 * d + u, late=0.5)
            for i, c in enumerate(s.counts):
                reports.append(f"Unit {d + 1}{u + 1:02d},Disease {d + 1},{weeks.code(base + i)},{'' if c is None else c}")
            for first, last, _ in s.outbreaks:
                outbreaks.append(f"Unit {d + 1}{u + 1:02d},Disease {d + 1},{weeks.code(base + first)},{weeks.code(base + last)},"
                                 f"{weeks.code(base + min(last, first + 3))},simulated")
    return "\n".join(reports) + "\n", "\n".join(outbreaks) + "\n", base + B.T0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reports")
    ap.add_argument("--outbreaks")
    ap.add_argument("--evaluate-from", help="first week of the evaluation period, e.g. 2025W01")
    ap.add_argument("--site", default="partner site", help="the name used in the report's title")
    ap.add_argument("--out", required=True)
    ap.add_argument("--rehearse", action="store_true", help="run on simulated reports instead")
    args = ap.parse_args()
    if args.rehearse:
        reports, outbreaks, start = rehearsal_data()
        site = "rehearsal on simulated reports"
    else:
        if not (args.reports and args.outbreaks and args.evaluate_from):
            ap.error("--reports, --outbreaks and --evaluate-from are needed (or --rehearse)")
        reports = Path(args.reports).read_text(encoding="utf-8-sig")
        outbreaks = Path(args.outbreaks).read_text(encoding="utf-8-sig")
        start, site = weeks.parse(args.evaluate_from), args.site
    store, _ = load(reports)
    r = analyse(store, read_outbreaks(outbreaks), start)
    names = {**{("unit", u["id"]): u["name"] for u in store.units()}, **{("disease", d["id"]): d["name"] for d in store.diseases()}}
    prov = provenance({"reports": reports.encode("utf-8"), "outbreaks": outbreaks.encode("utf-8")})
    write(r, prov, Path(args.out), site, names)
    print(report(r, prov, site))


if __name__ == "__main__":
    main()
