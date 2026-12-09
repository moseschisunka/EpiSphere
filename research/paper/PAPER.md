# Detecting disease outbreaks in district surveillance reports with late and missing weeks: a robust seasonal method and its evaluation by simulation

**Draft generated from the trial results. Status: on trial — simulated data only; not yet confirmed on real surveillance data by an external body.**

[AUTHORS: names, affiliations, corresponding author. Africa Public Health Task Force.]

## Abstract

**Background.** District surveillance officers in Africa receive weekly counts from many facilities for many diseases, with seasons, missing weeks and cases from missed weeks sent late. Established outbreak-detection methods were developed for national laboratory data and do not model late cases.

**Methods.** We describe EpiSphere, an open-source method that compares each weekly count with a robust negative-binomial baseline from the same weeks of earlier years, adds a two-weeks-running rule, compares a report that follows silent weeks with all of those weeks together (catch-up rule), and lets a facility with little history borrow the district's season. We evaluated it in a pre-registered simulation study (ADEMP) with 27 pre-specified comparisons, each replicated with fresh seeds, all methods held to 0.6 false flags per unit per year, and paired exact McNemar tests with Holm correction.

**Results.** 25 of 27 comparisons came out as the protocol hoped. With half of missed weeks' cases arriving late (3% of weeks missing), EpiSphere found 87.1% of outbreaks, against 79.4% for improved Farrington and 81.4% for seasonal regression. Borrowing the district's season raised detection in facilities with one year of history from 56.1% to 80.5%. No machine-learning comparator was better than EpiSphere. When no report was late, EpiSphere with its catch-up rule on was behind or could not be separated from the best methods in 2 of 4 comparisons (Inconclusive against Improved Farrington, 15% of weeks missing; Worse against Seasonal regression, 15% of weeks missing). Set as its own model checks advise, with the rule off, it was as good as or better than them in 4 of 4 (trial T7, added before it ran).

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

Paired comparisons used the exact McNemar test on outbreaks found by one method only (McNemar, 1947), pooled over replications, with Holm correction within each family of comparisons (Holm, 1979): the 27 comparisons of the main protocol, and each amendment on its own. The 95% confidence interval for the difference used the t distribution across replications. Verdicts (Better, As good with a −3-point non-inferiority margin, Worse, Inconclusive) followed rules fixed in the protocol.

### 2.4 Assumption checks

The method's assumptions (calibration, false-flag rate, overdispersion, independence, value of the season, late cases, shared season) are tested on each district's own data by the tests in METHODS.md, section 5.

### 2.5 Reproducibility

All code is open source (AGPL-3.0). The results were produced by `python research/trials.py` from commit f6d03963dfdd with Python 3.13.18, numpy 2.5.5, scipy 1.18.1 and scikit-learn 1.9.1; seeds start at 1,000,000; the SHA-256 checksum of the results is 66d83e4f0df34e722ef85da282e56a6434765b042806f208d5112e0f565e06da. The protocol was committed before the results (see the repository history).

## 3. Results

25 of 27 pre-specified comparisons came out as hoped. Full tables: `research/results/trials.md`.

### 3.1 The catch-up rule (T1)

- 0% of missed weeks' cases carried: EpiSphere found 85.0% and EpiSphere without the catch-up rule 86.7% of 2,000 outbreaks (difference -1.8 points, 95% CI -2.3 to -1.2 percentage points; Holm-corrected McNemar p = 7.8e-05; verdict: As good).
- 25% of missed weeks' cases carried: EpiSphere found 85.8% and EpiSphere without the catch-up rule 82.8% of 2,000 outbreaks (difference +3.0 points, 95% CI +1.9 to +4.1 percentage points; Holm-corrected McNemar p = 1.2e-07; verdict: Better).
- 50% of missed weeks' cases carried: EpiSphere found 86.8% and EpiSphere without the catch-up rule 78.9% of 2,000 outbreaks (difference +7.9 points, 95% CI +6.5 to +9.4 percentage points; Holm-corrected McNemar p = 1.4e-29; verdict: Better).
- 75% of missed weeks' cases carried: EpiSphere found 87.6% and EpiSphere without the catch-up rule 76.6% of 2,000 outbreaks (difference +10.9 points, 95% CI +8.8 to +13.1 percentage points; Holm-corrected McNemar p = 1e-43; verdict: Better).
- 100% of missed weeks' cases carried: EpiSphere found 88.0% and EpiSphere without the catch-up rule 75.5% of 2,000 outbreaks (difference +12.5 points, 95% CI +10.6 to +14.4 percentage points; Holm-corrected McNemar p = 7.2e-50; verdict: Better).

### 3.2 Leaving catch-up reports out of the baseline (T2)

- 50% of missed weeks' cases carried: EpiSphere found 86.8% and EpiSphere learning from every report 86.3% of 2,000 outbreaks (difference +0.5 points, 95% CI -0.6 to +1.6 percentage points; Holm-corrected McNemar p = 0.52; verdict: As good).
- 100% of missed weeks' cases carried: EpiSphere found 88.0% and EpiSphere learning from every report 86.3% of 2,000 outbreaks (difference +1.7 points, 95% CI +0.8 to +2.5 percentage points; Holm-corrected McNemar p = 0.0031; verdict: Better).
- Share of ordinary weeks above the single-week line at the stated 1% setting: 50% of missed weeks' cases carried: 1.06% with the change, 0.65% without; 100% of missed weeks' cases carried: 1.13% with the change, 0.55% without.

### 3.3 Comparison with established methods (T3)

- no late reports, 3% of weeks missing: EpiSphere found 86.8% and Improved Farrington (Noufaily et al., 2013) 84.8% of 2,000 outbreaks (difference +2.0 points, 95% CI +0.3 to +3.6 percentage points; Holm-corrected McNemar p = 0.023; verdict: Better).
- no late reports, 3% of weeks missing: EpiSphere found 86.8% and Seasonal regression (Serfling type) 86.4% of 2,000 outbreaks (difference +0.4 points, 95% CI -2.0 to +2.8 percentage points; Holm-corrected McNemar p = 0.63; verdict: As good).
- no late reports, 3% of weeks missing: EpiSphere found 86.8% and Farrington (1996) 76.2% of 2,000 outbreaks (difference +10.7 points, 95% CI +8.6 to +12.7 percentage points; Holm-corrected McNemar p = 5.7e-36; verdict: Better).
- no late reports, 3% of weeks missing: EpiSphere found 86.8% and EARS C2 61.3% of 2,000 outbreaks (difference +25.5 points, 95% CI +22.8 to +28.2 percentage points; Holm-corrected McNemar p = 1e-106; verdict: Better).
- no late reports, 15% of weeks missing: EpiSphere found 82.0% and Improved Farrington (Noufaily et al., 2013) 83.4% of 2,000 outbreaks (difference -1.4 points, 95% CI -3.6 to +0.7 percentage points; Holm-corrected McNemar p = 0.18; verdict: Inconclusive, not the verdict the protocol hoped for).
- no late reports, 15% of weeks missing: EpiSphere found 82.0% and Seasonal regression (Serfling type) 85.2% of 2,000 outbreaks (difference -3.3 points, 95% CI -6.3 to -0.3 percentage points; Holm-corrected McNemar p = 0.00031; verdict: Worse, not the verdict the protocol hoped for).
- no late reports, 15% of weeks missing: EpiSphere found 82.0% and Farrington (1996) 73.9% of 2,000 outbreaks (difference +8.0 points, 95% CI +6.1 to +9.9 percentage points; Holm-corrected McNemar p = 1.1e-17; verdict: Better).
- no late reports, 15% of weeks missing: EpiSphere found 82.0% and EARS C2 57.9% of 2,000 outbreaks (difference +24.1 points, 95% CI +21.2 to +27.0 percentage points; Holm-corrected McNemar p = 6e-93; verdict: Better).
- half of missed weeks carried, 3% of weeks missing: EpiSphere found 87.1% and Improved Farrington (Noufaily et al., 2013) 79.4% of 2,000 outbreaks (difference +7.7 points, 95% CI +4.9 to +10.5 percentage points; Holm-corrected McNemar p = 1.4e-22; verdict: Better).
- half of missed weeks carried, 3% of weeks missing: EpiSphere found 87.1% and Seasonal regression (Serfling type) 81.4% of 2,000 outbreaks (difference +5.6 points, 95% CI +2.9 to +8.4 percentage points; Holm-corrected McNemar p = 4.8e-13; verdict: Better).
- half of missed weeks carried, 3% of weeks missing: EpiSphere found 87.1% and Farrington (1996) 70.9% of 2,000 outbreaks (difference +16.2 points, 95% CI +12.9 to +19.4 percentage points; Holm-corrected McNemar p = 2.8e-67; verdict: Better).
- half of missed weeks carried, 3% of weeks missing: EpiSphere found 87.1% and EARS C2 58.7% of 2,000 outbreaks (difference +28.4 points, 95% CI +25.9 to +30.8 percentage points; Holm-corrected McNemar p = 2.5e-123; verdict: Better).
- half of missed weeks carried, 15% of weeks missing: EpiSphere found 84.5% and Improved Farrington (Noufaily et al., 2013) 61.6% of 2,000 outbreaks (difference +22.9 points, 95% CI +20.0 to +25.7 percentage points; Holm-corrected McNemar p = 1.8e-93; verdict: Better).
- half of missed weeks carried, 15% of weeks missing: EpiSphere found 84.5% and Seasonal regression (Serfling type) 65.9% of 2,000 outbreaks (difference +18.6 points, 95% CI +16.4 to +20.8 percentage points; Holm-corrected McNemar p = 2e-66; verdict: Better).
- half of missed weeks carried, 15% of weeks missing: EpiSphere found 84.5% and Farrington (1996) 54.7% of 2,000 outbreaks (difference +29.8 points, 95% CI +26.2 to +33.3 percentage points; Holm-corrected McNemar p = 2.3e-131; verdict: Better).
- half of missed weeks carried, 15% of weeks missing: EpiSphere found 84.5% and EARS C2 49.3% of 2,000 outbreaks (difference +35.1 points, 95% CI +31.7 to +38.5 percentage points; Holm-corrected McNemar p = 6.4e-165; verdict: Better).

### 3.4 Units with little history (T4)

- districts of 12 units, 4 of them new: EpiSphere with the district's season found 80.5% and EpiSphere on the unit alone 56.1% of 1,680 outbreaks (difference +24.3 points, 95% CI +20.9 to +27.8 percentage points; Holm-corrected McNemar p = 2.7e-101; verdict: Better).

### 3.5 Machine learning (T5)

- half of missed weeks carried, 8% of weeks missing: EpiSphere found 87.8% and Gradient-boosted trees (machine learning) 68.7% of 600 outbreaks (difference +19.2 points, 95% CI +12.3 to +26.0 percentage points; Holm-corrected McNemar p = 2.5e-23; verdict: Better).
- half of missed weeks carried, 8% of weeks missing: EpiSphere found 87.8% and Neural network (machine learning) 69.5% of 600 outbreaks (difference +18.3 points, 95% CI +12.7 to +23.9 percentage points; Holm-corrected McNemar p = 3.7e-22; verdict: Better).
- half of missed weeks carried, 8% of weeks missing: EpiSphere found 87.8% and Isolation forest (machine learning) 68.8% of 600 outbreaks (difference +19.0 points, 95% CI +16.5 to +21.5 percentage points; Holm-corrected McNemar p = 4.2e-23; verdict: Better).

### 3.6 Amendment 1: a floor on what counts as a past outbreak (T6)

- no late reports, 8% of weeks missing: EpiSphere with the outlier floor found 83.0% and EpiSphere 85.0% of 2,000 outbreaks (difference -1.9 points, 95% CI -2.4 to -1.4 percentage points; Holm-corrected McNemar p = 5.1e-07; verdict: As good).
- half of missed weeks carried, 8% of weeks missing: EpiSphere with the outlier floor found 84.7% and EpiSphere 86.8% of 2,000 outbreaks (difference -2.1 points, 95% CI -2.9 to -1.3 percentage points; Holm-corrected McNemar p = 5.1e-07; verdict: As good).
- Share of ordinary weeks above the single-week line at the stated 1% setting: no late reports, 8% of weeks missing: 0.88% with the change, 0.98% without (rarest pattern 0.40% and 0.81%); half of missed weeks carried, 8% of weeks missing: 0.94% with the change, 1.06% without (rarest pattern 0.43% and 0.92%).
- T6 is amendment 1 to the protocol, written before it ran; Holm correction within the amendment only. Produced from commit 1048213df604; checksum ad9c484135b6d8e626c6dfaeab1e93654582f7d8b3bd9bd20a1eccacbe4cc677.

### 3.7 Amendment 2: EpiSphere set as its model checks advise (T7)

- no late reports, 3% of weeks missing: EpiSphere with the catch-up rule off found 86.5% and Improved Farrington (Noufaily et al., 2013) 84.4% of 2,000 outbreaks (difference +2.2 points, 95% CI -0.2 to +4.6 percentage points; Holm-corrected McNemar p = 0.0039; verdict: Better).
- no late reports, 3% of weeks missing: EpiSphere with the catch-up rule off found 86.5% and Seasonal regression (Serfling type) 86.7% of 2,000 outbreaks (difference -0.1 points, 95% CI -2.1 to +1.9 percentage points; Holm-corrected McNemar p = 0.94; verdict: As good).
- no late reports, 15% of weeks missing: EpiSphere with the catch-up rule off found 85.0% and Improved Farrington (Noufaily et al., 2013) 83.5% of 2,000 outbreaks (difference +1.5 points, 95% CI -0.9 to +4.0 percentage points; Holm-corrected McNemar p = 0.065; verdict: As good).
- no late reports, 15% of weeks missing: EpiSphere with the catch-up rule off found 85.0% and Seasonal regression (Serfling type) 85.8% of 2,000 outbreaks (difference -0.8 points, 95% CI -2.7 to +1.1 percentage points; Holm-corrected McNemar p = 0.54; verdict: As good).
- T7 is amendment 2 to the protocol, written before it ran; Holm correction within the amendment only. Produced from commit ef5ca178f4be; checksum 77220aba6c8dbc311ce87e7d738afb379973a60127dba11fa9904a8de21c93fa.

## 4. Discussion

### 4.1 Principal findings

Changes that came out Better: T1 against EpiSphere without the catch-up rule (25% of missed weeks' cases carried); T1 against EpiSphere without the catch-up rule (50% of missed weeks' cases carried); T1 against EpiSphere without the catch-up rule (75% of missed weeks' cases carried); T1 against EpiSphere without the catch-up rule (100% of missed weeks' cases carried); T2 against EpiSphere learning from every report (100% of missed weeks' cases carried); T3 against Improved Farrington (Noufaily et al., 2013) (no late reports, 3% of weeks missing); T3 against Farrington (1996) (no late reports, 3% of weeks missing); T3 against EARS C2 (no late reports, 3% of weeks missing); T3 against Farrington (1996) (no late reports, 15% of weeks missing); T3 against EARS C2 (no late reports, 15% of weeks missing); T3 against Improved Farrington (Noufaily et al., 2013) (half of missed weeks carried, 3% of weeks missing); T3 against Seasonal regression (Serfling type) (half of missed weeks carried, 3% of weeks missing); T3 against Farrington (1996) (half of missed weeks carried, 3% of weeks missing); T3 against EARS C2 (half of missed weeks carried, 3% of weeks missing); T3 against Improved Farrington (Noufaily et al., 2013) (half of missed weeks carried, 15% of weeks missing); T3 against Seasonal regression (Serfling type) (half of missed weeks carried, 15% of weeks missing); T3 against Farrington (1996) (half of missed weeks carried, 15% of weeks missing); T3 against EARS C2 (half of missed weeks carried, 15% of weeks missing); T4 against EpiSphere on the unit alone (districts of 12 units, 4 of them new); T5 against Gradient-boosted trees (machine learning) (half of missed weeks carried, 8% of weeks missing); T5 against Neural network (machine learning) (half of missed weeks carried, 8% of weeks missing); T5 against Isolation forest (machine learning) (half of missed weeks carried, 8% of weeks missing). Comparisons that did not come out as hoped: T3 against Improved Farrington (Noufaily et al., 2013) (no late reports, 15% of weeks missing): Inconclusive; T3 against Seasonal regression (Serfling type) (no late reports, 15% of weeks missing): Worse.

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
