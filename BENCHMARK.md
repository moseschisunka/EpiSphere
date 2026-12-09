# Detection benchmark

Simulated data: 60 health units per disease pattern, each with five years of history and two test years containing two outbreaks of known date and size. About 8% of weekly reports are missing. These are not real surveillance data. Re-run with `python benchmark.py --write`.

Sizes are the peak of the outbreak measured in the unit's usual week-to-week spread: small is 2, medium 4, large 8.

### EpiSphere

| Disease pattern | Outbreaks found | Small | Medium | Large | Weeks to first flag | False flags per unit per year |
|---|---|---|---|---|---|---|
| a common seasonal disease in a district, about 120 cases a week | 86% | 70% | 90% | 98% | 2 | 0.5 |
| a steady disease, about 20 cases a week | 87% | 65% | 95% | 100% | 2.0 | 0.7 |
| a few cases most weeks, about 3 | 85% | 65% | 90% | 100% | 2.0 | 0.6 |
| a case every few weeks | 92% | 80% | 98% | 98% | 2.0 | 0.6 |

### Common practice: mean plus two standard deviations of the last eight weeks

| Disease pattern | Outbreaks found | Small | Medium | Large | Weeks to first flag | False flags per unit per year |
|---|---|---|---|---|---|---|
| a common seasonal disease in a district, about 120 cases a week | 74% | 50% | 80% | 92% | 2 | 5.0 |
| a steady disease, about 20 cases a week | 82% | 68% | 80% | 100% | 1 | 3.4 |
| a few cases most weeks, about 3 | 92% | 78% | 100% | 98% | 1.0 | 3.4 |
| a case every few weeks | 91% | 80% | 98% | 95% | 2 | 0.5 |

### The engine EpiSphere used before (removed), 10 units per pattern

| Disease pattern | Outbreaks found | Weeks to first flag | False flags per unit per year |
|---|---|---|---|
| a common seasonal disease in a district, about 120 cases a week | 100% | 1.0 | 41.4 |
| a steady disease, about 20 cases a week | 100% | 1.0 | 37.2 |
| a few cases most weeks, about 3 | 100% | 1.0 | 22.0 |
| a case every few weeks | 100% | 1.0 | 9.8 |

## How to read this

A district officer watching 20 units and 10 diseases follows 200 series. At 0.6 false flags per series per year that is about two false flags a week across the district, which a person can check. At 3 to 5 it is twelve to twenty a week, and at 20 to 40 it is more than a hundred a week, which nobody can.

The earlier engine found every outbreak only because it flagged most weeks. It was run the way its own service ran it: every day, on the last 60 days of daily counts, with a week counted as flagged if any of its days was. Its figures are a record: the engine has been removed, and the script that measured it is in this repository's history at commit bc45515.

Small outbreaks, whose peak is only twice the usual week-to-week spread, are hard for any method to see in a single unit. EpiSphere finds about half to two thirds of them; common practice finds a few more at five to eight times the false flags for the three commoner patterns.

## What this does not show

These are simulated reports. They were built to behave like real ones (a season, a slow drift, more bounce than chance alone gives, missing weeks, an old outbreak in the history), but real reports are messier: late reporting, changes in who counts and how, and outbreaks that do not rise and fall smoothly. Until the same test is run on real historical reports with outbreaks of known date, these figures say the method is sound, not that it is proven in the field.
