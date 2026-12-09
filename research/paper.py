"""Write the draft manuscript, research/paper/PAPER.md, from the saved trial results.

    python research/paper.py

Every number in the draft is read from research/results/trials.json, so the
paper cannot drift from the results. Sections that only the authors can write
(names, affiliations, funding, ethics, interpretation of real-data results) are
marked [AUTHORS]. The structure follows the usual order of a methods paper
(introduction, methods, results, discussion, conclusion) and the ADEMP reporting
items for simulation studies (Morris, White and Crowther, 2019).
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
AMENDMENT = {"T6": "amendment 1", "T7": "amendment 2"}


def pct(x):
    return f"{100 * x:.1f}%"


def pts(x):
    return f"{100 * x:+.1f}"


def ci(r):
    return f"{pts(r['ci'][0])} to {pts(r['ci'][1])} percentage points"


def sentence(r):
    return (f"{r['condition']}: {r.get('ours', 'EpiSphere').replace(', catch-up rule off', ' with the catch-up rule off')} found {pct(r['ours_found'])} and {r['comparator']} {pct(r['comparator_found'])} "
            f"of {r['outbreaks']:,} outbreaks (difference {pts(r['difference'])} points, 95% CI {ci(r)}; "
            f"Holm-corrected McNemar p = {r['p_holm']:.2g}; verdict: {r['verdict']}"
            f"{'' if r['as_hoped'] else ', not the verdict the protocol hoped for'}).")


def short(r) -> str:
    return f"{r['verdict']} against {r['comparator'].split(' (')[0]}, {r['condition'].split(', ')[-1]}"


def evidence(res, every=()) -> dict:
    """Headline figures for the websites. Where a comparison ran under several conditions, the one with the
    smallest advantage for EpiSphere is shown, so that the headline is never the best case."""
    def pick(rows):
        return min(rows, key=lambda r: r["difference"]) if rows else None

    head = []
    t1 = pick([r for r in res if r["trial"] == "T1" and not r["condition"].startswith("0%")])
    if t1:
        head.append({"figure": f"{t1['ours_found']:.0%} vs {t1['comparator_found']:.0%}",
                     "label": f"of outbreaks found when missed weeks' cases arrive late ({t1['condition']}), with and without the catch-up rule. Verdict: {t1['verdict']}."})
    t3 = pick([r for r in res if r["trial"] == "T3" and "half" in r["condition"] and r["comparator"].startswith("Improved Farrington")])
    if t3:
        head.append({"figure": f"{t3['ours_found']:.0%} vs {t3['comparator_found']:.0%}",
                     "label": f"EpiSphere against improved Farrington, the method used by the UK Health Security Agency, with late reports ({t3['condition']}). Verdict: {t3['verdict']}."})
    t4 = pick([r for r in res if r["trial"] == "T4"])
    if t4:
        head.append({"figure": f"{t4['ours_found']:.0%} vs {t4['comparator_found']:.0%}",
                     "label": f"of outbreaks found at health units with one year of reports, borrowing the district's season or not. Verdict: {t4['verdict']}."})
    none = [r for r in res if r["trial"] == "T3" and "no late" in r["condition"] and r["comparator"].startswith(("Improved Farrington", "Seasonal regression"))]
    behind = [r for r in none if r["verdict"] in ("Worse", "Inconclusive")]
    note = (f"When no report was late, EpiSphere with its catch-up rule on was behind or could not be separated from the best methods in "
            f"{len(behind)} of {len(none)} comparisons" + (f" ({'; '.join(short(r) for r in behind)})" if behind else "") + ".")
    reps = max((r["replications"] for r in res if r["trial"] in ("T1", "T3", "T4")), default=0)
    t7 = [r for r in every if r["trial"] == "T7"]
    if t7:
        good = [r for r in t7 if r["verdict"] in ("As good", "Better")]
        note += (f" Set as its own model checks advise, with the rule off, it was as good as or better than them in {len(good)} of {len(t7)}"
                 f" (trial T7, added before it ran).")
    return {"headline": head,
            "intro": (f"Each change was tested against the method it improves on, and EpiSphere against the methods health agencies use, in trials whose rules were written "
                      f"before they ran: {reps} independent repeats, every method held to the same number of false flags, both methods scored on the same outbreaks."),
            "note": note + " The gains come from reading late reports and new units correctly. Simulated reports only.",
            "trials": len(res), "as_hoped": sum(r["as_hoped"] for r in res)}


def main() -> None:
    data = json.loads((HERE / "results" / "trials.json").read_text())
    every, prov = data["results"], data["provenance"]
    amended = set(prov.get("amendments", {}))
    res = [r for r in every if r["trial"] not in amended]          # the main protocol, T1-T5
    by = lambda tid: [r for r in every if r["trial"] == tid]  # noqa: E731
    met = sum(r["as_hoped"] for r in res)
    t3 = by("T3")
    t3_late = [r for r in t3 if "half" in r["condition"]]
    t3_none = [r for r in t3 if "no late" in r["condition"]]
    t1 = by("T1")
    t4 = by("T4")
    t5 = by("T5")
    t2 = by("T2")
    better = [r for r in res if r["verdict"] == "Better"]
    worse = [r for r in res if r["verdict"] in ("Worse", "Inconclusive")]
    best_ours = max((r["ours_found"] for r in t3_late), default=0)

    results_text, section = [], 0
    for tid, title in (("T1", "The catch-up rule"), ("T2", "Leaving catch-up reports out of the baseline"), ("T3", "Comparison with established methods"),
                       ("T4", "Units with little history"), ("T5", "Machine learning"),
                       ("T6", "Amendment 1: a floor on what counts as a past outbreak"), ("T7", "Amendment 2: EpiSphere set as its model checks advise")):
        rows = by(tid)
        if not rows:
            continue
        section += 1
        results_text.append(f"### 3.{section} {title} ({tid})\n")
        results_text += [f"- {sentence(r)}" for r in rows]
        if rows and "nominal" in rows[0]:
            results_text.append("- Share of ordinary weeks above the single-week line at the stated 1% setting: " +
                                "; ".join(f"{r['condition']}: {r['nominal'][0]:.2%} with the change, {r['nominal'][1]:.2%} without"
                                          + (f" (rarest pattern {r['nominal_rarest'][0]:.2%} and {r['nominal_rarest'][1]:.2%})" if r.get("nominal_rarest") else "")
                                          for r in rows) + ".")
        if tid in amended:
            a = prov["amendments"][tid]
            results_text.append(f"- {tid} is {AMENDMENT.get(tid, 'an amendment')} to the protocol, written before it ran; "
                                f"Holm correction within the amendment only. Produced from commit {a['commit'][:12]}; checksum {a['sha256']}.")
        results_text.append("")

    paper = f"""# Detecting disease outbreaks in district surveillance reports with late and missing weeks: a robust seasonal method and its evaluation by simulation

**Draft generated from the trial results. Status: on trial — simulated data only; not yet confirmed on real surveillance data by an external body.**

[AUTHORS: names, affiliations, corresponding author. Africa Public Health Task Force.]

## Abstract

**Background.** District surveillance officers in Africa receive weekly counts from many facilities for many diseases, with seasons, missing weeks and cases from missed weeks sent late. Established outbreak-detection methods were developed for national laboratory data and do not model late cases.

**Methods.** We describe EpiSphere, an open-source method that compares each weekly count with a robust negative-binomial baseline from the same weeks of earlier years, adds a two-weeks-running rule, compares a report that follows silent weeks with all of those weeks together (catch-up rule), and lets a facility with little history borrow the district's season. We evaluated it in a pre-registered simulation study (ADEMP) with {len(res)} pre-specified comparisons, each replicated with fresh seeds, all methods held to 0.6 false flags per unit per year, and paired exact McNemar tests with Holm correction.

**Results.** {met} of {len(res)} comparisons came out as the protocol hoped. {f"With half of missed weeks' cases arriving late ({t3_late[0]['condition'].split(', ')[-1]}), EpiSphere found {pct(t3_late[0]['ours_found'])} of outbreaks, against " + " and ".join(f"{pct(r['comparator_found'])} for {r['comparator'].split(' (')[0].lower().replace('farrington', 'Farrington')}" for r in t3_late[:2] if r['condition'] == t3_late[0]['condition']) + "." if t3_late else ""} {"Borrowing the district's season raised detection in facilities with one year of history from " + pct(t4[0]['comparator_found']) + " to " + pct(t4[0]['ours_found']) + "." if t4 else ""} {"No machine-learning comparator was better than EpiSphere." if t5 and all(r['verdict'] != 'Worse' for r in t5) else ""} {evidence(res, every)["note"].replace(" The gains come from reading late reports and new units correctly. Simulated reports only.", "") if by("T7") else ""}

**Conclusions.** On simulated reports, modelling late cases and borrowing the district's season gave measurable gains at an equal false-flag budget. Evaluation on real surveillance data with partners will follow a protocol frozen before any data are seen (research/PARTNER_TRIAL.md).

## 1. Introduction

[AUTHORS: the burden of epidemic-prone diseases in the African Region, the role of Integrated Disease Surveillance and Response (WHO AFRO, 2019), and the cost of late detection, with sources.]

Prospective outbreak detection compares each new count with what would be expected and raises an alert when the count is improbably high (Unkel et al., 2012). The most widely used methods — EARS (Hutwagner et al., 2003), the Farrington method (Farrington et al., 1996) and its improved version (Noufaily et al., 2013) — were developed for laboratory and syndromic data in high-income settings, where reports are complete and arrive on time. Comparative studies find that performance depends strongly on the data (Bédubourg and Le Strat, 2017). District reports in many African settings differ in three ways: units miss weeks, many send the missed weeks' cases with their next report, and many units and diseases have short histories. A method that reads a catch-up report as one week's count raises false flags; one that cannot use the district's knowledge of the season fails new units.

This paper (i) describes a method designed for these features, (ii) evaluates each design choice against the method without it, and (iii) compares the method with established statistical and machine-learning methods, in a simulation study whose protocol was fixed before it ran.

## 2. Methods

### 2.1 The method

The full specification, with equations, is in METHODS.md, sections 3.1–3.8, and the code in `episphere/detect.py` and `episphere/district.py`. [AUTHORS: copy sections 3.1–3.8 here in final form.]

### 2.2 Design of the simulation study (ADEMP)

**Aims.** The hypotheses of trials T1–T5 in the protocol (`research/TRIALS.md`), and of two amendments written before they ran: T6, a candidate fix for rare diseases found by the model checks, and T7, EpiSphere set as its model checks advise where T3 went against it.

**Data-generating mechanisms.** Weekly counts for seven years per unit (five of history, two of test), for four disease patterns from about 0.4 to 60 cases a week, with a yearly season, a yearly drift of up to ±8%, negative-binomial overdispersion, an old outbreak in the history, 3–15% missing weeks, and a share (0–100%) of missed weeks' cases added to the next report. Two outbreaks were planted in each unit's test years, lasting 4–8 weeks, with peak excess of 2, 4 or 8 usual standard deviations (`episphere/simulate.py`). For T4, districts of 12 units with a shared season and different sizes, four of which started reporting one year before the test years.

**Estimand.** The share of planted outbreaks flagged at least once while still going on, at a false-flag rate of 0.6 per unit per year.

**Methods compared.** EpiSphere; EpiSphere without each change (T1, T2, T4); improved Farrington, a Serfling-type seasonal regression, Farrington (1996) and EARS C2 (T3); gradient-boosted trees, a multi-layer perceptron and an isolation forest (T5). All were implemented from their publications (`research/bakeoff.py`).

**Performance measures.** For each replication, each method's threshold was set on one group of simulated units to give the target false-flag rate over all four patterns, and the share of outbreaks found was measured on a second group. Monte Carlo standard errors are the standard deviation across replications over √R.

### 2.3 Statistical analysis

Paired comparisons used the exact McNemar test on outbreaks found by one method only (McNemar, 1947), pooled over replications, with Holm correction within each family of comparisons (Holm, 1979): the {len(res)} comparisons of the main protocol, and each amendment on its own. The 95% confidence interval for the difference used the t distribution across replications. Verdicts (Better, As good with a −3-point non-inferiority margin, Worse, Inconclusive) followed rules fixed in the protocol.

### 2.4 Assumption checks

The method's assumptions (calibration, false-flag rate, overdispersion, independence, value of the season, late cases, shared season) are tested on each district's own data by the tests in METHODS.md, section 5.

### 2.5 Reproducibility

All code is open source (AGPL-3.0). The results were produced by `python research/trials.py` from commit {prov['commit'][:12]} with Python {prov['python']}, numpy {prov['numpy']}, scipy {prov['scipy']} and scikit-learn {prov['sklearn']}; seeds start at {prov['seed']:,}; the SHA-256 checksum of the results is {prov['sha256']}. The protocol was committed before the results (see the repository history).

## 3. Results

{met} of {len(res)} pre-specified comparisons came out as hoped. Full tables: `research/results/trials.md`.

{chr(10).join(results_text)}
## 4. Discussion

### 4.1 Principal findings

{"Changes that came out Better: " + "; ".join(f"{r['trial']} against {r['comparator']} ({r['condition']})" for r in better) + "." if better else "No change came out Better."} {"Comparisons that did not come out as hoped: " + "; ".join(f"{r['trial']} against {r['comparator']} ({r['condition']}): {r['verdict']}" for r in res if not r['as_hoped']) + "." if met < len(res) else "Every comparison came out as hoped."}

[AUTHORS: interpret. Points to address: the gains come mainly from modelling late cases and borrowing the district's season, not from the core seasonal baseline, which performs like improved Farrington and seasonal regression when no report is late (compare T3 conditions); why machine-learning models had no advantage on these data; what the calibration check revealed (METHODS.md section 5).]

### 4.2 Comparison with other studies

[AUTHORS: relate to Bédubourg and Le Strat (2017), Noufaily et al. (2013), Fricker, Hegler and Dunfee (2008), and studies of surveillance in African districts.]

### 4.3 Strengths and limitations

Strengths: a protocol fixed before the trials; paired comparisons at an equal false-flag budget; one threshold for all disease patterns; open code and one-command reproduction; assumption checks that run on real data.

Limitations: all results are from simulation, whose outbreak shapes and reporting errors may differ from real ones; the catch-up rule cannot tell a catch-up report from an outbreak that began during the silence; units are assessed one at a time, so outbreaks spread thinly over a district may be missed. [AUTHORS: add.]

### 4.4 Implications and next steps

Evaluation on real district reports with known outbreaks, with partners, under the protocol in research/PARTNER_TRIAL.md, frozen before any data are seen: sensitivity against the district's current rule at an equal alarm rate, a reference standard compiled blind to every method, and 85 reference outbreaks for 80% power. [AUTHORS: partners, data, timeline.]

## 5. Conclusion

[AUTHORS: two or three sentences, limited to what the results show.]

## Declarations

- Data and code availability: https://github.com/moseschisunka/EpiSphere (AGPL-3.0). All data are simulated and are regenerated by the code.
- Ethics: not applicable to simulated data. [AUTHORS: confirm; real-data studies will need approval.]
- Funding: [AUTHORS]
- Competing interests: [AUTHORS]
- Author contributions: [AUTHORS]

## References

See METHODS.md, section 10, and research/TRIALS.md.
"""
    (HERE.parent / "episphere" / "evidence.json").write_text(json.dumps(evidence(res, every), indent=1), encoding="utf-8")
    out = HERE / "paper"
    out.mkdir(exist_ok=True)
    (out / "PAPER.md").write_text(paper, encoding="utf-8")
    print("wrote", out / "PAPER.md")


if __name__ == "__main__":
    main()
