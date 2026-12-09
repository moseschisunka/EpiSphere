# EpiSphere: methods, assumptions and evidence

This document is written for reviewers, critics and anyone who wants to reuse or
challenge EpiSphere's method. It sets out what the method does, where each part
comes from, what we changed and why, what the method assumes, how each assumption
can be tested on real data, and what the evidence for it is so far.

**Status: on trial.** Every comparison cited here uses simulated reports. The
method is ready to be tested with partners on real surveillance data, under the
protocol in [research/PARTNER_TRIAL.md](research/PARTNER_TRIAL.md). It will lose
the "on trial" label only when a body outside the Africa Public Health Task Force
has confirmed the results on real data (protocol, section 14).

Contents

1. [The problem](#1-the-problem)
2. [The data EpiSphere assumes](#2-the-data-episphere-assumes)
3. [The method, step by step](#3-the-method-step-by-step)
4. [Where each part comes from](#4-where-each-part-comes-from)
5. [Assumptions and how to test them](#5-assumptions-and-how-to-test-them)
6. [Methods we considered and did not adopt](#6-methods-we-considered-and-did-not-adopt)
7. [How the method is evaluated](#7-how-the-method-is-evaluated)
8. [Limitations](#8-limitations)
9. [Code, licences and credit](#9-code-licences-and-credit)
10. [References](#10-references)

## 1. The problem

A district surveillance officer receives weekly case counts from many health
facilities (units) for many notifiable diseases, as set out in the WHO AFRO
Integrated Disease Surveillance and Response (IDSR) guidelines (WHO AFRO, 2019).
With 20 units and 10 diseases that is 200 numbers a week. The question each week
is: which of these counts are higher than usual, by enough that a person should
look? This is *prospective aberration detection*, reviewed by Unkel et al. (2012)
and Buckeridge (2007).

Two errors matter. Missing an outbreak costs lives. A false flag costs an
officer's time, and too many of them teach officers to ignore flags. A method is
therefore judged by both: how many outbreaks it finds *for a fixed number of
false flags* (Bédubourg and Le Strat, 2017).

Three features of district reports in many African settings shape the method:

- **Seasons.** Malaria, diarrhoea, respiratory infections and meningitis follow
  the rains or the dry season.
- **Missing and late reports.** Units miss weeks. Many send the missed weeks'
  cases with their next report, which then looks like a rise.
- **Short histories.** New facilities, new diseases and new reporting systems
  start with little history.

## 2. The data EpiSphere assumes

For each unit *u* and disease *d*, a weekly count *y<sub>t</sub>* ≥ 0, or no
report. No report is never read as zero (unless a district chooses so in
Settings). No patient-level data are used or stored.

## 3. The method, step by step

Notation: *t* is the week being judged; *y<sub>i</sub>* the count in week *i*;
*R* the set of reference weeks; all settings are in `episphere/detect.py`
(`Settings`), with the values below.

### 3.1 Which earlier weeks say what is usual

**Seasonal reference weeks.** The same week of the year in up to *b* = 5 earlier
years, *w* = 3 weeks either side:

  R<sub>t</sub> = { i : i = t − 52k + j, k = 1…b, j = −w…w, i reported }

This is the reference set of Stroup et al. (1989) and Farrington et al. (1996).
At least 10 such weeks are needed; otherwise see 3.6 and 3.7.

**Clean history.** With the catch-up rule on (3.5), a report that followed a
silent week is left out of R<sub>t</sub>, because it may hold more than one
week's cases. (Added after the calibration check in section 5 found that such
reports raised the baseline; tested in trial T2.)

### 3.2 A robust estimate of what is usual

Past outbreaks in R<sub>t</sub> would raise the baseline and hide the next
outbreak. EpiSphere therefore down-weights high weeks, in the spirit of
Farrington et al. (1996) and Noufaily et al. (2013), but without a regression:

1. Start from the median *m* of R<sub>t</sub>, and a dispersion φ estimated from
   the weeks below the median only (which an old outbreak cannot have inflated):
   φ = max(1, Σ<sub>y<sub>i</sub>&lt;m</sub>(y<sub>i</sub> − m)² / (n<sub>below</sub>·m)).
2. Twice: give each week the weight
   ω<sub>i</sub> = 1 if y<sub>i</sub> − μ ≤ 2.58·√(φμ), else (2.58·√(φμ) / (y<sub>i</sub> − μ))²,
   and re-estimate μ = Σω<sub>i</sub>y<sub>i</sub> / Σω<sub>i</sub> and
   φ = max(1, Σω<sub>i</sub>(y<sub>i</sub> − μ)² / (μ(Σω<sub>i</sub> − 1))).

The cut-off 2.58 and the squared down-weighting follow the reweighting of
Farrington et al. (1996), there applied to Anscombe residuals of a quasi-Poisson
regression.

### 3.3 Growth and changing reporting

Populations grow and reporting coverage changes, so last year's season may be at
the wrong level. EpiSphere multiplies μ by a level factor

  L<sub>t</sub> = clip( (Σ y<sub>i</sub> + 20) / (Σ μ<sub>i</sub> + 20), 0.5, 2 )

over the 26 weeks ending 4 weeks before *t* (so that a rise in progress does not
raise its own bar), where μ<sub>i</sub> is the seasonal baseline of week *i*. The
constant 20 is a prior worth 20 cases that pulls the factor towards 1 when counts
are small. Farrington et al. (1996) and Noufaily et al. (2013) handle the same
problem with a linear trend term; we use a ratio because it needs fewer weeks and
cannot extrapolate.

### 3.4 Where the line is

The count is modelled as negative binomial with mean μ and variance
V = φμ(1 + 1/n<sub>eff</sub>), where n<sub>eff</sub> = Σω<sub>i</sub>. The factor
(1 + 1/n<sub>eff</sub>) adds the uncertainty of μ itself, as in the prediction
interval of Farrington et al. (1996). Above mean 150 a normal approximation is
used. The negative binomial for overdispersed counts follows Noufaily et al.
(2013) and Manitz and Höhle (2013); the original Farrington method used a
transformed normal approximation instead.

Two rules make a signal (both require at least 3 cases):

- **Single week:** y<sub>t</sub> is above the count an ordinary week reaches with
  probability 1 − α, α = 0.01.
- **Two weeks running:** y<sub>t</sub> and y<sub>t−1</sub> are both above the
  line for α = 0.10, both weeks were reported and neither followed a silent week.
  Under independence, two ordinary weeks running cross it with probability
  0.01, the same as the single-week rule. This is a simple run rule in the
  tradition of Western Electric run rules for control charts (Western Electric,
  1956); its purpose is to catch outbreaks that rise slowly.

The strength of evidence shown to the officer is z = Φ<sup>−1</sup>(1 − P), where
P is the chance of a count at least as high (for two weeks running, the smaller
of the two weeks' z, scaled to the single-week scale). "Strong" is z ≥ 3.0
(P ≈ 1 in 740) and "Very strong" z ≥ 3.7 (P ≈ 1 in 9,300).

### 3.5 The catch-up rule (our change)

If week *t* follows *g* silent weeks (1 ≤ g ≤ 3), the report may hold their
cases. It is then compared with the sum of what is usual for all g + 1 weeks:
mean Σμ, variance ΣV. Two-weeks-running is not applied to such reports. The rule
can be switched off in Settings; the model check "late" (section 5) estimates
from the district's own reports what share of missed weeks' cases arrive late,
and says which setting fits. We found no published aberration-detection method
that treats catch-up reports this way; reporting delays are usually handled by
nowcasting (Höhle and an der Heiden, 2014), which needs the date each report was
received and is a different problem.

### 3.6 Units with too little history: the district's season (our change)

A unit with fewer than 10 seasonal reference weeks borrows the season from the
district's other units of the same disease:

1. For each established unit *v*, its seasonal baseline μ<sub>v,t</sub> divided by
   its average over the past 52 weeks gives a shape s<sub>v,t</sub>.
2. The district's shape S<sub>t</sub> is the median of s<sub>v,t</sub> over at
   least three units.
3. The new unit's level is the robust mean (3.2) of y<sub>i</sub>/S<sub>i</sub> over
   its last 26 reported weeks (excluding the newest 2), at least 8 weeks.
4. μ = level × S<sub>t</sub>; the dispersion comes from the 90th centile of the
   Pearson residuals divided by 2.706 (the 90th centile of χ²<sub>1</sub>), so
   that an old outbreak does not inflate it.

This borrows strength across units, as hierarchical and multivariate
surveillance models do (Paul, Held and Toschke, 2008; Held and Paul, 2012), in
the simplest form we could find that runs without a model fit. Tested in trial
T4.

### 3.7 Last resort: recent weeks

Without a season and without a district season, EpiSphere uses the 8 weeks
ending 2 weeks before *t* (at least 4), robustly as in 3.2. This is the
baseline of EARS C2 (Hutwagner et al., 2003), with a count distribution in place
of the normal. Answers based on it are labelled "going by recent weeks".

### 3.8 Rules that never change

A missing report is never zero. Fewer than 3 cases never raise a signal, except
for diseases marked "every case counts" (for example cholera, measles,
polio-like paralysis), where one case is a signal, as IDSR requires.

## 4. Where each part comes from

| Part | Original source | What EpiSphere changed | Why |
|---|---|---|---|
| Same weeks in earlier years, ±3 weeks | Stroup et al. (1989); Farrington et al. (1996) | Up to 5 years | Fewer years in many districts |
| Down-weighting past outbreaks | Farrington et al. (1996); Noufaily et al. (2013) | Median start, weights on raw counts, no regression | Works with as few as 10 reference weeks; no fitting failures |
| Negative-binomial threshold | Noufaily et al. (2013) | Moment estimate of the dispersion, with the mean's own uncertainty | Simple, closed form |
| Level for growth | Trend term of Farrington et al. (1996) | A shrunk ratio, capped at ×0.5 to ×2 | A trend can run away with few years |
| Two weeks running | Run rules (Western Electric, 1956) | Probability-matched to the single-week rule | Slow outbreaks |
| Catch-up rule | None found | New | Late cases arrive in the next report |
| Clean history | None found | New | Found by our calibration check |
| District season | Borrowing strength (Paul, Held and Toschke, 2008) | Median shape, no model fit | New units |
| Recent-weeks fallback | EARS C2 (Hutwagner et al., 2003) | Count distribution, robust | Small counts |

## 5. Assumptions and how to test them

Each assumption is tested on a district's own reports by the **Model checks**
screen (`episphere/checks.py`), over the last 104 weeks, leaving out weeks an
officer recorded as a real rise. With thousands of weeks a test detects tiny
departures, so each verdict weighs the p-value and the size of the departure,
against a margin stated in advance: *Holds*, *Small departure* or *Does not hold*.

| # | Assumption | If it fails | Test | Margin for "small" |
|---|---|---|---|---|
| A1 | Ordinary weeks follow the predicted distribution (calibration) | Too many or too few false flags | Randomised probability integral transform, χ² on 10 bins (Czado, Gneiting and Held, 2009) | No tenth more than 3 points from 10% |
| A2 | An ordinary week crosses the single-week line about 1% of the time | More false flags than promised | Exact one-sided binomial test | Up to 2.5% |
| A3 | Counts vary more than Poisson (so a dispersion must be estimated) | None: EpiSphere estimates it either way | Score test of Dean and Lawless (1989) | Reported only |
| A4 | Given the season, ordinary weeks are independent | The two-weeks-running rule fires more often than 1% | Ljung–Box test at lags 1–4, summed over series (Ljung and Box, 1978) | Mean lag-1 correlation below 0.1 |
| A5 | The same weeks in earlier years predict better than recent weeks | The season adds nothing | Logarithmic score (Gneiting and Raftery, 2007), tested with Diebold and Mariano (1995) | Reported only |
| A6 | Reports after silent weeks carry the missed weeks' cases (or not, if the rule is off) | Missed outbreaks after a gap, or false flags | Share of missed weeks' usual cases in the next report, 95% CI; compared with 30% | — |
| A7 | Units of a district share the timing of the season | A new unit borrows the wrong season | Correlation of each unit's seasonal baseline with the district's | Median at least 0.5 |

**What the checks found during development.** On simulated reports whose missed
weeks' cases all arrive late, the calibration check (A1) failed (χ² p < 0.001,
too few counts in the top tenth): past catch-up reports were raising the
baseline. Leaving them out (3.1, "clean history") restored calibration
(p = 0.18, 0.49 and 0.02 on three simulated districts) and brought the
false-flag rate to 1.0–1.1% against the promised 1%. The checks also flag a
wrong setting: with the catch-up rule on where cases are lost, A1 and A6 both
fail. These cases are in `tests/test_checks.py`.

**Assumptions the checks cannot test.** That the simulated outbreak shapes
resemble real ones; that counts are complete for the weeks that are reported;
that case definitions do not change. These need real data with known outbreaks,
which is what the partner trials are for.

## 6. Methods we considered and did not adopt

Every method below was implemented from its published description and tested
on the same simulated reports, at the same false-flag budget (exploratory
results: `research/results/exploratory-*.md`; confirmatory: trials T3 and T5 in
`research/results/trials.md`). The code is in `research/bakeoff.py`.

| Method | Source | Result | Decision |
|---|---|---|---|
| Mean + 2 SD of the last 8 weeks | Common district spreadsheet rule | Found far fewer outbreaks (38–53%) | Not adopted |
| EARS C1, C2, C3 | Hutwagner et al. (2003); Fricker, Hegler and Dunfee (2008) | 50–61% | Not adopted; C2's baseline is the fallback in 3.7 |
| Farrington (1996) | Farrington et al. (1996) | 59–73% | Not adopted; its reference weeks and reweighting are used |
| Improved Farrington | Noufaily et al. (2013) | Trial T3: 62–79% with late reports (EpiSphere 84–87%), 83–85% without (EpiSphere 82–87%) | Not adopted as a whole; its negative binomial and reweighting ideas are used |
| Seasonal regression (Serfling type) | Serfling (1963) | Trial T3: 66–81% with late reports; 85–86% without, **better than EpiSphere with 15% of weeks missing and no late reports** (−3.3 points) | Not adopted: needs a regression fit per week and loses more when reports are late; with the catch-up rule off, as the model checks advise when no case is late, EpiSphere was as good (trial T7) |
| Isolation forest | Liu, Ting and Zhou (2008) | Trial T5: 68.8% against EpiSphere's 87.8% | Not adopted: unsupervised, no calibrated false-flag rate |
| Gradient-boosted trees, Poisson loss | Friedman (2001); Ke et al. (2017) | Trial T5: 68.7% against 87.8%; 56% for new units (exploratory) | Not adopted: worse, much slower, needs scikit-learn |
| Neural network (multi-layer perceptron) | Rumelhart, Hinton and Williams (1986) | Trial T5: 69.5% against 87.8% | Not adopted: worse, harder to explain |
| A floor of 3 cases on what counts as a past outbreak | Our candidate fix for rare diseases | Trial T6: as good in outbreaks found (−1.9 and −2.1 points), but the rarest pattern crossed the 1% line in 0.4% of ordinary weeks, against 0.8–0.9% without it | Not adopted, by the rule set before the trial: it moved the rarest pattern further from 1% |
| Averages of several methods (ensembles) | Dietterich (2000) | 77–84%, never above EpiSphere alone | Not adopted |

Machine learning was not rejected on principle. On these data the models had
nothing to learn that a seasonal count model does not already capture, they give
no calibrated false-flag rate, and an officer cannot be told *why* a week was
flagged. The harness stays in the repository, so that any model can be re-tested,
on real data too, by anyone.

## 7. How the method is evaluated

- **Exploratory comparisons** (`research/bakeoff.py`, `research/new_units.py`)
  guided the design. Their results are kept, labelled exploratory.
- **Confirmatory trials** follow a protocol written before they ran
  (`research/TRIALS.md`, ADEMP structure of Morris, White and Crowther, 2019):
  fresh seeds, 10 replications, equal false-flag budget, paired McNemar tests with
  Holm correction, verdicts fixed in advance. Results:
  `research/results/trials.md`.
- **Model checks** (section 5) test the assumptions on each district's own data.
- **Partner trials on real data** follow a protocol frozen before any partner's
  data are seen: `research/PARTNER_TRIAL.md`. It fixes the reference standard
  (outbreaks recorded at the time, compiled blind to every method), the primary
  comparison (sensitivity against the district's current rule at an equal alarm
  rate), the sample size (85 outbreaks) and what counts as confirmation. Its
  analysis, `research/partner.py`, can be rehearsed on simulated reports with
  `python research/partner.py --rehearse --out rehearsal`.

Every number can be reproduced with `python research/trials.py`, which records
the code version, software versions and a checksum of the results;
`python research/trials.py --verify` checks the saved results against their
checksums.

### 7.1 What the confirmatory trials found

All on simulated reports, 10 repeats each (3 for machine learning), every
method held to 0.6 false flags per unit per year. Full tables:
`research/results/trials.md`. 25 of the 27 comparisons of the main protocol
came out as hoped; both amendments came out as hoped.

| Trial | Question | Result |
|---|---|---|
| T1 | Does the catch-up rule help when missed weeks' cases arrive late? | Better whenever any are carried: +3.0 points (25% carried) to +12.5 (100%). As good when none are (−1.8). |
| T2 | Does leaving catch-up reports out of the baseline help? | As good (50% carried) and Better (100%, +1.7). With it, ordinary weeks crossed the 1% line 1.06–1.13% of the time, close to the promise; without it 0.55–0.65%, because catch-up reports inflated the baseline |
| T3 | EpiSphere against improved Farrington, seasonal regression, Farrington (1996), EARS C2 | Better than all four in all 8 comparisons with late reports (84.5–87.1% against 49.3–81.4%). With none late: Better than Farrington and EARS C2; against improved Farrington Better (3% missing) and Inconclusive (15%); against seasonal regression As good (3%) and **Worse** (15%, −3.3 points) |
| T4 | Does borrowing the district's season help new units? | Better: 80.5% against 56.1% |
| T5 | Gradient-boosted trees, neural network, isolation forest | EpiSphere Better than each: 87.8% against 68.7–69.5% |
| T6 | A floor on what counts as a past outbreak (rare diseases) | As good in outbreaks found, but further from 1% for the rarest pattern: not adopted |
| T7 | EpiSphere with the catch-up rule off where no case is late | As good as seasonal regression and improved Farrington in all four comparisons; Better than improved Farrington at 3% missing |

What this supports: the gains come from reading late reports (T1, T3) and new
units (T4) correctly. With complete, on-time reports the core baseline is as good
as the best established methods, not better, provided the catch-up rule is set
as the model checks advise.

## 8. Limitations

- All performance figures come from simulation. The simulator includes seasons,
  growth, overdispersion, missing weeks, late cases and old outbreaks, but real
  outbreaks may have shapes, and real reports errors, that it does not include.
- The two-weeks-running rule assumes independence between ordinary weeks (A4).
  Where the check finds strong week-to-week correlation, that rule raises more
  false flags than promised.
- The catch-up rule cannot tell a catch-up report from an outbreak that began
  during the silence; it lowers sensitivity just after a gap if missed weeks'
  cases are in fact lost. The check A6 says which setting fits.
- The method looks at one unit at a time (apart from borrowing the season). An
  outbreak spread thinly over many units may be missed; district-wide detection
  is future work.
- For rare diseases (fewer than about one case every few weeks), calibration is
  imperfect: on the demonstration data the top tenth of the predicted
  distribution held 15–16% of weeks instead of 10%. A candidate fix (trial T6)
  over-corrected and was not adopted. For these diseases, the minimum of 3 cases
  (3.8) does most of the work, and the check A1 says how far a district's own
  data depart.
- Where no case arrives late and many weeks are missing, the catch-up rule is
  the wrong setting, and with it on EpiSphere did worse than seasonal regression
  (trial T3). The check A6 detects this. With the rule off, as the check
  advises, EpiSphere was as good as seasonal regression and improved Farrington
  in those conditions (trial T7). The setting has to be right: EpiSphere does
  not yet choose it on its own.
- A signal is a reason to check, not a declared outbreak.

## 9. Code, licences and credit

EpiSphere is free software under the GNU Affero General Public License, version
3. Every method in this document was implemented from the published papers
cited. No code was copied from the R `surveillance` package (GPL-2) or any other
package; its documentation (Salmon, Schumacher and Höhle, 2016) was read to
check our implementations of EARS, Farrington and improved Farrington against
the published descriptions. The machine-learning comparisons use scikit-learn
(BSD licence; Pedregosa et al., 2011).

## 10. References

- Bédubourg G, Le Strat Y (2017). Evaluation and comparison of statistical methods for early temporal detection of outbreaks: a simulation-based study. *PLoS One* 12(7):e0181227.
- Buckeridge DL (2007). Outbreak detection through automated surveillance: a review of the determinants of detection. *J Biomed Inform* 40(4):370–379.
- Czado C, Gneiting T, Held L (2009). Predictive model assessment for count data. *Biometrics* 65(4):1254–1261.
- Dean C, Lawless JF (1989). Tests for detecting overdispersion in Poisson regression models. *J Am Stat Assoc* 84(406):467–472.
- Diebold FX, Mariano RS (1995). Comparing predictive accuracy. *J Bus Econ Stat* 13(3):253–263.
- Dietterich TG (2000). Ensemble methods in machine learning. In: *Multiple Classifier Systems*, LNCS 1857:1–15.
- Farrington CP, Andrews NJ, Beale AD, Catchpole MA (1996). A statistical algorithm for the early detection of outbreaks of infectious disease. *J R Stat Soc A* 159(3):547–563.
- Fricker RD, Hegler BL, Dunfee DA (2008). Comparing syndromic surveillance detection methods: EARS’ versus a CUSUM-based methodology. *Stat Med* 27(17):3407–3429.
- Friedman JH (2001). Greedy function approximation: a gradient boosting machine. *Ann Stat* 29(5):1189–1232.
- Gneiting T, Raftery AE (2007). Strictly proper scoring rules, prediction, and estimation. *J Am Stat Assoc* 102(477):359–378.
- Held L, Paul M (2012). Modeling seasonality in space-time infectious disease surveillance data. *Biom J* 54(6):824–843.
- Höhle M, an der Heiden M (2014). Bayesian nowcasting during the STEC O104:H4 outbreak in Germany, 2011. *Biometrics* 70(4):993–1002.
- Hutwagner L, Thompson W, Seeman GM, Treadwell T (2003). The bioterrorism preparedness and response Early Aberration Reporting System (EARS). *J Urban Health* 80(2 Suppl 1):i89–i96.
- Ke G, Meng Q, Finley T, et al. (2017). LightGBM: a highly efficient gradient boosting decision tree. *Advances in Neural Information Processing Systems* 30.
- Liu FT, Ting KM, Zhou ZH (2008). Isolation forest. *Proc 8th IEEE International Conference on Data Mining*, 413–422.
- Ljung GM, Box GEP (1978). On a measure of lack of fit in time series models. *Biometrika* 65(2):297–303.
- Manitz J, Höhle M (2013). Bayesian outbreak detection algorithm for monitoring reported cases of campylobacteriosis in Germany. *Biom J* 55(4):509–526.
- Morris TP, White IR, Crowther MJ (2019). Using simulation studies to evaluate statistical methods. *Stat Med* 38(11):2074–2102.
- Noufaily A, Enki DG, Farrington P, Garthwaite P, Andrews N, Charlett A (2013). An improved algorithm for outbreak detection in multiple surveillance systems. *Stat Med* 32(7):1206–1222.
- Paul M, Held L, Toschke AM (2008). Multivariate modelling of infectious disease surveillance data. *Stat Med* 27(29):6250–6267.
- Pedregosa F, et al. (2011). Scikit-learn: machine learning in Python. *J Mach Learn Res* 12:2825–2830.
- Rumelhart DE, Hinton GE, Williams RJ (1986). Learning representations by back-propagating errors. *Nature* 323:533–536.
- Salmon M, Schumacher D, Höhle M (2016). Monitoring count time series in R: aberration detection in public health surveillance. *J Stat Softw* 70(10):1–35.
- Serfling RE (1963). Methods for current statistical analysis of excess pneumonia-influenza deaths. *Public Health Rep* 78(6):494–506.
- Stroup DF, Williamson GD, Herndon JL, Karon JM (1989). Detection of aberrations in the occurrence of notifiable diseases surveillance data. *Stat Med* 8(3):323–332.
- Unkel S, Farrington CP, Garthwaite PH, Robertson C, Andrews NJ (2012). Statistical methods for the prospective detection of infectious disease outbreaks: a review. *J R Stat Soc A* 175(1):49–82.
- Western Electric Company (1956). *Statistical Quality Control Handbook*. Indianapolis: Western Electric.
- World Health Organization Regional Office for Africa (2019). *Technical Guidelines for Integrated Disease Surveillance and Response in the African Region*, third edition. Brazzaville: WHO AFRO.
