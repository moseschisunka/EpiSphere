# EpiSphere core

One question, answered every week: **does this week's count need a person to look?**

A health unit reports how many cases of a disease it saw each week. The core
compares this week with what is usual for that unit at that time of year and
answers in a sentence an officer can act on.

```python
from episphere_core import assess

weekly_counts = [18, 22, 19, None, 21, ...]   # oldest first; None = no report that week
result = assess(weekly_counts)

result.status   # 'signal', 'expected', 'no_report' or 'too_little_history'
result.reason   # "61 cases reported. About 20 would be usual for this week of the year, and more than 34 is rare."
```

For diseases where one case must be checked at once, such as cholera, pass `any_case=True`.

## What it will not do

- **Treat a missing report as zero cases.** A silent unit is reported as silent,
  and its silent weeks are left out of what counts as usual.
- **Call the yearly peak an outbreak.** It learns each unit's season from the
  same weeks in earlier years.
- **Let an old outbreak raise the bar.** Past weeks that were far above the rest
  count for less.
- **Hide how it decided.** Every answer carries the count, what was usual, the
  line it was compared with and the rule that fired. All settings are in one
  place, `Settings` in `episphere_core/detect.py`.

It needs no patient records, only weekly counts, and no software beyond Python itself.

## Does it work?

`BENCHMARK.md` holds the test record: outbreaks found, weeks to the first flag
and false flags per unit per year, beside common practice and the earlier engine.
The test data are simulated, because that is the only way to know exactly when
each outbreak began. Testing on real historical reports is the next step.

```bash
python core/benchmark.py            # print the table
python core/benchmark.py --write    # save it to core/BENCHMARK.md
python -m pytest core/tests         # the rules the core must always keep
```

A signal is a reason to check, not a declared outbreak.
