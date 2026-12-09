# Exploratory comparison: no late reports

Exploratory, not confirmatory: these runs guided the design of EpiSphere and were made with the code as it stood just before commit b9f4534 (before reports that followed silent weeks were left out of the baselines). The confirmatory results are in [trials.md](trials.md). Reproduce with `python research/bakeoff.py --units 40 --late 0` on commit b9f4534 with `clean_history: bool = False` in `episphere/detect.py` (the same method as the code then).

Simulated reports: 40 units for each of four disease patterns in the test group, and as many again, with other seeds, to set each method's strictness. No report is ever late. Every method is held to 0.6 false flags per unit per year, over all four patterns together.

| Method | Outbreaks found (95% CI) | Small | Medium | Large | Found within two weeks | False flags per unit per year, by pattern |
|---|---|---|---|---|---|---|
| The engine before this review | 88% (84% to 91%) | 70% | 95% | 98% | 57% | 0.5 to 0.9 |
| EpiSphere | 86% (82% to 90%) | 70% | 92% | 97% | 53% | 0.5 to 0.9 |
| Mean + 2 SD of the last 8 weeks | 53% (47% to 58%) | 30% | 52% | 76% | 39% | 0.4 to 0.8 |
| EARS C2 | 61% (55% to 66%) | 33% | 60% | 89% | 39% | 0.3 to 1.1 |
| EARS C3 | 58% (53% to 63%) | 27% | 59% | 88% | 28% | 0.0 to 1.4 |
| Farrington (1996) | 73% (68% to 78%) | 43% | 81% | 95% | 47% | 0.3 to 0.9 |
| Improved Farrington (Noufaily 2013) | 84% (80% to 88%) | 60% | 93% | 98% | 56% | 0.4 to 0.8 |
| Seasonal regression | 88% (84% to 91%) | 68% | 97% | 98% | 58% | 0.5 to 0.8 |
| Isolation forest (machine learning) | 81% (76% to 85%) | 49% | 94% | 98% | 54% | 0.6 to 0.7 |
| Gradient-boosted trees (machine learning) | 83% (79% to 87%) | 57% | 94% | 98% | 55% | 0.5 to 1.0 |
| Neural network (machine learning) | 80% (75% to 84%) | 48% | 93% | 98% | 54% | 0.4 to 0.6 |
