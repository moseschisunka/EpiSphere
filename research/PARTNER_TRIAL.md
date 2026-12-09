# Partner trial protocol: EpiSphere on real district surveillance reports

**Version 1.0, 9 December 2026. Status: written and frozen; no partner's data has been received or seen.**

This protocol sets out, before any real data are seen, how EpiSphere will be tested
with partners on their own surveillance reports: what is compared, against what,
how outbreaks are known, what result counts as success, and what would make the
method "confirmed". The analysis is in [`research/partner.py`](partner.py). It was
written and tested before this protocol was frozen and is run unchanged on every
partner's data. Every later change is listed under [Deviations](#17-deviations),
with its reason.

The protocol is frozen by the public commit that first added it to this
repository; its hash is the protocol's identifier. Before the first data
transfer, that hash is sent to the partner and recorded in the trial log, so no
one can change the rules after seeing the data.

Contents: [1 Background](#1-background) · [2 Objectives](#2-objectives-and-hypotheses) ·
[3 Design](#3-design) · [4 Partners](#4-partners-and-eligibility) · [5 Data](#5-data) ·
[6 Reference standard](#6-the-reference-standard-how-outbreaks-are-known) ·
[7 Methods compared](#7-methods-compared) · [8 Outcomes](#8-outcomes) ·
[9 Analysis](#9-statistical-analysis) · [10 Sample size](#10-sample-size) ·
[11 Phase 2](#11-phase-2-a-silent-prospective-run) · [12 Ethics](#12-ethics-data-protection-and-governance) ·
[13 Reproducibility](#13-reproducibility) · [14 Confirmation](#14-when-on-trial-becomes-confirmed) ·
[15 Publication](#15-publication-and-authorship) · [16 Roles](#16-roles-and-timeline) ·
[17 Deviations](#17-deviations) · [18 References](#18-references)

## 1. Background

EpiSphere flags weekly counts of notifiable diseases at health units that are
higher than usual for that unit at that time of year (method:
[METHODS.md](../METHODS.md)). In simulation trials whose rules were written before
they ran ([TRIALS.md](TRIALS.md); results: [results/trials.md](results/trials.md)),
it found more outbreaks than improved Farrington, seasonal regression, Farrington
(1996) and EARS C2 where missed weeks' cases arrive late. With complete, on-time
reports it was as good as improved Farrington and seasonal regression, the strongest of them, provided its catch-up rule was set as
its model checks advise.

Simulation cannot show that a method works on real reports. Real outbreaks have
shapes, and real reports have errors, that a simulator does not include. This
trial tests EpiSphere where it would be used. It follows the CDC framework for
evaluating outbreak-detection systems (Buehler et al., 2004), which judges a
method on sensitivity, predictive value and timeliness together (see also German
et al., 2001; Kleinman and Abrams, 2006). Its results are
reported following STARD 2015 (Bossuyt et al., 2015), for accuracy against a
reference standard, and RECORD (Benchimol et al., 2015), for routinely collected
data.

## 2. Objectives and hypotheses

**Primary objective.** In weekly reports of real health units, does EpiSphere
flag a larger share of recorded outbreaks than the district's current rule, when
both raise the same number of alarms outside outbreaks?

- **Primary hypothesis (H1):** EpiSphere's sensitivity is higher than that of the
  district's current rule (superiority, section 9.3).

**Secondary objectives.**

1. EpiSphere's sensitivity compared with improved Farrington, seasonal
   regression, Farrington (1996) and EARS C2. The hypothesis against improved
   Farrington and seasonal regression is non-inferiority (margin 10 percentage
   points); against Farrington (1996) and EARS C2 it is superiority.
2. Timeliness: weeks from an outbreak's first week to the first flag, and the
   share of outbreaks flagged by the week the district first acted on them.
3. Positive predictive value: the share of alarms that fall in a recorded
   outbreak.
4. Performance with strictness set on earlier years, as in routine use (section
   9.4).
5. Whether EpiSphere's assumptions hold on real data: the seven model checks
   (A1 to A7 in METHODS.md, section 5) on each partner's reports.
6. Of the alarms that match no recorded outbreak, how many a blinded panel judges
   to have been real events (section 6.5).

## 3. Design

A multi-site evaluation of diagnostic accuracy on routinely collected data, in
two phases.

- **Phase 1: retrospective.** Each partner's past weekly reports are split in
  time. The earlier weeks (at least 104, the *calibration period*) set each
  method's choices. The later weeks (at least 52, the *evaluation period*) are
  scored once. Every method judges each week using only the weeks before it, as
  it would have at the time.
- **Phase 2: silent prospective run** (section 11). EpiSphere runs each week on
  new reports for at least 26 weeks. Its signals are sealed and not shown to
  anyone who acts on them. They are scored at the end, in the same way.

Using EpiSphere to guide action is a different question, with different
outcomes (time to response, cases averted). It needs its own protocol and is not
part of this trial.

## 4. Partners and eligibility

Partners are ministries of health, provincial or district health offices,
national public health institutes, and research groups with access to such data.

A partner site is eligible if:

1. it holds weekly counts by health unit for at least one notifiable disease that
   is not an any-case disease, such as IDSR or DHIS2 weekly reports;
2. the counts cover at least three years before the evaluation period, and at
   least one year of evaluation period;
3. it can compile a reference list of outbreaks from records made at the time
   (section 6) for both the calibration and the evaluation periods;
4. it has, or can obtain, the approvals in section 12.

Any-case diseases (where one case is a signal) are excluded from the comparison:
every method flags them the same way.

## 5. Data

- **Reports:** unit, disease, week, number of cases. Weekly totals only. No names,
  dates of birth, addresses or other personal data, ever. A blank or missing
  value means "no report", never zero, because that is how EpiSphere reads it.
- **Description:** for each site, number of units and diseases, weeks covered,
  completeness (share of expected reports received), and how often reports
  follow missed weeks. These are reported whatever the results.
- **Cleaning:** none beyond what EpiSphere does on import, which refuses
  unreadable rows and reports how many. No count is changed, imputed or removed
  after the reference standard is locked.

## 6. The reference standard: how outbreaks are known

### 6.1 Definition

For this trial, an outbreak is a period in which a unit's cases of a disease were
judged, at the time, to be above what was expected, and the district responded
(an investigation, an alert or an outbreak declaration), or in which an outbreak
was later confirmed by investigation. A rise that no record shows was noticed or
investigated at the time is not in the reference standard (see 6.5).

### 6.2 Sources

The partner's outbreak register, investigation reports, IDSR alert and epidemic
threshold logs, rapid response team records, situation reports and minutes of
epidemic preparedness meetings. Every row names its source.

### 6.3 The review panel

At least two people from the partner with surveillance experience compile the
list independently. Neither may have seen any method's output on these data,
including EpiSphere's. Disagreements go to a third reviewer. Agreement on
including each candidate outbreak is reported with Cohen's kappa (Cohen, 1960).

For each outbreak the panel records: unit, disease, first week, last week, the
week the district first acted (if known) and the source. The first week is the
first week of excess cases as judged from the records, not from the counts in
the reports file. That rule stops the reference standard from being drawn from
the same numbers the methods read.

### 6.4 Lock

The list covers both the calibration and the evaluation periods. Outbreaks in the
calibration period matter because they are left out when each method's alarm
rate is measured. When the list is complete, the partner computes its SHA-256
checksum and sends it to the task force, which records it in the trial log. Only
then is the analysis run. The analysis writes the same checksum into its results,
so a reader can check that the list was not changed after the results were seen.

### 6.5 Alarms that match no recorded outbreak

A reference standard built from routine records misses outbreaks that routine
practice missed. A method that finds one of them is then counted as raising a
false alarm. To measure this bias, after the primary analysis:

- up to 50 unmatched alarms, drawn at random and pooled across all methods, are
  shown to the panel with the method's name hidden;
- the panel judges each as "probably a real rise", "probably not" or "cannot
  tell", from records and from the counts around it;
- the share judged real is reported for each method.

This analysis is secondary. It does not change the primary result.

## 7. Methods compared

- **EpiSphere**, method version 2026.12.2 (the version written into every
  result). Its settings are the defaults, except the catch-up rule. That is set
  by the late-cases check (A6) on the calibration period only: on unless the check
  finds that missed weeks' cases do not arrive later. The check's result is
  reported. This rule follows trial T7, which showed the setting matters.
- **The district's current rule.** If the partner uses a documented rule (for
  example an IDSR alert threshold), it is coded and added as a comparator before
  the reference standard is locked, recorded as an amendment. Otherwise the
  common spreadsheet rule is used: the mean plus two standard deviations of the
  last 8 weeks.
- **Improved Farrington** (Noufaily et al., 2013), **seasonal regression**
  (Serfling, 1963), **Farrington (1996)** (Farrington et al., 1996) and
  **EARS C2** (Hutwagner et al., 2003), implemented as in the simulation trials
  (`research/bakeoff.py`).

The machine-learning models of trial T5 are not included. They did worse in
simulation and give no calibrated false-alarm rate. Adding one later is an
amendment.

## 8. Outcomes

All outcomes are over reference outbreaks whose first week is in the evaluation
period, and over evaluation weeks with a report.

| Outcome | Definition |
|---|---|
| **Sensitivity (primary)** | Share of reference outbreaks with at least one alarm in any week from first to last week |
| Timeliness | Median weeks from the first week to the first alarm, for outbreaks found |
| Flagged by the week the district acted | Share of outbreaks with a known action week that had an alarm on or before that week |
| False alarms | Alarms per unit-disease per year in weeks not within an outbreak or the 2 weeks after one |
| Positive predictive value | Share of all alarms that fall within an outbreak or the 2 weeks after one |

The 2 weeks after an outbreak count neither as hits nor as false alarms, as in
the simulation trials. An alarm just after an outbreak is neither clearly right
nor clearly wrong.

## 9. Statistical analysis

### 9.1 Equal alarm rate (primary analysis)

A method that alarms more often finds more outbreaks, so sensitivity is compared
at an equal alarm rate. The rate is the one EpiSphere gives at its stated
1-in-100 line in the evaluation period, outside reference outbreaks. Every other
method's strictness is set to give the same rate there. This is the design of
the simulation trials. It removes differences in alarm rates from the comparison
of sensitivity.

### 9.2 Tests and intervals

- Sensitivity of each method, with a Wilson 95% interval (Wilson, 1927).
- **Primary test:** EpiSphere against the district's current rule on the same
  outbreaks, exact two-sided McNemar test (McNemar, 1947) at the 5% level. It is
  a single pre-specified test, so it is not corrected for multiplicity.
- **Secondary tests:** EpiSphere against each of the other four methods, exact
  McNemar, with Holm correction across the four (Holm, 1979).
- The 95% interval for each difference in sensitivity uses a percentile
  bootstrap with 2,000 resamples of units, because outbreaks in one unit are not
  independent (Efron and Tibshirani, 1993). The seed is fixed.

### 9.3 Verdicts, fixed in advance

| Verdict | Rule |
|---|---|
| **Better** | Difference above zero, p (after correction where it applies) below 0.05, and the 95% interval above zero |
| **Worse** | 95% interval below zero and p below 0.05 |
| **As good** | Neither, and the 95% interval's lower end above −10 points |
| **Inconclusive** | Otherwise |

The non-inferiority margin of 10 points is wider than the simulation trials' 3
points. Real-data trials have tens of outbreaks, not thousands. With 85
outbreaks, an interval narrower than about ±10 points cannot be expected. A
margin we could not meet would make "As good" impossible to show. A narrower
margin will be used if the pooled number of outbreaks allows it, decided before
the pooled analysis is run.

H1 is supported if the primary verdict is **Better**.

### 9.4 Secondary and sensitivity analyses

1. **Strictness set on earlier years.** Each method's strictness is set on the
   calibration period, to EpiSphere's alarm rate there, and then used unchanged
   in the evaluation period, as it would be in routine use. The alarm rates in the
   evaluation period are reported, because they can drift.
2. **Other alarm rates:** sensitivity at 0.5 and 2 times the primary rate.
3. **The catch-up setting reversed:** EpiSphere with the opposite setting to the
   one A6 chose, to show how much the setting matters on real data.
4. **Per site:** every analysis for each partner separately. Pooled results never
   replace them.

### 9.5 Pooling across partners

Outbreaks from all partners are pooled for the primary analysis, with the
bootstrap resampling units within partners. Heterogeneity is shown with each
partner's difference and interval side by side. No partner is left out because
of its results.

### 9.6 Missing data

Missing weeks are part of what is being tested and are not imputed. A reference
outbreak at a unit or disease missing from the reports file is counted and
reported, and excluded from the outcomes.

## 10. Sample size

The primary test compares paired proportions. With Connor's (1987) formula, at a
two-sided 5% level and 80% power:

| Outbreaks found by EpiSphere only | By the current rule only | Outbreaks needed |
|---|---|---|
| 30% | 3% | 34 |
| 25% | 5% | 57 |
| **20%** | **5%** | **85** |
| 15% | 5% | 155 |
| 10% | 3% | 206 |

**Planning assumption: 85 reference outbreaks in the pooled evaluation
periods.** It assumes EpiSphere finds 20% of outbreaks that the current rule
misses and the current rule finds 5% that EpiSphere misses. That is a 15-point
gain, smaller than most gains in the simulation trials where missed weeks'
cases arrive late (6 to 35 points against established methods). The exact test is slightly more conservative than the formula, so 85
is a minimum.

Partners are added until the pooled evaluation periods hold 85 reference
outbreaks. Results from sites analysed earlier are published as each finishes,
labelled descriptive. The primary test is run once, on the pooled data, when 85
is reached. If 85 cannot be reached, the pooled result is published as
descriptive and the method stays on trial.

Counts are computed by `outbreaks_needed()` in `research/partner.py`, and checked
in `tests/test_partner.py`.

## 11. Phase 2: a silent prospective run

After Phase 1 at a site, and only with the partner's agreement:

- EpiSphere runs each week on that week's reports for at least 26 weeks, with the
  settings fixed in Phase 1. It runs on a computer the partner controls.
- Its signals are written to a file whose checksum is recorded each week, and
  they are not shown to anyone who decides on a response. Routine surveillance
  carries on as before.
- At the end, the panel compiles the reference standard for the period as in
  section 6, without seeing the sealed file. The analysis is then run as in
  section 9, with the Phase 1 weeks as the calibration period.

## 12. Ethics, data protection and governance

- The data are aggregated weekly counts with no information about any person.
  Each partner obtains approval, or a written waiver, from the research ethics
  body that covers its data. In Zambia that means an accredited research ethics
  committee and authority from the National Health Research Authority.
- A data sharing agreement with each partner states that the data stay the
  partner's property. They are used only for this trial and deleted or returned
  at its end.
- **The analysis can run on the partner's own computer**, so that no report ever
  leaves it. Only the totals in `results.json` and `results.md` are shared, and
  only with the partner's consent. The per-outbreak file `detail.csv`, which
  names units, stays with the partner unless they decide otherwise.
- Health unit names are not published without the partner's consent.
- A partner may withdraw its data at any time before publication.

## 13. Reproducibility

- The analysis is frozen at the commit that first added this protocol and
  `research/partner.py`. Every result quotes that commit's hash.
- Before receiving data, anyone can rehearse the whole analysis on simulated
  reports: `python research/partner.py --rehearse --out rehearsal`. Its
  reference list covers only the evaluation years (the simulator does not record
  its older outbreaks), so its calibration-period alarm rates are inflated.
  Real reference lists must cover both periods (section 6.4).
- Every result records the commit, EpiSphere's method version, the software
  versions and the SHA-256 checksums of both input files. Given the same files,
  anyone can rerun the script and check that the results are identical.

## 14. When "On trial" becomes "Confirmed"

EpiSphere is published as **On trial** until all of the following hold:

1. the pooled primary analysis, with at least 85 reference outbreaks, gives the
   verdict **Better** against the districts' current rules;
2. no secondary comparison against improved Farrington or seasonal regression is
   **Worse**;
3. a body outside the Africa Public Health Task Force has confirmed the result in
   writing. That body can be a ministry, a national public health institute, a WHO
   office or an independent research group, and none of its people involved may
   be task force members. It confirms by either:
   - running this protocol on its own data and reporting the result; or
   - rerunning the frozen analysis on a partner's locked files and obtaining
     identical results.

The website then names that body, the date and a link to its confirmation. If
condition 1 or 2 fails, the results are published as they are. The method stays
on trial, and its description says what was found.

## 15. Publication and authorship

- Every result is published, whatever it shows: on the task force website, in
  this repository, and in a peer-reviewed journal, with a preprint.
- Reporting follows STARD 2015 and RECORD. The draft is generated from the
  results files, as for the simulation trials.
- Authorship follows the ICMJE criteria. Each partner's staff who compiled the
  reference standard or contributed data and meet those criteria are authors.
- No partner is named without its consent.

## 16. Roles and timeline

| Step | Who | When |
|---|---|---|
| Send the frozen protocol's commit hash to the partner | Task force | Before the first data transfer |
| Approvals and data sharing agreement | Partner, with task force | Before data transfer |
| Model checks and description of the data (sections 5, 7) | Task force or partner | Week 1 to 2 after transfer |
| Compile and lock the reference standard (section 6) | Partner's panel | Week 2 to 8, in parallel |
| Run the analysis; share totals | Partner or task force, on the partner's computer if preferred | After the lock |
| Blinded review of unmatched alarms (6.5) | Partner's panel | After the primary analysis |
| Phase 2, optional (section 11) | Partner, with task force | 26 weeks or more |

To join, partners can contact the task force through
<https://moseschisunka.github.io/Africa-Public-Health-Task-Force/breakthroughs/#access>.

## 17. Deviations

Every change after this protocol was frozen is listed here, with its date and
reason. None yet.

## 18. References

- Benchimol EI, Smeeth L, Guttmann A, et al. (2015). The REporting of studies Conducted using Observational Routinely-collected health Data (RECORD) statement. *PLoS Med* 12(10):e1001885.
- Bossuyt PM, Reitsma JB, Bruns DE, et al. (2015). STARD 2015: an updated list of essential items for reporting diagnostic accuracy studies. *BMJ* 351:h5527.
- Buehler JW, Hopkins RS, Overhage JM, Sosin DM, Tong V (2004). Framework for evaluating public health surveillance systems for early detection of outbreaks: recommendations from the CDC Working Group. *MMWR Recomm Rep* 53(RR-5):1–11.
- Cohen J (1960). A coefficient of agreement for nominal scales. *Educ Psychol Meas* 20:37–46.
- Connor RJ (1987). Sample size for testing differences in proportions for the paired-sample design. *Biometrics* 43:207–211.
- Efron B, Tibshirani RJ (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
- Farrington CP, Andrews NJ, Beale AD, Catchpole MA (1996). A statistical algorithm for the early detection of outbreaks of infectious disease. *J R Stat Soc A* 159:547–563.
- German RR, Lee LM, Horan JM, et al. (2001). Updated guidelines for evaluating public health surveillance systems. *MMWR Recomm Rep* 50(RR-13):1–35.
- Holm S (1979). A simple sequentially rejective multiple test procedure. *Scand J Stat* 6:65–70.
- Hutwagner L, Thompson W, Seeman GM, Treadwell T (2003). The bioterrorism preparedness and response Early Aberration Reporting System (EARS). *J Urban Health* 80(Suppl 1):i89–i96.
- Kleinman KP, Abrams AM (2006). Assessing surveillance using sensitivity, specificity and timeliness. *Stat Methods Med Res* 15:445–464.
- McNemar Q (1947). Note on the sampling error of the difference between correlated proportions or percentages. *Psychometrika* 12:153–157.
- Noufaily A, Enki DG, Farrington P, Garthwaite P, Andrews N, Charlett A (2013). An improved algorithm for outbreak detection in multiple surveillance systems. *Stat Med* 32:1206–1222.
- Serfling RE (1963). Methods for current statistical analysis of excess pneumonia-influenza deaths. *Public Health Rep* 78:494–506.
- Wilson EB (1927). Probable inference, the law of succession, and statistical inference. *J Am Stat Assoc* 22:209–212.
- World Health Organization Regional Office for Africa (2019). *Technical Guidelines for Integrated Disease Surveillance and Response in the African Region*, third edition. Brazzaville.
