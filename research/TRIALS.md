# Trial protocol

This file sets out, before the trials are run, what each trial tests, what it is
compared with and what result would count as success. The code that runs them is
`research/trials.py`; the results are written to `research/results/trials.md`
and `research/results/trials.json`. The protocol was committed to the repository
before the results, and the git history shows the order.

## Status of every result here

**On trial.** Every trial below uses simulated reports, whose outbreaks we
planted ourselves (see `episphere/simulate.py`). Simulated trials can show that a
change does what it was designed to do under stated conditions. They cannot show
that it works on real reports, whose patterns may differ in ways the simulator
does not include. A method stays "on trial" until a body outside the Africa
Public Health Task Force has tested it on real surveillance data and published or
confirmed the result. The protocol for testing on real data with partners is
[PARTNER_TRIAL.md](PARTNER_TRIAL.md).

Some trials confirm effects first seen in exploratory runs (`research/bakeoff.py`,
`research/new_units.py`). To keep those runs from colouring the confirmatory
ones, the trials use seeds that were never used during development (from
1,000,000 upwards), and every setting of EpiSphere was fixed before they ran.

## Framework

The trials follow the ADEMP structure for simulation studies (Morris, White and
Crowther, 2019): **A**ims (each trial's hypotheses, below), **D**ata-generating
mechanisms (`episphere/simulate.py`: four disease patterns, from about 0.4 to 60
cases a week, with seasons, drift, overdispersion, an old outbreak in the
history, missing weeks and late cases, and two planted outbreaks in the test
years of each unit; sizes of 2, 4 and 8 usual weekly spreads at peak),
**E**stimands (the share of planted outbreaks found while still going on, at a
fixed false-flag budget), **M**ethods (EpiSphere and the comparators named in
each trial) and **P**erformance measures (below). Every result is given with
its Monte Carlo standard error, so that a reader can see how much of it is
simulation noise.

## Reproducing every number

`python research/trials.py` runs every trial from fixed seeds and writes the
results with the versions of Python, numpy and scikit-learn, the git commit of
the code and a checksum of the results. The same code, seeds and versions give
the same numbers. `python research/trials.py --check` reruns one replication
of T1 and confirms that it matches the saved results exactly.
`python research/trials.py --verify` recomputes the checksum of each family of
results (the main protocol and each amendment) and compares it with the one
recorded when the trial ran.

## How every trial is run

1. **Replications.** Each trial condition is run 10 times (3 times for the
   machine-learning trial, which is slow). Each replication draws two fresh groups
   of simulated units: one to set each method's strictness, one to score it.
2. **Equal false-flag budget.** A method that flags more weeks finds more
   outbreaks, so each method's strictness is set, on the first group, to give 0.6
   false flags per unit per year over all four disease patterns together. One
   strictness for all patterns: a district cannot tune a method per disease.
3. **Primary outcome.** The share of planted outbreaks found while they were
   still going on, in the second group.
4. **Paired comparison.** Both methods see exactly the same outbreaks, so each
   outbreak gives a pair (found or not by ours, found or not by the comparator).
   The difference is tested with the exact McNemar test (McNemar, 1947) on the
   pairs where the two methods disagree, pooled over replications.
5. **Uncertainty.** The 95% confidence interval for the difference comes from
   the spread of the difference across replications (t distribution with
   replications − 1 degrees of freedom), so it includes the variation that comes
   from setting the strictness on different units. The Monte Carlo standard
   error of each method's share found is the standard deviation across
   replications divided by the square root of their number.
6. **Many comparisons.** Every primary comparison in this file is corrected
   together with the Holm method (Holm, 1979), so that running many comparisons
   does not make a chance difference look real.

## Verdicts, fixed in advance

| Verdict | Rule |
|---|---|
| Better | difference above 0, Holm-corrected p below 0.05, and ours ahead in at least 80% of replications |
| As good | not Better, and the lower end of the 95% CI for the difference above −3 percentage points (non-inferiority margin) |
| Worse | the upper end of the 95% CI below 0 |
| Inconclusive | anything else |

## The trials

### T1. The catch-up rule

- **Existing method:** the same seasonal negative-binomial baseline with a
  one-week comparison for every report, which is what Farrington-type methods
  (Farrington et al., 1996; Noufaily et al., 2013) and EpiSphere before this
  change do.
- **What we changed:** a report that follows up to three silent weeks is compared
  with what is usual for all of those weeks together, because many units send the
  missed weeks' cases with their next report. Reports that followed silent weeks
  are also left out when learning what one week looks like (see T2).
- **Conditions:** the share of missed weeks whose cases arrive with the next
  report: 0, 0.25, 0.5, 0.75 and 1. Missing weeks: 8%.
- **Hypotheses:** Better when the share is 0.25 or more. At 0 the rule is the
  wrong setting (the model checks would say to switch it off), and the trial
  measures what that costs: the hypothesis is As good.

### T2. Leaving catch-up reports out of the baseline

- **Existing method:** EpiSphere with the catch-up rule, learning the season from
  every report, including those that followed silent weeks.
- **What we changed:** with the catch-up rule on, a report that followed a silent
  week is not used to learn what one week looks like. The model check for
  calibration (randomised PIT; Czado, Gneiting and Held, 2009) found that such
  reports raised the baseline and its spread, so that ordinary weeks crossed the
  line less often than promised.
- **Conditions:** share of missed weeks' cases carried: 0.5 and 1.
- **Hypotheses:** primary, As good or Better in outbreaks found at equal
  false-flag budget. Secondary (not part of the Holm family): at EpiSphere's
  stated setting, the share of ordinary weeks above the single-week line is
  closer to the promised 1%.

### T3. EpiSphere against established methods

- **Existing methods:** improved Farrington (Noufaily et al., 2013), the method
  used by the UK Health Security Agency and the default in the R surveillance
  package; a seasonal regression of the Serfling type (Serfling, 1963); the
  original Farrington method (Farrington et al., 1996); and EARS C2 (Hutwagner et
  al., 2003), used in many district systems.
- **What we changed:** described in METHODS.md. In short: the same weeks of the
  year in up to five earlier years, robust down-weighting of past outbreaks, a
  negative-binomial spread, a level adjustment for growth, a two-weeks-running
  rule and the catch-up rule.
- **Conditions:** no late reports, and half of the missed weeks' cases carried,
  each with 3% and 15% of weeks missing.
- **Hypotheses:** with no late reports, As good as improved Farrington and
  seasonal regression, and Better than Farrington (1996) and EARS C2. With late
  reports, Better than all four.

### T4. Units with less than two years of reports

- **Existing method:** EpiSphere on the unit alone, which falls back to the last
  few weeks when it has too little history to know the season.
- **What we changed:** such a unit borrows the season's shape from the other units
  of its district (the median, over established units, of each unit's seasonal
  baseline divided by its yearly average), scaled to the new unit's own level.
- **Conditions:** districts of 12 units with one shared season and different
  sizes; four units started reporting one year before the test years. Scored on
  the new units only, for the three patterns that have a season.
- **Hypothesis:** Better.

### T5. Machine learning

- **Existing methods:** gradient-boosted trees with a Poisson loss (Friedman,
  2001; scikit-learn's HistGradientBoostingRegressor), a multi-layer perceptron
  (scikit-learn's MLPRegressor) and an isolation forest (Liu, Ting and Zhou,
  2008), set up as in `research/bakeoff.py`.
- **Comparison:** EpiSphere against each, with half of missed weeks' cases
  carried and 8% of weeks missing. Three replications only, because the
  gradient-boosted trees are refitted many times and are slow.
- **Hypothesis:** As good or Better. A machine-learning model that proved Better
  would replace or join EpiSphere's method.

### T6. A floor on what counts as a past outbreak (amendment 1, added 9 December 2026, before T6 was run)

- **Why it was added:** while trials T1–T5 were running, the model checks on
  the demonstration data found that calibration failed for rare diseases (16%
  of weeks in the top tenth for a disease with about 0.1 cases a week, against
  10% expected). Cause: when most reference weeks are zero, the down-weighting
  of past outbreaks (3.2 in METHODS.md) treats every single past case as an
  outlier, so the usual rate is underestimated.
- **Existing method:** EpiSphere as tested in T1–T5.
- **What we changed:** a past week is down-weighted only if it is at least 3
  cases above the current estimate of the mean (`outlier_floor = 3`), the same
  number of cases EpiSphere needs before it raises any signal. An excess of
  fewer than 3 cases is not treated as an outbreak, in the past or now.
- **Conditions:** 8% of weeks missing; no late reports, and half of missed
  weeks' cases carried. 10 replications, fresh seeds as in the other trials.
- **Primary hypothesis:** As good or Better in outbreaks found at the equal
  false-flag budget. The two comparisons form their own Holm family.
- **Secondary outcome:** the share of ordinary weeks above the single-week line
  at the stated 1% setting, overall and for the rarest pattern (a case every
  few weeks): closer to 1% with the change.
- **Adoption rule:** the change becomes EpiSphere's default only if both
  primary comparisons are As good or Better and the secondary outcome is
  closer to 1% for the rarest pattern. Otherwise it stays off and the result
  is published as it is.

### T7. EpiSphere set as its model checks advise (amendment 2, added 9 December 2026, before T7 was run)

- **Why it was added:** in T3, with no late reports and 15% of weeks missing,
  EpiSphere came out Worse than seasonal regression and Inconclusive against
  improved Farrington. In those conditions its catch-up rule is the wrong
  setting: the model check for late cases (A6 in METHODS.md) would tell a
  district to switch it off. T7 asks whether EpiSphere, set as its own checks
  advise, holds its own there. It does not replace T3, whose result stands.
- **Existing methods:** improved Farrington (Noufaily et al., 2013) and the
  seasonal regression of T3.
- **Ours:** EpiSphere with the catch-up rule off.
- **Conditions:** no late reports, 3% and 15% of weeks missing. 10
  replications on fresh seeds (from 1,700,000), not used by any other trial.
- **Hypothesis:** As good (non-inferior, margin 3 points) against both. The
  four comparisons form their own Holm family.

## Outcome of the amendments

- **T6:** both primary comparisons were As good (−1.9 and −2.1 points), but for
  the rarest pattern the share of ordinary weeks above the 1% line fell from
  0.81% and 0.92% to 0.40% and 0.43%, further from 1%. By the adoption rule,
  the floor is **not adopted**; `outlier_floor` stays 0.
- **T7:** with the catch-up rule off where no case arrives late, as the model
  check A6 advises, EpiSphere was As good as seasonal regression and improved
  Farrington with 15% of weeks missing, and with 3% missing As good as seasonal
  regression and Better than improved Farrington. The T3 result, with the rule
  on, stands as it is.

## What would change our minds

If a comparison comes out Worse or Inconclusive, the result is published as it
is, and the method's description says so. A trial is not re-run with new seeds or
new settings to change a verdict; a new trial with its own protocol is added
instead.

## Protocol deviations

Every change made after the protocol was committed is listed here, with its
reason. None changes a hypothesis, a condition, a seed or a verdict rule.

1. **Farrington (1996) comparator, zero expected count** (commit after
   b9f4534). The first full run stopped in trial T3: where every reference week
   of a rare disease had zero cases, the fitted expected count underflowed to 0
   and the score's 2/3-power transform divided by zero. The comparator now
   returns the score's limit as the expected count goes to 0 (an alarm for any
   count of 3 or more), which is how the published algorithm behaves. EpiSphere
   was not changed. All trials were rerun from the start with the fixed code;
   no results from the stopped run were kept or looked at beyond trials T1 and
   T2's progress lines.

2. **A look at T6 before it ran** (9 December 2026). After amendment 1 was
   written, and before it was committed, a smoke test of the T6 code was run
   with 2 replications. It used the seeds of T6's first two replications, so
   those replications were seen before the full run. It suggested that the
   floor lowers detection slightly and makes the rarest pattern stricter than
   promised (about 0.5% of ordinary weeks above the 1% line, against about 1.0%
   without it). The adoption rule above was written before this look and was
   not changed.

3. **"As hoped" for non-inferiority hypotheses** (9 December 2026, after
   T1–T4 had run). The summary column "as hoped" counted a Better verdict as
   not meeting a hypothesis of As good. A Better verdict also meets a
   non-inferiority hypothesis (in both such cases here, T3 and T7 against
   improved Farrington with 3% of weeks missing, the confidence interval's
   lower end is above the −3-point margin), so the summary now counts it. No
   verdict changed. The main run's checksum was recorded under the old rule;
   `--verify` sets that one field back before recomputing it.

4. **A false "uncommitted changes" flag** (9 December 2026, after the main
   run). The main run (T1–T5, commit f6d0396) and both amendments (T6, commit
   1048213; T7, commit ef5ca17) record "uncommitted changes". The check looked
   at the whole `research` folder, which includes the files the run itself
   writes. In each run's clean copy, `git status` listed only
   `research/results/trials.json` and `research/results/trials.md` and no
   changed code. The recorded results were left as they are; the check now
   leaves `research/results` out.

5. **The results report rewritten from the saved results** (9 December 2026,
   after T7). The header of `results/trials.md` said the Holm correction ran
   over all comparisons; as this protocol states, it runs within each family
   (the main protocol, and each amendment on its own), and the p-values in the
   tables were always computed that way. The report was rewritten from the
   saved `trials.json` with `python research/trials.py --write`, which runs
   nothing. It now gives each family's provenance separately. No number
   changed.

## References

- Czado C, Gneiting T, Held L (2009). Predictive model assessment for count data. *Biometrics* 65:1254–1261.
- Farrington CP, Andrews NJ, Beale AD, Catchpole MA (1996). A statistical algorithm for the early detection of outbreaks of infectious disease. *J R Stat Soc A* 159:547–563.
- Friedman JH (2001). Greedy function approximation: a gradient boosting machine. *Ann Stat* 29:1189–1232.
- Holm S (1979). A simple sequentially rejective multiple test procedure. *Scand J Stat* 6:65–70.
- Hutwagner L, Thompson W, Seeman GM, Treadwell T (2003). The bioterrorism preparedness and response Early Aberration Reporting System (EARS). *J Urban Health* 80(Suppl 1):i89–i96.
- Liu FT, Ting KM, Zhou ZH (2008). Isolation forest. *Proc IEEE ICDM*, 413–422.
- Morris TP, White IR, Crowther MJ (2019). Using simulation studies to evaluate statistical methods. *Stat Med* 38:2074–2102.
- McNemar Q (1947). Note on the sampling error of the difference between correlated proportions or percentages. *Psychometrika* 12:153–157.
- Noufaily A, Enki DG, Farrington P, Garthwaite P, Andrews N, Charlett A (2013). An improved algorithm for outbreak detection in multiple surveillance systems. *Stat Med* 32:1206–1222.
- Serfling RE (1963). Methods for current statistical analysis of excess pneumonia-influenza deaths. *Public Health Rep* 78:494–506.
