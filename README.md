# EpiSphere

**Know which health units to call this week.**

EpiSphere is for the district surveillance officer who receives hundreds of weekly disease counts and has to decide which ones to follow up. It reads the counts every health unit reported, compares each one with what is usual for that unit at that time of year, and lists the few that a person should check. It also lists the units that sent nothing, because a missing report is not zero cases.

- **[Try it on your own data](https://moseschisunka.github.io/EpiSphere/try/)**, in your browser. Nothing to install, and your reports stay on your computer.
- [See it with made-up data](https://moseschisunka.github.io/EpiSphere/demo/) first.
- [What it is for, and why it matters now](https://moseschisunka.github.io/EpiSphere/).

Then [tell us](#tell-us-how-it-went) whether it worked and what to improve.

EpiSphere is owned by the **Africa Public Health Task Force** and is open source under the GNU AGPL, version 3. See [Ownership and licence](#ownership-and-licence).

![This week: signals to settle, silent units and reports received](docs/this-week.png)

*Every unit and number in these pictures is made up. The demonstration data says so on every screen.*

## The one job

Surveillance exists to shorten the time between the first cases and the response. Everything in EpiSphere serves that, and anything that did not was removed.

Each week it answers three questions:

1. **Which counts are above what is usual?** These are signals. Each one comes with the count, what would be usual, the line it was compared with, and a sentence saying why it was raised.
2. **Which units went silent?** A unit that usually reports and has stopped may be the one with the problem.
3. **What did we find when we checked?** Each signal is recorded as being checked, a real rise, or not an outbreak, with a note. The record stays with the signal.

A signal is a reason to check. It is not a declared outbreak.

## Try it on your own data, in your browser

Open <https://moseschisunka.github.io/EpiSphere/try/>, choose **Add reports**, and give it a CSV file of weekly counts. The file format is described [below](#use-it-on-your-own-computer).

This copy of EpiSphere runs inside your browser. The website it comes from only serves files: it has no way to receive your reports, and they are never sent to it or to anyone else. They are kept in your browser's own storage on that computer, so they are still there when you come back. From the bar at the top you can save a copy of them as a file, or remove them from the browser.

A file saved this way opens in the copy that runs on your own computer, so you can start in the browser and move later.

## Tell us how it went

EpiSphere gets better only when the people who do this work tell us what happened. After you try it on your own counts, tell us three things:

1. Did the signals match what you already knew about those weeks?
2. What did it miss, and what did it flag that turned out to be nothing?
3. What was hard, and what would you change?

[Open an issue](https://github.com/moseschisunka/EpiSphere/issues/new/choose), or use the form on the [task force's website](https://moseschisunka.github.io/Africa-Public-Health-Task-Force/software/#feedback). Tell us in words. Please do not send patient details.

## See it with made-up data on your own computer

EpiSphere needs Python 3.10 or newer and nothing else. There is nothing to install, no database server, and no internet connection is needed once you have the files.

```bash
python -m episphere demo
```

Then open <http://localhost:8765/> in a browser on the same computer. The demonstration fills a separate file with made-up reports from twelve made-up units, so you can see signals, silent units and the two-year charts.

## The website

EpiSphere's website is written as plain files, for a host that only serves files, such as GitHub Pages:

```bash
python -m episphere demo-site --out site
```

It has three parts: the front page, the demonstration (the real screens on made-up data, where nothing can be saved), and the copy that runs in a visitor's browser. Only the made-up demonstration is ever written into those files; there is no option to publish a district's own reports.

The copy that runs in the browser uses [Pyodide](https://pyodide.org/), which is Python built for web browsers. With `--runtime FOLDER` the site carries its own copy of Pyodide and asks no other website for anything; without it, the page fetches Pyodide from a public CDN.

## Use it on your own computer

```bash
python -m episphere serve --db mydistrict.db
```

Open <http://localhost:8765/>, choose **Add reports**, and give it a CSV file with one count on each row:

| unit | disease | week | cases |
|---|---|---|---|
| Chanda Clinic | Malaria | 2026W48 | 41 |
| Chanda Clinic | Measles | 2026W48 | 0 |
| Mwila Health Post | Malaria | 2026W48 | 17 |

Columns can be in any order. These column names also work: facility, organisation unit; data element; period, date; value, count. A week can be written `2026W48`, `2026-W48`, or as any date in that week.

Before anything is saved you see exactly what will be added, what would correct a count already held, and which rows were refused and why. Rules it keeps:

- A row it cannot read is refused, never guessed.
- A blank count means no report, not zero.
- Adding the same file twice changes nothing.
- A corrected count keeps its old value on record.
- A file is saved whole or not at all.

The more history you add, the better. With about two years or more, EpiSphere learns each unit's season. With less, it falls back to recent weeks and says so.

Everything is kept in the one file you name with `--db`. Back that file up. It holds weekly counts only: there is no table for patients and nowhere to type a patient's name.

The same work can be done from a terminal:

```bash
python -m episphere import reports.csv --db mydistrict.db --check
```

```bash
python -m episphere import reports.csv --db mydistrict.db
```

```bash
python -m episphere review --db mydistrict.db
```

## Finding your way around

| Screen | What it is for |
|---|---|
| **This week** | The signals still to settle, the silent units, and how many reports came in. The four numbers at the top are links to what they count. |
| **A signal** | The two-year chart with the usual range behind it, a checklist for the call, the form to record what you found, the other diseases at that unit and the same disease in other units. **Next new signal** takes you through the week's list without going back. |
| **All units** | Every unit and disease for the week in one table. Find a unit by name, or show only the units with a signal or no report. |
| **Add reports** | Three steps: choose a file, check what it holds, save. |
| **How it works** | The method in plain words, the test record, and what it cannot tell you. |
| **Model checks** | Tests the method's assumptions on your own reports, and says which settings fit them. |
| **Settings** | Which diseases raise a signal on a single case, how a disease missing from a report is read, and whether a report after silent weeks may hold their cases. |

Every screen that shows a week has the same bar for moving in time: back, forward, pick a week, or jump to the newest.

![One signal: the two-year chart, the reason, and the next signal](docs/one-signal.png)

## How it decides

1. **What is usual?** It takes the same weeks of the year in up to five earlier years, three weeks either side, because most diseases have a season.
2. **Old outbreaks do not raise the bar.** Past weeks far above the rest count for less.
3. **How much do counts bounce?** It measures the spread in the unit's own history, since disease counts vary more than chance alone.
4. **Where is the line?** The count an ordinary week would pass about once in a hundred weeks. Above it is a signal. Two weeks running above a lower line is also a signal.
5. **Late cases.** A report that follows silent weeks may hold their cases, so it is compared with what is usual for all of those weeks together.
6. **New units.** A unit with too little history borrows the season from the district's other units.
7. **How strong is the evidence?** Each signal says how rarely an ordinary week would be that high: moderate, strong or very strong evidence.

Rules it never breaks: a missing report is never treated as zero; fewer than three cases never raise a signal, except for diseases where every case counts (cholera, viral haemorrhagic fevers and others you can set); and every answer shows its working.

The method is in [`episphere/detect.py`](episphere/detect.py) and [`episphere/district.py`](episphere/district.py), about 500 lines with no dependencies. The assumption checks are in [`episphere/checks.py`](episphere/checks.py).

## Does it work?

A method that flags everything finds every outbreak. So each method is scored on two things at once: how many outbreaks it finds, and how many false flags it costs.

| Method | Outbreaks found | Weeks to first flag | False flags per unit per year | False flags a week in a district of 200 series |
|---|---|---|---|---|
| EpiSphere | 85% to 92% | 2 | 0.5 to 0.7 | 2 to 3 |
| Common practice (mean plus two standard deviations of the last eight weeks) | 74% to 92% | 1 to 2 | 0.5 to 5.0 | 2 to 19 |
| The engine EpiSphere used before (removed) | 100% | 1 | 9.8 to 41.4 | 38 to 159 |

**These figures come from simulated reports, not real ones.** The full tables, and how to read them, are in [BENCHMARK.md](BENCHMARK.md).

**Against the methods health agencies use.** In trials whose rules were written before they ran (10 repeats, every method held to the same number of false flags), EpiSphere found more outbreaks than improved Farrington, seasonal regression, Farrington (1996) and EARS C2 in all 8 comparisons where missed weeks' cases arrive late, and more than three machine-learning models. With complete, on-time reports it was as good as the best of them, not better, once its catch-up rule was switched off as its model checks advise; with the rule left on and 15% of weeks missing, it was 3.3 points behind seasonal regression. Summary: [METHODS.md, section 7.1](METHODS.md#71-what-the-confirmatory-trials-found).

**Status: on trial.** EpiSphere's method has so far been tested on simulated reports only. Partner trials on real reports follow a protocol frozen before any data are seen: [research/PARTNER_TRIAL.md](research/PARTNER_TRIAL.md). Until a body outside the Africa Public Health Task Force confirms the results, treat them as promising, not proven.

- [METHODS.md](METHODS.md): the method step by step, with equations; the published model each part comes from and what we changed; every assumption and the statistical test for it; methods we tested and did not adopt, machine learning included.
- [research/TRIALS.md](research/TRIALS.md): the protocol of the confirmatory trials, written before they ran. Results: [research/results/trials.md](research/results/trials.md).
- [research/PARTNER_TRIAL.md](research/PARTNER_TRIAL.md): the protocol for testing EpiSphere with partners on real reports: the reference standard, the comparison, the sample size and what counts as confirmation. Its analysis is [research/partner.py](research/partner.py); rehearse it on simulated reports with `python research/partner.py --rehearse --out rehearsal`.
- **Model checks** (a screen in EpiSphere): tests the method's assumptions on your own district's reports.

Run the measurement yourself:

```bash
python benchmark.py
```

The behaviour is also pinned down by 90 automated tests, run on Python 3.10 to 3.14 on every change:

```bash
python -m pip install pytest
```

```bash
python -m pytest
```

## What it cannot tell you

- A signal is a reason to check, not a declared outbreak. Most signals turn out to have an ordinary explanation.
- A quiet week does not prove that nothing is happening. In tests, small outbreaks were missed about four times in ten.
- The counts are only as good as the reports. A unit that reports late, or counts differently from last year, will mislead it.
- It compares each unit with its own past. It cannot see a disease that has never been reported, or one nobody is testing for.
- It needs history. With less than about two years of reports it falls back to recent weeks and cannot tell a season from an outbreak.
- It does not replace the case thresholds in your national guideline. Use both.

And about the software itself:

- EpiSphere answers only on the computer it runs on. Keep it that way: do not put it on a network.
- It is an early version (2.0.0a1). Use it alongside your present method, not in place of it.

## What was removed, and why

EpiSphere was rebuilt from one question: what does a district officer need on Monday morning? The earlier version was nine products in one, running on five services, and its detection engine flagged most weeks (see the table above). These parts were removed:

| Removed | Why |
|---|---|
| The earlier detection engine | It raised 10 to 41 false flags per unit per year. A district of 200 series would see 38 to 159 a week, which nobody can check. |
| Patient records (names, record numbers, dates of birth) | Finding which counts need a call does not need them, and holding them is a risk to the people in them. |
| The forecasting model | It was a placeholder that had not been trained or tested. |
| The five services it ran on: a TimescaleDB database, Redis, a separate back end, a separate front end and the n8n workflow engine, all under Docker | One officer with one laptop cannot keep five services running. Everything is now one Python package and one file. |
| The clinical, pharmacy and facility modules, the data lab, the global and country dashboards, the news feed and user accounts | None of them answered the question. Each can come back when it can show that it shortens the time to response. |

The earlier code is still in this repository's history.

## What is in this repository

| Path | What it holds |
|---|---|
| `episphere/detect.py` | The method: is this week's count unusual? |
| `episphere/review.py` | The weekly review: signals, silent units, completeness. |
| `episphere/ingest.py` | Reading a CSV file, refusing what cannot be read. |
| `episphere/store.py` | The one SQLite file everything is kept in. |
| `episphere/web.py`, `charts.py`, `static/` | The screens and charts, drawn on the server. |
| `episphere/site.py`, `landing.py` | The website, written as plain files: front page, demonstration and the copy that runs in a browser. |
| `episphere/inbrowser.py`, `static/browser.js` | EpiSphere inside a web browser, on the visitor's own reports. |
| `episphere/simulate.py`, `demo.py` | Simulated reports for the benchmark and the demonstration. Always labelled as made up. |
| `benchmark.py`, `BENCHMARK.md` | The test record and the script that produces it. |
| `tests/` | The automated tests. |

## Ownership and licence

EpiSphere is owned by the Africa Public Health Task Force. Copyright © 2026 Africa Public Health Task Force.

It is open source under the [GNU Affero General Public License, version 3](LICENSE). In plain words:

- Anyone may use, copy and change EpiSphere, free of charge. A health office needs no permission to run it.
- Anyone who passes on a changed version, or runs a changed version as a service for other people, must publish their changes under the same licence.
- The Task Force's copyright notice must be kept.

The names "EpiSphere" and "Africa Public Health Task Force" are not part of the licence: a changed version must not be presented as the Task Force's own. The full notice is in [NOTICE](NOTICE). To reach the Task Force, use [its website](https://moseschisunka.github.io/Africa-Public-Health-Task-Force/).
