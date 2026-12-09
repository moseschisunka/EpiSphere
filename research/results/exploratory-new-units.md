# Exploratory comparison: units with little history

Exploratory, made with the code just before commit b9f4534. Reproduce with `python research/new_units.py 30` on commit b9f4534 with `clean_history: bool = False` in `episphere/detect.py`. Confirmatory result: trial T4 in [trials.md](trials.md).

```
EpiSphere, the unit alone                                      found 64%  small 34%  medium 70%  large 88%  in two weeks 33%  false flags/unit/year 0.1 to 1.4
EpiSphere with the district's season                           found 82%  small 57%  medium 94%  large 95%  in two weeks 55%  false flags/unit/year 0.5 to 0.8
Gradient-boosted trees across the district (machine learning)  found 56%  small 14%  medium 58%  large 97%  in two weeks 33%  false flags/unit/year 0.1 to 1.0
```
