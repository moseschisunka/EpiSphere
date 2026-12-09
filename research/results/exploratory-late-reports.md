# Exploratory comparison: late reports

Exploratory, not confirmatory: these runs guided the design of EpiSphere and were made with the code as it stood just before commit b9f4534 (before reports that followed silent weeks were left out of the baselines). The confirmatory results are in [trials.md](trials.md). Reproduce with `python research/bakeoff.py --units 40` on commit b9f4534 with `clean_history: bool = False` in `episphere/detect.py` (the same method as the code then).

Simulated reports: 40 units for each of four disease patterns in the test group, and as many again, with other seeds, to set each method's strictness. Half of the weeks with no report send their cases with the next report. Every method is held to 0.6 false flags per unit per year, over all four patterns together.

| Method | Outbreaks found (95% CI) | Small | Medium | Large | Found within two weeks | False flags per unit per year, by pattern |
|---|---|---|---|---|---|---|
| The engine before this review | 78% (74% to 83%) | 46% | 90% | 99% | 43% | 0.1 to 1.0 |
| EpiSphere | 85% (81% to 89%) | 66% | 92% | 98% | 53% | 0.4 to 0.9 |
| Mean + 2 SD of the last 8 weeks | 38% (33% to 44%) | 19% | 39% | 57% | 25% | 0.3 to 0.9 |
| EARS C2 | 52% (46% to 57%) | 25% | 50% | 79% | 30% | 0.2 to 1.1 |
| EARS C3 | 50% (44% to 55%) | 25% | 45% | 79% | 22% | 0.0 to 1.5 |
| Farrington (1996) | 59% (53% to 64%) | 24% | 62% | 91% | 31% | 0.2 to 1.2 |
| Improved Farrington (Noufaily 2013) | 66% (60% to 71%) | 25% | 73% | 98% | 37% | 0.2 to 1.3 |
| Seasonal regression | 73% (68% to 78%) | 38% | 82% | 99% | 42% | 0.2 to 1.3 |
| Isolation forest (machine learning) | 70% (65% to 75%) | 32% | 79% | 98% | 39% | 0.5 to 0.9 |
| Gradient-boosted trees (machine learning) | 69% (64% to 74%) | 39% | 69% | 99% | 40% | 0.3 to 1.0 |
| Neural network (machine learning) | 69% (64% to 74%) | 38% | 71% | 98% | 38% | 0.3 to 1.1 |
