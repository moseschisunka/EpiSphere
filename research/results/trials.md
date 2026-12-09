# Trial results

On trial: simulated reports only. Protocol: [TRIALS.md](../TRIALS.md).

**Main protocol (T1–T5):** 27 pre-specified comparisons; 25 came out as the protocol hoped, 2 did not. Produced by `python research/trials.py` with Python 3.13.18, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.9.1, from commit f6d03963dfdd (flagged as having uncommitted changes; see protocol deviation 4). Seeds from 1,000,000. Checksum of these results (SHA-256): `66d83e4f0df34e72`.

**T6 (amendment 1):** 2 pre-specified comparisons; 2 came out as the protocol hoped, 0 did not. Added with `python research/trials.py --add T6` with Python 3.13.18, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.9.1, from commit 1048213df604 (flagged as having uncommitted changes; see protocol deviation 4). Checksum (SHA-256): `ad9c484135b6d8e6`.

**T7 (amendment 2):** 4 pre-specified comparisons; 4 came out as the protocol hoped, 0 did not. Added with `python research/trials.py --add T7` with Python 3.13.18, numpy 2.5.5, scipy 1.18.1, scikit-learn 1.9.1, from commit ef5ca178f4be (flagged as having uncommitted changes; see protocol deviation 4). Checksum (SHA-256): `77220aba6c8dbc31`.

Every method is held to 0.6 false flags per unit per year, set on separate simulated units. MCSE: Monte Carlo standard error, in points. p: exact McNemar test on the outbreaks the two methods disagreed on, corrected with the Holm method within its family: the main protocol, and each amendment on its own.

### T1. The catch-up rule

| Condition | Comparator | Outbreaks | Ours found (MCSE) | Comparator found (MCSE) | Difference, points (95% CI) | Found only by ours / only by comparator | p (Holm) | Ours ahead in | Hypothesis | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 0% of missed weeks' cases carried | EpiSphere without the catch-up rule | 2,000 | 85.0% (0.5) | 86.7% (0.6) | -1.8 (-2.3 to -1.2) | 14 / 49 | 7.8e-05 | 0% of 10 | As good | **As good** |
| 25% of missed weeks' cases carried | EpiSphere without the catch-up rule | 2,000 | 85.8% (0.6) | 82.8% (0.8) | +3.0 (+1.9 to +4.1) | 87 / 27 | 1.2e-07 | 90% of 10 | Better | **Better** |
| 50% of missed weeks' cases carried | EpiSphere without the catch-up rule | 2,000 | 86.8% (0.7) | 78.9% (0.5) | +7.9 (+6.5 to +9.4) | 185 / 26 | 1.4e-29 | 100% of 10 | Better | **Better** |
| 75% of missed weeks' cases carried | EpiSphere without the catch-up rule | 2,000 | 87.6% (0.8) | 76.6% (0.4) | +10.9 (+8.8 to +13.1) | 247 / 28 | 1e-43 | 100% of 10 | Better | **Better** |
| 100% of missed weeks' cases carried | EpiSphere without the catch-up rule | 2,000 | 88.0% (0.7) | 75.5% (0.6) | +12.5 (+10.6 to +14.4) | 282 / 32 | 7.2e-50 | 100% of 10 | Better | **Better** |

### T2. Leaving catch-up reports out of the baseline

| Condition | Comparator | Outbreaks | Ours found (MCSE) | Comparator found (MCSE) | Difference, points (95% CI) | Found only by ours / only by comparator | p (Holm) | Ours ahead in | Hypothesis | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 50% of missed weeks' cases carried | EpiSphere learning from every report | 2,000 | 86.8% (0.7) | 86.3% (0.8) | +0.5 (-0.6 to +1.6) | 37 / 27 | 0.52 | 50% of 10 | As good or Better | **As good** |
| 100% of missed weeks' cases carried | EpiSphere learning from every report | 2,000 | 88.0% (0.7) | 86.3% (0.7) | +1.7 (+0.8 to +2.5) | 61 / 28 | 0.0031 | 80% of 10 | As good or Better | **Better** |

Secondary outcome: share of ordinary weeks above the single-week line at the stated setting, where 1% is promised.

| Condition | Ours | Comparator | Rarest pattern: ours | Rarest pattern: comparator |
|---|---|---|---|---|
| 50% of missed weeks' cases carried | 1.06% | 0.65% | — | — |
| 100% of missed weeks' cases carried | 1.13% | 0.55% | — | — |

### T3. EpiSphere against established methods

| Condition | Comparator | Outbreaks | Ours found (MCSE) | Comparator found (MCSE) | Difference, points (95% CI) | Found only by ours / only by comparator | p (Holm) | Ours ahead in | Hypothesis | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| no late reports, 3% of weeks missing | Improved Farrington (Noufaily et al., 2013) | 2,000 | 86.8% (0.8) | 84.8% (0.7) | +2.0 (+0.3 to +3.6) | 115 / 76 | 0.023 | 80% of 10 | As good | **Better** |
| no late reports, 3% of weeks missing | Seasonal regression (Serfling type) | 2,000 | 86.8% (0.8) | 86.4% (0.5) | +0.4 (-2.0 to +2.8) | 107 / 99 | 0.63 | 50% of 10 | As good | **As good** |
| no late reports, 3% of weeks missing | Farrington (1996) | 2,000 | 86.8% (0.8) | 76.2% (0.8) | +10.7 (+8.6 to +12.7) | 259 / 46 | 5.7e-36 | 100% of 10 | Better | **Better** |
| no late reports, 3% of weeks missing | EARS C2 | 2,000 | 86.8% (0.8) | 61.3% (0.9) | +25.5 (+22.8 to +28.2) | 564 / 54 | 1e-106 | 100% of 10 | Better | **Better** |
| no late reports, 15% of weeks missing | Improved Farrington (Noufaily et al., 2013) | 2,000 | 82.0% (0.9) | 83.4% (0.6) | -1.4 (-3.6 to +0.7) | 96 / 125 | 0.18 | 10% of 10 | As good | **Inconclusive** (not as hoped) |
| no late reports, 15% of weeks missing | Seasonal regression (Serfling type) | 2,000 | 82.0% (0.9) | 85.2% (0.9) | -3.3 (-6.3 to -0.3) | 97 / 163 | 0.00031 | 10% of 10 | As good | **Worse** (not as hoped) |
| no late reports, 15% of weeks missing | Farrington (1996) | 2,000 | 82.0% (0.9) | 73.9% (1.1) | +8.0 (+6.1 to +9.9) | 249 / 89 | 1.1e-17 | 100% of 10 | Better | **Better** |
| no late reports, 15% of weeks missing | EARS C2 | 2,000 | 82.0% (0.9) | 57.9% (1.0) | +24.1 (+21.2 to +27.0) | 551 / 69 | 6e-93 | 100% of 10 | Better | **Better** |
| half of missed weeks carried, 3% of weeks missing | Improved Farrington (Noufaily et al., 2013) | 2,000 | 87.1% (0.9) | 79.4% (0.9) | +7.7 (+4.9 to +10.5) | 202 / 48 | 1.4e-22 | 100% of 10 | Better | **Better** |
| half of missed weeks carried, 3% of weeks missing | Seasonal regression (Serfling type) | 2,000 | 87.1% (0.9) | 81.4% (0.9) | +5.6 (+2.9 to +8.4) | 172 / 59 | 4.8e-13 | 90% of 10 | Better | **Better** |
| half of missed weeks carried, 3% of weeks missing | Farrington (1996) | 2,000 | 87.1% (0.9) | 70.9% (1.1) | +16.2 (+12.9 to +19.4) | 358 / 35 | 2.8e-67 | 100% of 10 | Better | **Better** |
| half of missed weeks carried, 3% of weeks missing | EARS C2 | 2,000 | 87.1% (0.9) | 58.7% (0.7) | +28.4 (+25.9 to +30.8) | 618 / 51 | 2.5e-123 | 100% of 10 | Better | **Better** |
| half of missed weeks carried, 15% of weeks missing | Improved Farrington (Noufaily et al., 2013) | 2,000 | 84.5% (0.9) | 61.6% (0.8) | +22.9 (+20.0 to +25.7) | 510 / 53 | 1.8e-93 | 100% of 10 | Better | **Better** |
| half of missed weeks carried, 15% of weeks missing | Seasonal regression (Serfling type) | 2,000 | 84.5% (0.9) | 65.9% (0.5) | +18.6 (+16.4 to +20.8) | 440 / 68 | 2e-66 | 100% of 10 | Better | **Better** |
| half of missed weeks carried, 15% of weeks missing | Farrington (1996) | 2,000 | 84.5% (0.9) | 54.7% (1.2) | +29.8 (+26.2 to +33.3) | 645 / 50 | 2.3e-131 | 100% of 10 | Better | **Better** |
| half of missed weeks carried, 15% of weeks missing | EARS C2 | 2,000 | 84.5% (0.9) | 49.3% (0.8) | +35.1 (+31.7 to +38.5) | 745 / 43 | 6.4e-165 | 100% of 10 | Better | **Better** |

### T4. Units with less than two years of reports

| Condition | Comparator | Outbreaks | Ours found (MCSE) | Comparator found (MCSE) | Difference, points (95% CI) | Found only by ours / only by comparator | p (Holm) | Ours ahead in | Hypothesis | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| districts of 12 units, 4 of them new | EpiSphere on the unit alone | 1,680 | 80.5% (0.7) | 56.1% (1.5) | +24.3 (+20.9 to +27.8) | 427 / 18 | 2.7e-101 | 100% of 10 | Better | **Better** |

### T5. Machine learning

| Condition | Comparator | Outbreaks | Ours found (MCSE) | Comparator found (MCSE) | Difference, points (95% CI) | Found only by ours / only by comparator | p (Holm) | Ours ahead in | Hypothesis | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| half of missed weeks carried, 8% of weeks missing | Gradient-boosted trees (machine learning) | 600 | 87.8% (0.9) | 68.7% (0.7) | +19.2 (+12.3 to +26.0) | 129 / 14 | 2.5e-23 | 100% of 3 | As good or Better | **Better** |
| half of missed weeks carried, 8% of weeks missing | Neural network (machine learning) | 600 | 87.8% (0.9) | 69.5% (0.5) | +18.3 (+12.7 to +23.9) | 124 / 14 | 3.7e-22 | 100% of 3 | As good or Better | **Better** |
| half of missed weeks carried, 8% of weeks missing | Isolation forest (machine learning) | 600 | 87.8% (0.9) | 68.8% (1.2) | +19.0 (+16.5 to +21.5) | 128 / 14 | 4.2e-23 | 100% of 3 | As good or Better | **Better** |

### T6. A floor on what counts as a past outbreak (amendment 1)

| Condition | Comparator | Outbreaks | Ours found (MCSE) | Comparator found (MCSE) | Difference, points (95% CI) | Found only by ours / only by comparator | p (Holm) | Ours ahead in | Hypothesis | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| no late reports, 8% of weeks missing | EpiSphere | 2,000 | 83.0% (0.6) | 85.0% (0.5) | -1.9 (-2.4 to -1.4) | 9 / 47 | 5.1e-07 | 0% of 10 | As good or Better | **As good** |
| half of missed weeks carried, 8% of weeks missing | EpiSphere | 2,000 | 84.7% (0.6) | 86.8% (0.7) | -2.1 (-2.9 to -1.3) | 13 / 55 | 5.1e-07 | 0% of 10 | As good or Better | **As good** |

Secondary outcome: share of ordinary weeks above the single-week line at the stated setting, where 1% is promised.

| Condition | Ours | Comparator | Rarest pattern: ours | Rarest pattern: comparator |
|---|---|---|---|---|
| no late reports, 8% of weeks missing | 0.88% | 0.98% | 0.40% | 0.81% |
| half of missed weeks carried, 8% of weeks missing | 0.94% | 1.06% | 0.43% | 0.92% |

### T7. EpiSphere set as its model checks advise (amendment 2)

| Condition | Comparator | Outbreaks | Ours found (MCSE) | Comparator found (MCSE) | Difference, points (95% CI) | Found only by ours / only by comparator | p (Holm) | Ours ahead in | Hypothesis | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| no late reports, 3% of weeks missing | Improved Farrington (Noufaily et al., 2013) | 2,000 | 86.5% (0.7) | 84.4% (0.7) | +2.2 (-0.2 to +4.6) | 108 / 64 | 0.0039 | 80% of 10 | As good | **Better** |
| no late reports, 3% of weeks missing | Seasonal regression (Serfling type) | 2,000 | 86.5% (0.7) | 86.7% (1.0) | -0.1 (-2.1 to +1.9) | 86 / 88 | 0.94 | 50% of 10 | As good | **As good** |
| no late reports, 15% of weeks missing | Improved Farrington (Noufaily et al., 2013) | 2,000 | 85.0% (0.6) | 83.5% (1.0) | +1.5 (-0.9 to +4.0) | 101 / 70 | 0.065 | 70% of 10 | As good | **As good** |
| no late reports, 15% of weeks missing | Seasonal regression (Serfling type) | 2,000 | 85.0% (0.6) | 85.8% (1.0) | -0.8 (-2.7 to +1.1) | 84 / 100 | 0.54 | 40% of 10 | As good | **As good** |
