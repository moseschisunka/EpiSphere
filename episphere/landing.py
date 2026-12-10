"""The front page of EpiSphere's website.

It says who EpiSphere is for, what it changes for them and how we know, and it
sends the visitor to try it on their own counts. Its pictures are not drawings:
they are pieces of the real screens, filled from the made-up demonstration.
"""
from __future__ import annotations

import json
from html import escape as esc
from pathlib import Path
from typing import Callable, Dict, List

from . import __owner__, __version__, charts, review, weeks
from .store import OUTCOMES, Store
from .web import SOURCE, STATE_CLASS, plural, signal_card

OWNER_SITE = "https://moseschisunka.github.io/Africa-Public-Health-Task-Force/"
TELL_US = OWNER_SITE + "software/#feedback"
PILOT = OWNER_SITE + "breakthroughs/#access"

SEVEN = "https://resolvetosavelives.org/epidemic-prevention/7-1-7"
AFRO = "https://afro.who.int/health-topics/emergencies"

QUESTIONS = [
    "Did the signals match what you already knew about those weeks?",
    "What did it miss, and what did it flag that turned out to be nothing?",
    "What was hard, and what would you change?",
]


def _grid(assessed: int, signals: int, silent: int) -> str:
    """Every count that came in this week as one small square, so the few that need a call can be seen among the rest."""
    squares = "".join('<i class="sq sig"></i>' for _ in range(signals)) + "".join("<i class=\"sq\"></i>" for _ in range(max(0, assessed - signals)))
    label = f"{plural(assessed, 'count')} came in this week. {plural(signals, 'is', 'are')} above the usual range."
    return (f'<figure class="grid-fig"><div class="sqs" role="img" aria-label="{esc(label)}">{squares}</div>'
            f'<figcaption><span class="key"><i class="sq sig"></i>Above the usual range: {signals}</span>'
            f'<span class="key"><i class="sq"></i>Within the usual range: {assessed - signals}</span>'
            f'<span class="key"><i class="sq none"></i>Units that sent no report: {silent}</span></figcaption></figure>')


def _trials(evidence: dict) -> str:
    """The headline results of the trials, read from evidence.json, which research/paper.py writes from the trial results."""
    items = "".join(f'<div><strong>{esc(e["figure"])}</strong><span>{esc(e["label"])}</span></div>' for e in evidence.get("headline", []))
    if not items:
        return ""
    return (f'<h3 class="trials-head">Tested against the methods health agencies use</h3>'
            f'<p>{esc(evidence.get("intro", ""))}</p><div class="stats three">{items}</div>'
            f'<p class="small">{esc(evidence.get("note", ""))} <a href="{SOURCE}/blob/main/research/results/trials.md">All trial results</a> · '
            f'<a href="{SOURCE}/blob/main/research/TRIALS.md">The protocol, written before the trials ran</a>.</p>')


def page(store: Store, week: int, link: Callable[[str], str]) -> str:
    """`link` turns an address of the running program into its address in the saved demonstration."""
    s = review.summary(store, week)
    reported = store.reported_weeks()
    cards: List[str] = []
    for x in s.signals[:2]:
        _, counts = review.series(store.rows_for(x["unit_id"], x["disease_id"]), reported.get(x["unit_id"], set()), week, store.blanks_are_zero)
        cards.append(signal_card(x, counts, esc(link("/series?unit=%d&disease=%d&week=%s" % (x["unit_id"], x["disease_id"], weeks.code(week))))))
    cards_html = "".join(cards).replace("Open and record", "Open in the demonstration").replace(">Open<", ">Open in the demonstration<")
    says = (f"{plural(len(s.signals), 'count')} out of {s.assessed:,} {'is' if len(s.signals) == 1 else 'are'} above the usual range. "
            f"{plural(len(s.silent), 'unit')} out of {s.expected_units} sent no report.")
    first = s.signals[0] if s.signals else None
    reason = (f'<blockquote class="why"><p>{esc(first["reason"])}</p><footer>{esc(first["disease"])} at {esc(first["unit"])}</footer></blockquote>'
              if first else "")

    record = json.loads((Path(__file__).parent / "record.json").read_text())
    evidence_path = Path(__file__).parent / "evidence.json"
    trials = _trials(json.loads(evidence_path.read_text())) if evidence_path.exists() else ""
    ours, common = record["methods"][0], record["methods"][1]
    bars = charts.range_bars([("EpiSphere", *ours["district_range"]), ("Common rule", *common["district_range"])],
                             "False flags a week across a district of 200 series: EpiSphere and a common rule", "a week")
    chips = "".join(f'<span class="chip {STATE_CLASS[k]}">{esc(v)}</span>' for k, v in OUTCOMES.items())
    questions = "".join(f"<li>{esc(q)}</li>" for q in QUESTIONS)
    demo = esc(link("/"))

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EpiSphere: know which health units to call this week</title>
<meta name="description" content="EpiSphere reads a district's weekly disease counts and shows the few that are above what is usual, and the health units that sent no report. Free and open source. Try it on your own data.">
<link rel="stylesheet" href="static/style.css"></head>
<body class="land"><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="./"><span class="dot" aria-hidden="true"></span>EpiSphere</a>
<nav aria-label="Main"><div class="menu"><a href="#how">How it works</a><a href="#proof">Does it work?</a><a href="#tell-us">Tell us</a></div>
<div class="menu more"><a href="{demo}">Demonstration</a><a href="{SOURCE}">Source code</a></div></nav></div></header>
<main id="main">

<section class="hero"><div class="wrap hero-grid">
<div><p class="kicker">Disease surveillance for a district · Free and open source</p>
<h1>Know which health units to call this week.</h1>
<p class="lede">EpiSphere reads the weekly disease counts your health units report. It shows the few that are above what is usual for that unit at that time of year, and the units that sent no report.</p>
<p class="btn-row"><a class="btn" href="try/">Try it on your own data</a><a class="btn ghost" href="{demo}">See it with made-up data</a></p>
<p class="small">Nothing to install. Your reports stay on your computer, and it keeps weekly counts only: no patient records.</p></div>
<figure class="screen"><div class="screen-bar"><strong>{weeks.label(week)}</strong><span>{weeks.span(week)}</span></div>
<h2 class="vh">This week in the demonstration</h2><p class="screen-says">{esc(says)}</p><div class="cards">{cards_html}</div>
<figcaption>From the demonstration. Every unit and number in it is made up.</figcaption></figure>
</div></section>

<section class="band" id="why"><div class="wrap">
<p class="kicker">Why it matters now</p><h2>Every week a rise goes unread, the outbreak is larger.</h2>
<p>The counts are already collected. What is often missing is a quick, reliable way to read them on the day they arrive.</p>
<div class="facts">
<div><strong>7 days</strong><p>is the time the 7-1-7 target gives a health system to detect a suspected outbreak. WHO has built the target into its guidance.</p>
<a href="{SEVEN}">Resolve to Save Lives</a></div>
<div><strong>54%</strong><p>of 41 public health events studied in five countries were detected within those 7 days. Nearly half were not.</p>
<a href="{SEVEN}">Resolve to Save Lives</a></div>
<div><strong>Over 100</strong><p>public health emergencies are recorded in the WHO African Region every year. Most of them are disease outbreaks.</p>
<a href="{AFRO}">WHO Regional Office for Africa</a></div>
<div><strong>8 times</strong><p>larger: an outbreak that doubles every week and goes unnoticed for three weeks.</p>
<span class="src">Arithmetic, not a measurement</span></div>
</div></div></section>

<section id="problem"><div class="wrap split">
<div><p class="kicker">The problem</p><h2>Hundreds of counts arrive every week. A few of them matter.</h2>
<p>A district with 20 health units that report 10 diseases receives 200 counts every week. Read by eye, or held against one fixed threshold, three things go wrong.</p>
<ul class="points">
<li><strong>The season sets off the alarm.</strong> A disease that rises in the same months every year keeps crossing a fixed line, so the alarm is ignored.</li>
<li><strong>A real rise hides.</strong> A small unit that goes from 2 cases to 9 is lost among large units with hundreds.</li>
<li><strong>Silence looks like zero.</strong> A unit that sent no report reads the same as a unit with no cases.</li></ul></div>
<div>{_grid(s.assessed, len(s.signals), len(s.silent))}
<p class="small">The same week as above, in the demonstration: every square is one count from one unit.</p></div>
</div></section>

<section class="wrap" id="how"><p class="kicker">How it works</p><h2>Three steps, once a week</h2>
<ol class="steps3">
<li><span class="n">1</span><h3>Add this week's counts</h3>
<p>A CSV file with one count on each row, taken from your reporting system or a spreadsheet. You see what will be saved, and what was refused and why, before anything changes.</p>
<div class="table-wrap" tabindex="0"><table class="example"><thead><tr><th>unit</th><th>disease</th><th>week</th><th>cases</th></tr></thead>
<tbody><tr><td>Chanda Clinic</td><td>Malaria</td><td>2026W48</td><td>41</td></tr><tr><td>Mwila Health Post</td><td>Malaria</td><td>2026W48</td><td>17</td></tr></tbody></table></div></li>
<li><span class="n">2</span><h3>Read the short list</h3>
<p>The counts above what is usual, and the units that went silent. Every signal says in one sentence why it was raised.</p>{reason}</li>
<li><span class="n">3</span><h3>Record what you found</h3>
<p>Call the unit, then mark the signal. The record stays with it, so next week nobody checks the same thing twice.</p>
<p class="chips">{chips}</p></li></ol></section>

<section class="band" id="proof"><div class="wrap">
<p class="kicker">Does it work?</p><h2>As many outbreaks found, with far fewer false alarms</h2>
<p>A method that flags everything finds every outbreak. So we scored EpiSphere on two things at once, on simulated reports that held outbreaks of known date and size.</p>
<div class="stats"><div><strong>{esc(ours["found"])}</strong><span>of outbreaks found. A common rule found {esc(common["found"])}.</span></div>
<div><strong>{esc(ours["district"])}</strong><span>false flags a week across a district. The common rule gave {esc(common["district"])}.</span></div></div>
<figure class="figure-card" tabindex="0"><figcaption>False flags a week for an officer watching 20 units and 10 diseases. Fewer is better: each one is a call that finds nothing.</figcaption>{bars}</figure>
<p class="small">Tested on simulated reports. The common rule is the mean plus two standard deviations of the last eight weeks.
<a href="{SOURCE}/blob/main/BENCHMARK.md">Read the full test record</a>.</p>
{trials}
<div class="on-trial"><span class="trial-mark">On trial</span><p>So far EpiSphere has been tested on simulated reports only. Testing on real reports, with partners, follows <a href="{SOURCE}/blob/main/research/PARTNER_TRIAL.md">a protocol frozen before any data are seen</a>. Until a body outside the task force confirms the results, treat them as promising, not proven.
Every step of the method, the published model it comes from, its assumptions and the tests for them are in <a href="{SOURCE}/blob/main/METHODS.md">the methods</a>.
In EpiSphere, <strong>Model checks</strong> tests those assumptions on your own reports.</p></div>
</div></section>

<section class="wrap" id="unlike"><p class="kicker">Why not what you use now</p><h2>What is different</h2>
<div class="unlike">
<div><h3>Unlike a fixed threshold, it knows the season.</h3><p>Each count is compared with the same weeks of the year in earlier years, at that same unit.</p></div>
<div><h3>Unlike a spreadsheet rule, it does not flag everything.</h3><p>It measures how much each unit's counts usually bounce, so an ordinary busy week is not a signal.</p></div>
<div><h3>Unlike a statistics package, it needs no statistician.</h3><p>There is no code to write. Each answer shows the count, what was usual and the line it was compared with.</p></div>
<div><h3>It works beside your reporting system, not instead of it.</h3><p>It reads a file of counts and changes nothing in the system they came from.</p></div>
</div></section>

<section class="band" id="yours"><div class="wrap split">
<div><p class="kicker">Your data</p><h2>Your reports stay with you</h2>
<ul class="points">
<li><strong>In your browser,</strong> EpiSphere runs on your own computer. Nothing you add is sent to us or to anyone else.</li>
<li><strong>Weekly counts only.</strong> There is nowhere to put a patient's name.</li>
<li><strong>Open source.</strong> Anyone can read the code and check what it does.</li></ul></div>
<div><h3>Prefer to keep it on one computer, offline?</h3>
<p>EpiSphere needs Python 3.10 or newer and nothing else. Download the code, then run:</p>
<pre tabindex="0"><code>python -m episphere serve --db mydistrict.db</code></pre>
<p class="small"><a href="{SOURCE}#readme">How to get it and use it</a></p></div>
</div></section>

<section class="wrap tell" id="tell-us"><p class="kicker">We need your help</p><h2>Try it on your own data. Then tell us.</h2>
<p class="lede">EpiSphere gets better only when the people who do this work tell us what happened. After you try it on your own counts, tell us three things.</p>
<ol class="asks">{questions}</ol>
<p class="btn-row"><a class="btn" href="try/">Try it on your own data</a><a class="btn ghost" href="{TELL_US}">Tell us how it went</a><a class="btn ghost" href="{SOURCE}/issues/new/choose">Report it on GitHub</a></p>
<p class="small">Please tell us in words. Do not send patient details.</p></section>

<section class="band" id="pilot"><div class="wrap split">
<div><p class="kicker">For health offices, agencies and partners</p><h2>Use it in your district, with our help</h2>
<p>Ask for help setting EpiSphere up on a few years of your weekly counts, or join a partner trial: we compare its signals with what the district already knows and publish what it found and what it missed. Partner trials are how EpiSphere stops being "on trial". <a href="{SOURCE}/blob/main/research/PARTNER_TRIAL.md">Read the partner trial protocol</a>: what we compare, how outbreaks are known, and how your data stay with you.</p></div>
<p class="btn-row"><a class="btn" href="{PILOT}">Ask for help or join a trial</a></p>
</div></section>

</main>
<footer class="foot"><div class="wrap"><span>EpiSphere {__version__}. A signal is a reason to check, not a declared outbreak.</span>
<span class="owner">EpiSphere is owned by the <a href="{OWNER_SITE}">{__owner__}</a>, © 2026. It is free software under the GNU Affero General Public License, version 3:
<a href="{SOURCE}">source code</a>.</span></div></footer>
</body></html>"""


def try_page(source: str, runtime: str, expected: int = 0, total: int = 0) -> str:
    """The page that starts EpiSphere inside the visitor's browser.

    `expected` is how many bytes the browser fetches to start it, so the page can show real progress; 0 if unknown.
    `total` also counts the two script modules it imports, for the size it states."""
    size = f"About {round(total / 1e6)} MB" if total else "About 14 MB"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Starting EpiSphere</title>
<meta name="description" content="EpiSphere on your own weekly counts, running inside your browser. Your reports stay on your computer.">
<meta name="episphere-runtime" content="{esc(runtime)}"><meta name="episphere-package" content="episphere.zip"><meta name="episphere-source" content="{esc(source)}#readme">
<meta name="episphere-bytes" content="{int(expected)}">
<link rel="stylesheet" href="../static/style.css"></head>
<body><div id="app"><main id="main" class="wrap starting"><div class="boot">
<p class="kicker">EpiSphere on your own reports</p>
<h1>Opening EpiSphere in your browser</h1>
<p class="lede" id="starting" role="status">One moment.</p>
<div class="meter" id="meter" role="progressbar" aria-label="Downloading EpiSphere" aria-valuemin="0" aria-valuemax="100" hidden><span></span></div>
<p class="small" id="bytes" aria-hidden="true"></p>
<ol class="boot-steps">
<li data-step="fetch"><span class="tick" aria-hidden="true"></span><span><strong>Download the program</strong>{size}, the first time only. After that your browser keeps it.</span></li>
<li data-step="start"><span class="tick" aria-hidden="true"></span><span><strong>Start it inside this browser</strong>It runs here, on this computer. There is no server behind it.</span></li>
<li data-step="open"><span class="tick" aria-hidden="true"></span><span><strong>Open your reports</strong>From this browser's own storage, if you added any before.</span></li>
</ol>
<p class="promise"><strong>Your reports stay on this computer.</strong> Nothing you add is sent to us or to anyone else.</p>
<p class="small slow" id="slow" hidden>This can take a few minutes on a slow connection. Keep this page open.</p>
<p class="small">While you wait, you can <a href="../demo/" target="_blank" rel="noopener">open the demonstration in a new tab</a>. It uses made-up data.</p>
<noscript><p>This page needs scripts switched on, because EpiSphere runs inside your browser here. You can also <a href="{esc(source)}#readme">run it on your own computer</a>.</p></noscript>
</div></main></div>
<script src="../static/app.js"></script><script type="module" src="../static/browser.js"></script></body></html>"""
