# Detection benchmark

Simulated data: 60 health units per disease pattern, each with five years of history and two test years containing two outbreaks of known date and size. About 8% of weekly reports are missing. These are not real surveillance data. Re-run with `python core/benchmark.py --write`.

Sizes are the peak of the outbreak measured in the unit's usual week-to-week spread: small is 2, medium 4, large 8.

### New core

| Disease pattern | Outbreaks found | Small | Medium | Large | Weeks to first flag | False flags per unit per year |
|---|---|---|---|---|---|---|
| a common seasonal disease in a district, about 120 cases a week | 85% | 62% | 92% | 100% | 2.0 | 0.6 |
| a steady disease, about 20 cases a week | 82% | 48% | 98% | 100% | 2.0 | 0.7 |
| a few cases most weeks, about 3 | 85% | 65% | 90% | 100% | 2.0 | 0.7 |
| a case every few weeks | 88% | 82% | 88% | 95% | 2.0 | 0.5 |

### Common practice: mean plus two standard deviations of the last eight weeks

| Disease pattern | Outbreaks found | Small | Medium | Large | Weeks to first flag | False flags per unit per year |
|---|---|---|---|---|---|---|
| a common seasonal disease in a district, about 120 cases a week | 82% | 60% | 88% | 98% | 1.0 | 5.0 |
| a steady disease, about 20 cases a week | 88% | 68% | 95% | 100% | 1 | 3.0 |
| a few cases most weeks, about 3 | 91% | 72% | 100% | 100% | 1 | 3.3 |
| a case every few weeks | 88% | 82% | 88% | 95% | 2.0 | 0.5 |

### Current EpiSphere engine (backend/app/ml), 10 units per pattern

| Disease pattern | Outbreaks found | Small | Medium | Large | Weeks to first flag | False flags per unit per year |
|---|---|---|---|---|---|---|
| a common seasonal disease in a district, about 120 cases a week | 100% | 100% | 100% | 100% | 1.0 | 41.4 |
| a steady disease, about 20 cases a week | 100% | 100% | 100% | 100% | 1.0 | 37.2 |
| a few cases most weeks, about 3 | 100% | 100% | 100% | 100% | 1.0 | 22.0 |
| a case every few weeks | 100% | 100% | 100% | 100% | 1.0 | 9.8 |


The current engine was run the way its own service runs it: every day, on the last 60 days of daily counts, with a week counted as flagged if any of its days was. It finds every outbreak only because it flags most weeks. Run it yourself with `python core/benchmark.py --legacy --legacy-units 10` (about 20 minutes; needs numpy, pandas and scikit-learn).

## How to read this

A district officer watching 20 facilities and 10 diseases follows 200 series. At 0.6 false flags per series per year that is about two false flags a week across the district, which a person can check. At 3 to 5 it is twelve to twenty a week, and at 20 to 40 it is more than a hundred a week, which nobody can.

Small outbreaks, whose peak is only twice the usual week-to-week spread, are hard for any method to see in a single unit. The new core finds about half to two thirds of them; common practice finds a few more at five to eight times the false flags for the three commoner patterns.
