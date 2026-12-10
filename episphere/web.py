"""The screens. One small web application, served from this computer.

Pages are built on the server as plain HTML, so they load on a slow connection,
work without scripts and can be printed. Nothing is fetched from the internet.
"""
from __future__ import annotations

import csv
import io
import json
import re
import secrets
from email.parser import BytesParser
from email.policy import default as email_policy
from html import escape as esc
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlencode

from . import __owner__, __version__, charts, checks, ingest, review, weeks
from .theme import BUTTON as THEME_BUTTON, HEAD as THEME_HEAD
from .store import OUTCOMES, Store

STATIC = Path(__file__).parent / "static"
SOURCE = "https://github.com/moseschisunka/EpiSphere"
EVIDENCE = "https://moseschisunka.github.io/EpiSphere/evidence/"   # the methods, protocols and results as pages
MAX_UPLOAD = 12 * 1024 * 1024
STATE_CLASS = {"new": "new", "checking": "checking", "real": "real", "not_real": "closed"}
STATE_LABEL = {"new": "New", **OUTCOMES}

LIMITS = [
    "A signal is a reason to check, not a declared outbreak. Most signals turn out to have an ordinary explanation.",
    "A quiet week does not prove that nothing is happening. In tests, small outbreaks were missed about four times in ten.",
    "The counts are only as good as the reports. A unit that reports late, or counts differently from last year, will mislead it.",
    "It compares each unit with its own past. It cannot see a disease that has never been reported, or one nobody is testing for.",
    "It needs history. With less than about two years of reports it falls back to recent weeks and cannot tell a season from an outbreak.",
    "It does not replace the case thresholds in your national guideline. Use both.",
]


def plural(n: int, one: str, many: Optional[str] = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _evidence(x) -> str:
    """How strong the evidence is, in words, with the chance behind them on hover."""
    try:
        strength = x["strength"]
    except (KeyError, IndexError):
        return ""
    if strength is None or x["rule"] == "any case":
        return ""
    from .detect import how_rare
    from statistics import NormalDist
    word = how_rare(strength)
    odds = 1 / max(1 - NormalDist().cdf(strength), 1e-12)
    return (f'<span class="evidence {word.split()[0].lower()}" title="An ordinary week would be this high about once in {odds:,.0f} weeks">'
            f'{esc(word)} evidence</span>')


def signal_card(x: dict, counts: List[Optional[int]], href: str) -> str:
    """One signal as it appears on the weekly screen: where, what, how many, and why it was raised."""
    cls, state, seen = STATE_CLASS[x["state"]], STATE_LABEL[x["state"]], x["observed"]
    noun = "case" if seen == 1 else "cases"
    button = "Open and record" if x["state"] == "new" else "Open"
    return f"""<article class="card {cls}">
<div class="card-head"><span class="chip {cls}">{state}</span><span class="rule">{esc(x["rule"] or "")}</span>{_evidence(x)}</div>
<h3><a href="{href}">{esc(x["disease"])}</a></h3><p class="where">{esc(x["unit"])}</p>
<div class="card-body">{charts.sparkline(counts)}<p class="figure"><strong>{seen:,}</strong><span>{noun}</span></p></div>
<p class="reason">{esc(x["reason"])}</p><p><a class="btn sm" href="{href}">{button}<span class="vh">: {esc(x["disease"])} at {esc(x["unit"])}</span></a></p></article>"""


class App:
    def __init__(self, store: Store, allowed_hosts=(), readonly: bool = False, shown_weeks: Optional[int] = None, inbrowser: bool = False):
        self.store = store
        self.readonly = readonly          # the online demonstration: nothing can be saved
        self.inbrowser = inbrowser        # running inside a web browser, on the visitor's own reports
        self.shown_weeks = shown_weeks    # show only this many of the newest weeks
        self.token = secrets.token_urlsafe(24)  # stops other web pages from posting forms to this one
        self.hosts = {"localhost", "127.0.0.1", "[::1]", "::1"} | {h.lower() for h in allowed_hosts}

    # ------------------------------------------------------------- plumbing
    def __call__(self, environ, start_response):
        method = environ["REQUEST_METHOD"]
        path = environ.get("PATH_INFO", "/") or "/"
        query = {k: v[-1] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
        host = environ.get("HTTP_HOST", "").lower()
        host = host.rsplit(":", 1)[0] if host.count(":") == 1 else host.split("]:")[0] + ("]" if "]:" in host else "")
        if host and host not in self.hosts and "0.0.0.0" not in self.hosts:  # refuse requests another website tricked the browser into sending
            start_response("400 Bad Request", [("Content-Type", "text/plain; charset=utf-8")])
            return [b"EpiSphere only answers at the address it was started on."]
        try:
            if path.startswith("/static/"):
                return self._static(path[8:], start_response)
            form: Dict[str, object] = {}
            if method == "POST":
                form = self._read_form(environ)
                if form.get("token") != self.token:
                    return self._send(start_response, "403 Forbidden", self.page("Not allowed", "<h1>Not allowed</h1><p>This form has expired. Go back, reload the page and try again.</p>"))
            route = self._routes().get((method, path))
            if route is None:
                return self._send(start_response, "404 Not Found", self.page("Page not found", '<h1>Page not found</h1><p>There is nothing at this address. <a href="/">Go to this week</a>.</p>'))
            result = route(query, form)
        except ValueError as err:
            return self._send(start_response, "400 Bad Request", self.page("That did not work", f"<h1>That did not work</h1><p>{esc(str(err))}</p><p><a href=\"/\">Go to this week</a></p>"))
        if isinstance(result, tuple) and result[0] == "redirect":
            start_response("303 See Other", [("Location", result[1])])
            return [b""]
        if isinstance(result, tuple) and result[0] == "csv":
            start_response("200 OK", [("Content-Type", "text/csv; charset=utf-8"), ("Content-Disposition", f'attachment; filename="{result[1]}"')])
            return [("﻿" + result[2]).encode("utf-8")]
        return self._send(start_response, "200 OK", result)

    def _routes(self) -> Dict[Tuple[str, str], Callable]:
        return {
            ("GET", "/"): self.this_week, ("GET", "/series"): self.series, ("POST", "/series/action"): self.record_action,
            ("GET", "/units"): self.units, ("GET", "/add"): self.add, ("POST", "/add"): self.add_preview,
            ("POST", "/add/apply"): self.add_apply, ("POST", "/add/discard"): self.add_discard,
            ("GET", "/settings"): self.settings, ("POST", "/settings"): self.save_settings,
            ("GET", "/how"): self.how, ("GET", "/checks"): self.model_checks, ("GET", "/signals.csv"): self.signals_csv, ("GET", "/example.csv"): self.example_csv,
        }

    def _send(self, start_response, status: str, html: str):
        start_response(status, [("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "no-store"),
                                ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                                ("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'")])
        return [html.encode("utf-8")]

    def _static(self, name: str, start_response):
        kinds = {"style.css": "text/css; charset=utf-8", "app.js": "text/javascript; charset=utf-8"}
        if name not in kinds:
            start_response("404 Not Found", [("Content-Type", "text/plain")])
            return [b"not found"]
        start_response("200 OK", [("Content-Type", kinds[name]), ("Cache-Control", "no-cache")])
        return [(STATIC / name).read_bytes()]

    def _read_form(self, environ) -> Dict[str, object]:
        length = int(environ.get("CONTENT_LENGTH") or 0)
        if length > MAX_UPLOAD:
            raise ValueError("That file is larger than 12 MB. Split it into smaller files, for example one per year.")
        body = environ["wsgi.input"].read(length)
        kind = environ.get("CONTENT_TYPE", "")
        if kind.startswith("multipart/form-data"):
            message = BytesParser(policy=email_policy).parsebytes(b"Content-Type: " + kind.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + body)
            out: Dict[str, object] = {}
            for part in message.iter_parts():
                name = part.get_param("name", header="content-disposition")
                data = part.get_payload(decode=True) or b""
                filename = part.get_filename()
                out[name] = (filename, data) if filename is not None else data.decode("utf-8", "replace")
            return out
        return {k: v[-1] for k, v in parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True).items()}

    # ---------------------------------------------------------------- frame
    def page(self, title: str, body: str, active: str = "", week: Optional[int] = None) -> str:
        w = f"?week={weeks.code(week)}" if week is not None else ""
        def menu(items):
            current = ' aria-current="page"'
            return "".join(f'<a href="{href}{w if key in ("week", "units") else ""}"{current if key == active else ""}>{label}</a>' for href, label, key in items)

        main_menu = menu([("/", "This week", "week"), ("/units", "All units", "units"), ("/add", "Add reports", "add")])
        more_menu = menu([("/how", "How it works", "how"), ("/checks", "Model checks", "checks"), ("/settings", "Settings", "settings")])
        if self.readonly:
            demo = ('<aside class="demo" aria-label="Demonstration data"><strong>Demonstration.</strong> Every unit and number here is made up, '
                    'and nothing can be saved on this page. <a href="/-/try/">Try EpiSphere on your own data</a>, or read <a href="/-/">what it is for</a>.</aside>')
            body = re.sub(r'<input type="hidden" name="token" value="[^"]*">', "", body)
            body = body.replace('type="submit">', 'type="submit" disabled>')
            body = re.sub(r'(<form method="post".*?)</form>', r'\1<p class="locked">Nothing can be saved in the online demonstration.</p></form>', body, flags=re.S)
        elif self.inbrowser:
            demo = ('<aside class="demo own" aria-label="Where your reports are kept"><strong>Your reports stay on this computer.</strong> This copy of EpiSphere runs inside your browser. '
                    'Nothing you add is sent to us or to anyone else. <span class="own-actions"><a href="../#tell-us">Tell us how it went</a>'
                    + ('<button type="button" data-own="save">Save a copy of my reports</button><button type="button" data-own="forget">Remove my reports from this browser</button>'
                       if self.store.has_data() else "") + '</span></aside>')
        elif self.store.get("demo") == "1":
            demo = ('<aside class="demo" aria-label="Demonstration data"><strong>Demonstration data.</strong> Every unit and number here is made up, to show how EpiSphere works. '
                    'Start a real file with <code>python -m episphere serve --db mydistrict.db</code>.</aside>')
        else:
            demo = ""
        return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · EpiSphere</title>{THEME_HEAD}<link rel="stylesheet" href="/static/style.css"></head>
<body><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="/"><span class="dot" aria-hidden="true"></span>EpiSphere</a>
<nav aria-label="Main"><div class="menu">{main_menu}</div><div class="menu more">{more_menu}</div></nav>{THEME_BUTTON}</div></header>{demo}
<main id="main" class="wrap">{body}</main>
<footer class="foot"><div class="wrap"><span>EpiSphere {__version__}. Weekly counts only: no patient records are stored.</span>
<span>A signal is a reason to check, not a declared outbreak.</span>
<span class="owner">EpiSphere is owned by the {__owner__}, © 2026. It is free software under the GNU Affero General Public License, version 3:
<a href="{SOURCE}">source code</a>.</span></div></footer>
<div id="tip" class="tip" hidden></div><script src="/static/app.js"></script></body></html>"""

    def _range(self) -> Tuple[int, int]:
        first, last = self.store.week_range()
        if self.shown_weeks:
            first = max(first, last - self.shown_weeks + 1)
        return first, last

    def _week(self, query: Dict[str, str]) -> int:
        first, last = self._range()
        if "week" in query:
            week = weeks.parse(query["week"])
            return max(first, min(week, last))
        return last

    def _week_bar(self, week: int, path: str, params: Optional[Dict[str, object]] = None, heading: str = "h1") -> str:
        """Move in time the same way on every screen: back, forward, pick a week, or jump to the newest."""
        first, last = self._range()
        params = params or {}

        def url(w: int) -> str:
            return esc(path + "?" + urlencode({**params, "week": weeks.code(w)}))

        def step(w: int, text: str, label: str) -> str:
            if first <= w <= last:
                return f'<a class="step" href="{url(w)}" aria-label="{label}" title="{label}">{text}</a>'
            return f'<span class="step off" aria-hidden="true">{text}</span>'

        listed = list(range(last, max(first, last - 155) - 1, -1))
        if week not in listed:
            listed.append(week)
        options = "".join('<option value="%s" data-href="%s"%s>%s (%s)</option>' % (weeks.code(w), url(w), " selected" if w == week else "", weeks.label(w), weeks.span(w)) for w in listed)
        hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(str(v))}">' for k, v in params.items())
        newest = "" if week == last else f'<a class="btn ghost sm" href="{url(last)}">Newest week</a>'
        head = (f'<div class="weekbar"><div class="when-now">{step(week - 1, "‹", "Previous week")}<div><{heading} class="wk">{weeks.label(week)}</{heading}>'
                f'<p class="sub">{weeks.span(week)}</p></div>{step(week + 1, "›", "Next week")}</div>')
        picker = f'<label for="jump">Go to week</label><select id="jump" name="week" data-auto>{options}</select>'
        if self.readonly or self.inbrowser:   # no server to send a form to: the script follows the chosen week's link
            return f'{head}<div class="jump">{picker}{newest}</div></div>'
        return (f'{head}<form class="jump" method="get" action="{path}">{hidden}{picker}'
                f'<button class="btn ghost sm" type="submit">Go</button>{newest}</form></div>')

    def _empty(self) -> str:
        if self.inbrowser:
            buttons = '<a class="btn" href="/add">Add weekly reports</a> <a class="btn ghost" href="../demo/">See the demonstration first</a>'
            first = ""
        else:
            buttons = '<a class="btn" href="/add">Add weekly reports</a> <a class="btn ghost" href="/how">How it works</a>'
            first = ('<p class="small">To see it working first, stop this program and run <code>python -m episphere demo</code>, '
                     'which fills a separate file with made-up data.</p>')
        return self.page("Start here", f"""
<section class="empty welcome"><p class="kicker">No reports yet</p>
<h1>See which of this week's counts need a call</h1>
<p class="lede">Give EpiSphere your weekly counts. It learns what is usual for each unit and disease at each time of year, and shows you the few counts that are not.</p>
<p class="btn-row">{buttons}</p>
<p class="small">No file at hand? <a href="/example.csv">Download an example file</a> to see the layout. Its counts are made up.</p>
<ol class="steps3" aria-label="How it works">
<li><span class="n" aria-hidden="true">1</span><div><h2>Bring your weekly counts</h2><p>One row for each unit, disease and week, from DHIS2 or a sheet saved as CSV. Two years or more works best.</p></div></li>
<li><span class="n" aria-hidden="true">2</span><div><h2>Check what it read</h2><p>You see every row it will save, and every row it refused and why. Nothing is saved until you agree.</p></div></li>
<li><span class="n" aria-hidden="true">3</span><div><h2>See this week's signals</h2><p>Each signal comes with its two-year chart and what to check before you call.</p></div></li>
</ol>
{first}</section>""")

    # ------------------------------------------------------------ this week
    def this_week(self, query, form) -> str:
        if not self.store.has_data():
            return self._empty()
        week = self._week(query)
        s = review.summary(self.store, week)
        open_signals = [x for x in s.signals if x["state"] in ("new", "checking")]
        new = sum(x["state"] == "new" for x in s.signals)

        says = []
        if not s.signals:
            says.append(f"None of the {plural(s.assessed, 'count')} assessed this week is above its usual range.")
        else:
            says.append(f"{plural(len(s.signals), 'count')} out of {s.assessed:,} {'is' if len(s.signals) == 1 else 'are'} above the usual range"
                        + (f", and {new} {'has' if new == 1 else 'have'} not been looked at yet." if new else ". All have been looked at."))
        if s.expected_units:
            if s.silent:
                says.append(f"{plural(len(s.silent), 'unit')} out of {s.expected_units} sent no report. Their silence is not counted as zero cases.")
            else:
                says.append(f"All {s.expected_units} units reported.")
        if s.too_little_history:
            says.append(f"{plural(s.too_little_history, 'count')} could not be judged, because there is too little history to say what is usual.")

        lead = "alert" if open_signals else "calm"
        received = "n/a" if s.completeness is None else f"{s.completeness:.0%}"
        code = weeks.code(week)
        tiles = f"""<div class="tiles">
<a class="tile lead {lead}" href="#signals"><span class="label">Signals still to settle</span><span class="value">{len(open_signals)}</span><span class="note">{plural(len(s.signals), "signal")} this week in all</span></a>
<a class="tile" href="#silent"><span class="label">Units silent</span><span class="value">{len(s.silent)}</span><span class="note">out of {s.expected_units} that report</span></a>
<a class="tile" href="/units?week={code}"><span class="label">Reports received</span><span class="value">{received}</span><span class="note">{charts.meter(s.completeness or 0)}</span></a>
<a class="tile" href="/units?week={code}"><span class="label">Counts within usual range</span><span class="value">{s.within_usual:,}</span><span class="note">of {s.assessed:,} assessed</span></a></div>"""

        if s.signals:
            reported = self.store.reported_weeks()
            cards = []
            for x in s.signals:
                _, counts = review.series(self.store.rows_for(x["unit_id"], x["disease_id"]), reported.get(x["unit_id"], set()), week, self.store.blanks_are_zero)
                href = "/series?unit=%d&amp;disease=%d&amp;week=%s" % (x["unit_id"], x["disease_id"], code)
                cards.append(signal_card(x, counts, href))
            signals = f'<div class="cards">{"".join(cards)}</div>'
            looked = len(s.signals) - new
            progress = f'<span class="progress">{looked} of {len(s.signals)} looked at</span>'
        else:
            signals = '<p class="none">Nothing is above its usual range this week. That is not proof that nothing is happening.</p>'
            progress = ""

        if s.silent:
            rows = "".join("<tr><td><strong>%s</strong></td><td class=\"num\">%s</td><td class=\"num\">%.0f%%</td><td>%s</td></tr>" % (
                esc(u.unit), plural(u.weeks_silent, "week"), u.usual_rate * 100,
                "Usually reports. Worth a call." if u.usual_rate >= 0.8 else "Often misses weeks.") for u in s.silent)
            silent = f"""<section class="block" id="silent"><div class="block-head"><h2>Units that sent no report</h2>
<p>A missing report is not zero cases. A unit that goes quiet may be the one with the problem.</p></div>
<div tabindex="0" class="table-wrap"><table><thead><tr><th>Unit</th><th class="num">Silent for</th><th class="num">Reported in the 12 weeks before</th><th>What it suggests</th></tr></thead><tbody>{rows}</tbody></table></div></section>"""
        else:
            silent = '<section class="block" id="silent"><div class="block-head"><h2>Units that sent no report</h2><p>Every unit that normally reports sent a report this week.</p></div></section>'

        says_html = "".join(f"<p>{esc(x)}</p>" for x in says)
        download = f'<a class="btn ghost sm" href="/signals.csv?week={code}">Download as a spreadsheet</a>' if s.signals else ""
        body = f"""{self._week_bar(week, "/")}
<section class="summary"><div class="says"><p class="kicker">In plain words</p>{says_html}
<p class="todo"><strong>What to do.</strong> Open each new signal, check the number with the unit, and record what you found. Then call the units that went silent.</p></div>
{tiles}</section>
<section class="block" id="signals"><div class="block-head"><h2>Signals</h2>{progress}
<p>Counts above what is usual for that unit at this time of year. New ones first, then the largest.</p>{download}</div>
<p class="caution"><strong>What this cannot tell you.</strong> {esc(LIMITS[0])} {esc(LIMITS[1])} <a href="/how#limits">All the limits</a></p>
{signals}</section>
{silent}"""
        return self.page(weeks.label(week), body, "week", week)

    # --------------------------------------------------- one unit and disease
    def series(self, query, form) -> str:
        unit, disease = self.store.unit(int(query.get("unit", 0))), self.store.disease(int(query.get("disease", 0)))
        if not unit or not disease or not self.store.has_data():
            raise ValueError("That unit or disease is not in this file.")
        week = self._week(query)
        review.ensure(self.store, week)
        a = self.store.assessment(unit["id"], disease["id"], week)
        points = review.history(self.store, unit["id"], disease["id"], week)
        actions = self.store.actions(unit["id"], disease["id"], week)
        state = actions[-1]["outcome"] if actions else "new"
        is_signal = bool(a) and a["status"] == "signal"
        code = weeks.code(week)

        if a is None:
            verdict, reason = "Not reported here", f"{unit['name']} had not reported {disease['name']} by this week."
        else:
            verdict = {"signal": "Signal", "expected": "Within the usual range", "no_report": "No report", "too_little_history": "Too little history"}[a["status"]]
            reason = a["reason"]
        chip = f'<span class="chip {STATE_CLASS[state]}">{STATE_LABEL[state]}</span>' if is_signal else ""
        how = ""
        if is_signal:
            rule = {"single week": "Raised by the single-week rule: this week alone is above the line.",
                    "two weeks running": "Raised by the two-weeks-running rule: this week and the one before are both above the usual.",
                    "any case": "Raised because any case of this disease is a signal."}.get(a["rule"] or "", "")
            how = f'<p class="how">{esc(rule)} {_evidence(a)}</p>' if rule else ""

        chart = charts.series_chart(points, week, f"Weekly cases of {disease['name']} at {unit['name']}, up to {weeks.label(week)}")
        held = any(p.get("held", 1) > 1 for p in points)
        legend = ('<ul class="legend"><li><span class="sw bar"></span>Cases reported</li><li><span class="sw usual"></span>Usual range for the week</li>'
                  + ('<li><span class="sw held"></span>Report after missed weeks, judged against those weeks together</li>' if held else "")
                  + '<li><span class="sw mark"></span>Signal</li><li><span class="sw gap"></span>No report</li>'
                  f'<li><span class="sw focus"></span>{weeks.label(week)}</li></ul>')
        if held:
            legend += ('<p class="note-line">A unit that misses a week often sends that week\'s cases with its next report. '
                       'So a report after missed weeks is compared with what is usual for all of those weeks together, '
                       'which is why its range is taller. <a href="/how#rules">How the rules work</a></p>')
        def table_row(p):
            cases = "no report" if p["cases"] is None else format(p["cases"], ",")
            usual = "" if p["expected"] is None else format(p["expected"], ".0f" if p["expected"] >= 10 else ".1f")
            if usual and p.get("held", 1) > 1:
                usual += f' <span class="muted">({p["held"]} weeks)</span>'
            line = "" if p["line"] is None else format(p["line"], ",")
            mark = "Signal" if p["status"] == "signal" else ""
            return (f'<tr><td>{weeks.label(p["week"])}</td><td class="num">{cases}</td><td class="num">{usual}</td>'
                    f'<td class="num">{line}</td><td>{mark}</td></tr>')

        table_rows = "".join(table_row(p) for p in reversed(points))
        table = (f'<details class="tableview"><summary>Show these figures as a table</summary><div tabindex="0" class="table-wrap"><table><thead><tr><th>Week</th>'
                 f'<th class="num">Cases</th><th class="num">Usual</th><th class="num">Rare above</th><th>Flag</th></tr></thead><tbody>{table_rows}</tbody></table></div></details>')

        changes = self.store.changes_for(unit["id"], disease["id"], week)
        steps = ", then ".join("%s to %s" % (c["old_cases"], c["new_cases"]) for c in changes)
        corrected = f'<p class="note-line">This count was corrected after it was first reported: {steps}.</p>' if changes else ""

        everything = self.store.assessments(week)
        signal_chip = '<span class="chip new">Signal</span>'
        same_unit = [r for r in everything if r["unit_id"] == unit["id"] and r["disease_id"] != disease["id"]]
        same_unit.sort(key=lambda r: (r["status"] != "signal", r["disease"].casefold()))
        here = ""
        if same_unit:
            def unit_row(r):
                cases = "no report" if r["observed"] is None else format(r["observed"], ",")
                state = {"signal": signal_chip, "expected": "Usual", "no_report": "", "too_little_history": "Too little history"}[r["status"]]
                return ('<tr><td><a href="/series?unit=%d&amp;disease=%d&amp;week=%s">%s</a></td><td class="num">%s</td><td>%s</td></tr>'
                        % (unit["id"], r["disease_id"], code, esc(r["disease"]), cases, state))

            flagged_here = sum(r["status"] == "signal" for r in same_unit)
            also = (f"{plural(flagged_here, 'other disease')} at this unit also {'has' if flagged_here == 1 else 'have'} a signal. Diseases rising together can share a cause."
                    if flagged_here else "No other disease at this unit has a signal this week.")
            here = f"""<section class="block"><div class="block-head"><h2>Other diseases at {esc(unit["name"])}</h2><p>{also}</p></div>
<div tabindex="0" class="table-wrap"><table><thead><tr><th>Disease</th><th class="num">Cases</th><th>This week</th></tr></thead><tbody>{"".join(unit_row(r) for r in same_unit)}</tbody></table></div></section>"""

        others = [r for r in everything if r["disease_id"] == disease["id"] and r["unit_id"] != unit["id"] and r["status"] in ("signal", "expected")]
        others.sort(key=lambda r: (r["status"] != "signal", -(r["observed"] or 0)))
        elsewhere = ""
        if others:
            flagged = sum(r["status"] == "signal" for r in others)
            rows = "".join(
                '<tr><td><a href="/series?unit=%d&amp;disease=%d&amp;week=%s">%s</a></td><td class="num">%s</td><td>%s</td></tr>' % (
                    r["unit_id"], disease["id"], code, esc(r["unit"]), format(r["observed"], ","),
                    signal_chip if r["status"] == "signal" else "Usual") for r in others[:12])
            if flagged:
                verb = "has" if flagged == 1 else "have"
                together = f"{plural(flagged, 'other unit')} also {verb} a signal for this disease. Several units rising together is harder to explain away."
            else:
                together = "No other unit has a signal for this disease this week."
            elsewhere = f"""<section class="block"><div class="block-head"><h2>{esc(disease["name"])} in other units this week</h2>
<p>{together}</p></div>
<div tabindex="0" class="table-wrap"><table><thead><tr><th>Unit</th><th class="num">Cases</th><th>This week</th></tr></thead><tbody>{rows}</tbody></table></div></section>"""

        record = ""
        if is_signal:
            log = "".join('<li><strong>%s</strong> <span class="when">%s UTC</span>%s</li>' % (
                STATE_LABEL[x["outcome"]], esc(x["at"][:16].replace("T", " ")),
                "<p>%s</p>" % esc(x["note"]) if x["note"] else "") for x in actions)
            options = "".join('<label class="choice"><input type="radio" name="outcome" value="%s" required%s><span>%s</span></label>' % (
                k, " checked" if k == state else "", v) for k, v in OUTCOMES.items())
            history = f'<h3>History</h3><ol class="log">{log}</ol>' if log else '<p class="small">Nothing has been recorded for this signal yet.</p>'
            record = f"""<section class="block two"><div><h2>Before you call</h2><ol class="checks">
<li><strong>Is the number right?</strong> Look for a typing slip, the same cases entered twice, or several late weeks entered as one.</li>
<li><strong>Did the way of counting change?</strong> A new test, a new clinician, an outreach day or a campaign can all raise a count without more disease.</li>
<li><strong>Is it real?</strong> Ask who the cases are: ages, villages, dates they fell ill, any deaths, any laboratory results.</li></ol></div>
<div><h2>Record what you found</h2>
<form method="post" action="/series/action" class="record"><input type="hidden" name="token" value="{self.token}">
<input type="hidden" name="unit" value="{unit["id"]}"><input type="hidden" name="disease" value="{disease["id"]}"><input type="hidden" name="week" value="{code}">
<fieldset><legend>Where does this signal stand?</legend>{options}</fieldset>
<label for="note">Note <span class="opt">what you checked and what you were told. Do not write names of patients.</span></label>
<textarea id="note" name="note" rows="3" maxlength="2000"></textarea><button class="btn" type="submit">Save</button></form>
{history}</div></section>"""

        queue = review.summary(self.store, week).signals
        position = next((i for i, x in enumerate(queue) if (x["unit_id"], x["disease_id"]) == (unit["id"], disease["id"])), None)
        waiting = [x for x in queue if x["state"] == "new" and (x["unit_id"], x["disease_id"]) != (unit["id"], disease["id"])]
        if position is not None:
            later = [x for x in queue[position + 1:] if x["state"] == "new"]
            nxt = (later or waiting or [None])[0]
        else:
            nxt = None
        back = f'<a class="btn ghost sm" href="/?week={code}#signals">‹ All signals</a>'
        if nxt:
            forward = ('<a class="btn sm" href="/series?unit=%d&amp;disease=%d&amp;week=%s">Next new signal ›<span class="vh">: %s at %s</span></a>'
                       % (nxt["unit_id"], nxt["disease_id"], code, esc(nxt["disease"]), esc(nxt["unit"])))
        elif queue and not any(x["state"] == "new" for x in queue):
            forward = '<span class="done">Every signal this week has been looked at.</span>'
        else:
            forward = ""
        where = f"Signal {position + 1} of {len(queue)} this week" if position is not None else f"{plural(len(queue), 'signal')} this week"
        stepper = f'<div class="stepper"><span class="where-now">{where}</span>{back}{forward}</div>'
        saved = (f'<div class="notice good" role="status"><strong>Saved.</strong> {STATE_LABEL[state]}. '
                 + ("Go on to the next new signal with the button above." if nxt else "That was the last new signal this week.") + "</div>") if query.get("saved") and is_signal else ""
        weekbar = self._week_bar(week, "/series", {"unit": unit["id"], "disease": disease["id"]}, "p")
        status_class = a["status"] if a else "none"
        if disease["any_case"]:
            how_to_read = "For this disease every case is a signal, so no usual range is drawn."
        else:
            how_to_read = "Bars are the cases reported. The shaded band is the usual range for each week, learned from the same weeks in earlier years."
        body = f"""<nav class="crumbs" aria-label="You are here"><a href="/?week={code}">This week</a> <span aria-hidden="true">›</span> <a href="/?week={code}#signals">Signals</a>
<span aria-hidden="true">›</span> <span>{esc(disease["name"])} at {esc(unit["name"])}</span></nav>
{stepper}{saved}
<div class="series-head"><div><p class="kicker">{esc(unit["name"])}</p><h1>{esc(disease["name"])}</h1>{weekbar}</div>
<div class="verdict {status_class}"><p class="label">{verdict} {chip}</p><p class="why">{esc(reason)}</p>{how}{corrected}</div></div>
<section class="block"><div class="block-head"><h2>The last two years, week by week</h2>
<p>{how_to_read}</p></div>
<figure class="figure-card"><div class="chart-scroll" tabindex="0" role="group" aria-label="Chart, scrolls sideways on a narrow screen">{chart}</div>
<p class="swipe">Swipe the chart sideways to see earlier weeks.</p>{legend}{table}</figure></section>
{record}
<div class="pair">{here}{elsewhere}</div>"""
        return self.page(f"{disease['name']} at {unit['name']}", body, "week", week)

    def record_action(self, query, form):
        uid, did, week = int(form.get("unit", 0)), int(form.get("disease", 0)), weeks.parse(str(form.get("week", "")))
        a = self.store.assessment(uid, did, week)
        if not a or a["status"] != "signal":
            raise ValueError("There is no signal there to record against.")
        self.store.add_action(uid, did, week, str(form.get("outcome", "")), str(form.get("note", "")))
        return ("redirect", f"/series?unit={uid}&disease={did}&week={weeks.code(week)}&saved=1")

    # -------------------------------------------------------------- all units
    def units(self, query, form) -> str:
        if not self.store.has_data():
            return self._empty()
        week = self._week(query)
        review.ensure(self.store, week)
        cells = {(r["unit_id"], r["disease_id"]): r for r in self.store.assessments(week)}
        diseases = [d for d in self.store.diseases() if any(k[1] == d["id"] for k in cells)]
        code = weeks.code(week)
        head = "".join(f'<th scope="col" class="num">{esc(d["name"])}</th>' for d in diseases)
        rows = []
        for u in self.store.units():
            if not any(k[0] == u["id"] for k in cells):
                continue
            tds = []
            for d in diseases:
                r = cells.get((u["id"], d["id"]))
                if r is None:
                    tds.append('<td class="cell none"></td>')
                    continue
                text = "no report" if r["observed"] is None else format(r["observed"], ",")
                mark = {"signal": '<span class="flag" aria-hidden="true">▲</span><span class="vh">Signal: </span>', "too_little_history": '<span class="vh">Too little history: </span>'}.get(r["status"], "")
                tds.append(f'<td class="cell {r["status"]}"><a href="/series?unit={u["id"]}&amp;disease={d["id"]}&amp;week={code}">{mark}{text}</a></td>')
            needs = any(cells.get((u["id"], d["id"])) is not None and cells[(u["id"], d["id"])]["status"] in ("signal", "no_report") for d in diseases)
            rows.append(f'<tr id="unit-{u["id"]}" data-name="{esc(u["name"].casefold())}" data-needs="{int(needs)}"><th scope="row">{esc(u["name"])}</th>{"".join(tds)}</tr>')
        body = f"""{self._week_bar(week, "/units")}
<section class="reading"><div class="says"><p class="kicker">In plain words</p><p>Every unit and every disease for this week, in one table. Each number is the count reported.</p></div>
<div class="howto"><p class="kicker">How to read it</p><p>A red cell with a triangle is a signal. A hatched cell means no report came. A dotted cell has too little history to judge. Select any cell to see its two-year chart.</p></div></section>
<div class="filter" hidden><label for="find">Find a unit</label><input id="find" type="search" autocomplete="off" placeholder="Type part of a name">
<label class="check"><input id="needs" type="checkbox"> Only units with a signal or no report</label><span id="shown" class="small" role="status"></span></div>
<ul class="legend grid-legend"><li><span class="sw cell signal"></span>Signal</li><li><span class="sw cell expected"></span>Within usual range</li>
<li><span class="sw cell no_report"></span>No report</li><li><span class="sw cell too_little_history"></span>Too little history</li></ul>
<div tabindex="0" class="table-wrap grid"><table id="units"><thead><tr><th scope="col">Unit</th>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>"""
        return self.page(f"All units, {weeks.label(week)}", body, "units", week)

    # ------------------------------------------------------------ add reports
    def add(self, query, form) -> str:
        done = ""
        if query.get("done"):
            b = self.store.batch(int(query["done"]))
            if b and b["status"] == "applied":
                s = json.loads(b["summary"])
                done = (f'<section class="done-card" role="status"><span class="done-tick" aria-hidden="true"></span>'
                        f'<div><h2><strong>Saved.</strong> {esc(b["filename"] or "Your file")} is added</h2>'
                        f'<p>{plural(s["new"], "new count")}, {plural(s["changed"], "correction")} and {s["same"]:,} already held. '
                        f'EpiSphere has worked out what is usual for every unit and disease again.</p></div>'
                        f'<p class="btn-row"><a class="btn" href="/">See this week\'s signals</a><a class="btn ghost" href="#file">Add another file</a></p></section>')
        recent = "".join(f'<tr><td>{esc(b["at"][:16].replace("T", " "))} UTC</td><td>{esc(b["filename"] or "pasted")}</td>'
                         f'<td class="num">{json.loads(b["summary"]).get("new", 0):,}</td><td class="num">{json.loads(b["summary"]).get("changed", 0):,}</td></tr>' for b in self.store.batches())
        history = (f'<section class="block"><div class="block-head"><h2>Files added so far</h2></div><div tabindex="0" class="table-wrap"><table><thead><tr><th>When</th><th>File</th>'
                   f'<th class="num">New counts</th><th class="num">Corrections</th></tr></thead><tbody>{recent}</tbody></table></div></section>') if recent else ""
        zero = ("If a unit sent a report for a week but a disease is missing from it, that is read as zero cases."
                if self.store.blanks_are_zero else "A disease missing from a unit's report is read as not reported.")
        icon = ('<svg viewBox="0 0 24 24" width="34" height="34" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
                '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M12 17v-6"/><path d="m9 14 3-3 3 3"/></svg>')
        body = f"""<h1>Add weekly reports</h1>{self._steps(3 if done else 1)}{done}
<section class="block two add-main"><form method="post" action="/add" enctype="multipart/form-data" class="upload"><input type="hidden" name="token" value="{self.token}">
<h2>{"Add another file" if done else "Choose your file"}</h2>
<input id="file" class="drop-input" type="file" name="file" accept=".csv,.txt,text/csv" required aria-describedby="file-help">
<label class="drop" for="file"><span class="drop-icon" aria-hidden="true">{icon}</span>
<span class="drop-main"><span class="drop-hint">Drop your CSV file here, or </span><span class="drop-pick">choose a file</span></span>
<span class="drop-sub" id="file-help">An export from DHIS2, or a sheet saved as CSV. Up to 12 MB.</span>
<span class="drop-file" data-file hidden></span></label>
<button class="btn" type="submit">Check this file</button>
<p class="small">Nothing is saved at this step. You will see what the file holds, and what was refused and why, first.</p></form>
<div><h2>What the file should look like</h2><div tabindex="0" class="table-wrap"><table class="example"><thead><tr><th>unit</th><th>disease</th><th>week</th><th>cases</th></tr></thead>
<tbody><tr><td>Chanda Clinic</td><td>Malaria</td><td>2026W48</td><td>41</td></tr><tr><td>Chanda Clinic</td><td>Measles</td><td>2026W48</td><td>0</td></tr>
<tr><td>Mwila Health Post</td><td>Malaria</td><td>2026W48</td><td>17</td></tr></tbody></table></div>
<p class="small">One count on each row. Columns can be in any order. These names also work: facility, organisation unit; data element; period, date; value, count.
A week can be written 2026W48, 2026-W48 or as any date in that week, such as 2026-11-23.</p>
<p class="small"><a href="/example.csv">Download an example file</a>. Its counts are made up: use it to try this screen, or to copy the layout.</p></div></section>
<section class="reading"><div class="says"><p class="kicker">In plain words</p>
<p>Give EpiSphere a table with one count on each row: the unit, the disease, the week and the number of cases.</p>
<p>You will see exactly what will be saved, and what was refused and why, before anything changes.</p></div>
<div class="howto"><p class="kicker">Rules it keeps</p><p>A row it cannot read is refused, never guessed. A blank count means no report, not zero. {zero} You can change that in <a href="/settings">Settings</a>.</p></div></section>{history}"""
        return self.page("Add reports", body, "add")

    def _steps(self, now: int) -> str:
        names = ["Choose a file", "Check what it holds", "Saved"]
        items = "".join('<li%s><span class="n">%d</span>%s</li>' % (' aria-current="step"' if i == now else (' class="past"' if i < now else ""), i, name)
                        for i, name in enumerate(names, start=1))
        return f'<ol class="steps" aria-label="Steps">{items}</ol>'

    def add_preview(self, query, form) -> str:
        upload = form.get("file")
        if not isinstance(upload, tuple) or not upload[1]:
            raise ValueError("No file was chosen.")
        filename, data = upload
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
        parsed = ingest.parse(text)
        if parsed.problem:
            return self.page("File not accepted", f'<h1>This file was not accepted</h1><div class="notice bad" role="alert">{esc(parsed.problem)}</div><p><a class="btn" href="/add">Choose another file</a></p>', "add")
        p = ingest.preview(self.store, parsed)
        bid = self.store.new_batch(Path(filename or "file").name[:120], "preview", p, parsed.rows)
        names = ""
        if self.store.has_data() and (p["new_units"] or p["new_diseases"]):
            lists = "".join(f'<div><h3>{title}</h3><ul>{"".join(f"<li>{esc(n)}</li>" for n in items[:40])}{f"<li>and {len(items) - 40} more</li>" if len(items) > 40 else ""}</ul></div>'
                            for title, items in (("New units", p["new_units"]), ("New diseases", p["new_diseases"])) if items)
            names = f"""<section class="block"><div class="block-head"><h2>Names not seen before</h2>
<p>Check that none of these is a different spelling of a name already in use. A unit spelt two ways becomes two units, each with half the history.</p></div><div class="names">{lists}</div></section>"""
        refused = ""
        if parsed.errors:
            rows = "".join(f'<tr><td class="num">{line}</td><td>{esc(why)}</td></tr>' for line, why in parsed.errors)
            more = f'<p class="small">Showing the first {len(parsed.errors)} of {parsed.error_count:,}.</p>' if parsed.error_count > len(parsed.errors) else ""
            refused = f"""<section class="block"><div class="block-head"><h2>Rows that were refused</h2><p>These will not be saved. Fix them in the file and add it again; rows already saved are simply recognised.</p></div>
<div tabindex="0" class="table-wrap"><table><thead><tr><th class="num">Line</th><th>What is wrong</th></tr></thead><tbody>{rows}</tbody></table></div>{more}</section>"""
        if not p["accepted"]:
            span = "no weeks"
        elif p["first_week"] == p["last_week"]:
            span = weeks.label(p["first_week"])
        else:
            span = f"{weeks.label(p['first_week'])} to {weeks.label(p['last_week'])}"
        buttons = (f'<form method="post" action="/add/apply"><input type="hidden" name="token" value="{self.token}"><input type="hidden" name="batch" value="{bid}">'
                   f'<button class="btn" type="submit">Save {plural(p["new"] + p["changed"], "count")}</button></form>') if p["new"] + p["changed"] else ""
        body = f"""<h1>Check before saving</h1>{self._steps(2)}<p class="lede">{esc(Path(filename or "file").name)}: {plural(p["accepted"], "row")} read, covering {span}. Nothing has been saved yet.</p>
<div class="tiles"><div class="tile lead calm"><p class="label">New counts</p><p class="value">{p["new"]:,}</p><p class="note">will be added</p></div>
<div class="tile"><p class="label">Corrections</p><p class="value">{p["changed"]:,}</p><p class="note">differ from what is held; the old value is kept on record</p></div>
<div class="tile"><p class="label">Already held</p><p class="value">{p["same"]:,}</p><p class="note">same as before, nothing to do</p></div>
<div class="tile {'alert' if p["refused"] else ''}"><p class="label">Refused</p><p class="value">{p["refused"]:,}</p><p class="note">{plural(p["blanks"], "blank count")} read as no report</p></div></div>
<div class="btn-row">{buttons}<form method="post" action="/add/discard"><input type="hidden" name="token" value="{self.token}"><input type="hidden" name="batch" value="{bid}">
<button class="btn ghost" type="submit">Discard</button></form></div>
<p class="small">Saving adds the new counts and corrections; each old value is kept on record. Discarding leaves everything as it was.</p>{names}{refused}"""
        return self.page("Check before saving", body, "add")

    def add_apply(self, query, form):
        b = self.store.batch(int(form.get("batch", 0)))
        if not b or b["status"] != "preview":
            raise ValueError("That file has already been saved or discarded.")
        ingest.apply(self.store, [tuple(r) for r in json.loads(b["rows"])], b["filename"], b["id"])
        return ("redirect", f"/add?done={b['id']}")

    def add_discard(self, query, form):
        b = self.store.batch(int(form.get("batch", 0)))
        if b and b["status"] == "preview":
            self.store.finish_batch(b["id"], "discarded")
        return ("redirect", "/add")

    # --------------------------------------------------------------- settings
    def settings(self, query, form) -> str:
        rows = "".join(f"""<tr><th scope="row">{esc(d['name'])}</th>
<td><label class="choice"><input type="radio" name="rule_{d['id']}" value="0"{'' if d['any_case'] else ' checked'}><span>Compare with what is usual</span></label></td>
<td><label class="choice"><input type="radio" name="rule_{d['id']}" value="1"{' checked' if d['any_case'] else ''}><span>Every case is a signal</span></label></td></tr>""" for d in self.store.diseases())
        saved = '<div class="notice good" role="status"><strong>Saved.</strong> Every week will be worked out again with these settings.</div>' if query.get("saved") else ""
        body = f"""<h1>Settings</h1>{saved}
<form method="post" action="/settings"><input type="hidden" name="token" value="{self.token}">
<section class="block"><div class="block-head"><h2>How each disease is judged</h2>
<p>Most diseases are compared with what is usual for the unit and the season. For a few, one case is enough and must be checked at once.
Set these to match your national guideline; EpiSphere's first guess is only a starting point.</p></div>
{f'<div tabindex="0" class="table-wrap"><table class="rules"><thead><tr><th>Disease</th><th colspan="2">Rule</th></tr></thead><tbody>{rows}</tbody></table></div>' if rows else '<p class="small">Diseases appear here once reports have been added.</p>'}</section>
<section class="block"><div class="block-head"><h2>A disease missing from a unit's report</h2>
<p>Some systems, DHIS2 among them, leave a disease out of a weekly report when there were no cases. If your reports work that way, a missing disease means zero.
A week in which the unit sent nothing at all is never read as zero.</p></div>
<label class="choice"><input type="radio" name="blanks" value="1"{' checked' if self.store.blanks_are_zero else ''}><span>Read it as zero cases, when the unit reported other diseases that week</span></label>
<label class="choice"><input type="radio" name="blanks" value="0"{'' if self.store.blanks_are_zero else ' checked'}><span>Read it as not reported</span></label></section>
<section class="block"><div class="block-head"><h2>A report sent after silent weeks</h2>
<p>When a unit misses a week, some send that week's cases with their next report. That report then looks larger than one week.
EpiSphere compares it with what is usual for all of those weeks together. The <a href="/checks#late">checks</a> show whether your units do this.</p></div>
<label class="choice"><input type="radio" name="catch_up" value="1"{' checked' if self.store.settings.catch_up else ''}><span>It may include the missed weeks' cases (recommended unless the checks say otherwise)</span></label>
<label class="choice"><input type="radio" name="catch_up" value="0"{'' if self.store.settings.catch_up else ' checked'}><span>It holds one week's cases only</span></label></section>
<button class="btn" type="submit">Save settings</button></form>"""
        return self.page("Settings", body, "settings")

    def save_settings(self, query, form):
        for d in self.store.diseases():
            if f"rule_{d['id']}" in form:
                self.store.set_any_case(d["id"], form[f"rule_{d['id']}"] == "1")
        if form.get("blanks") in ("0", "1"):
            self.store.set("blanks_are_zero", str(form["blanks"]))
        if form.get("catch_up") in ("0", "1"):
            self.store.set("catch_up", str(form["catch_up"]))
        self.store.bump()
        return ("redirect", "/settings?saved=1")

    # ----------------------------------------------------------- how it works
    def how(self, query, form) -> str:
        record_path = Path(__file__).parent / "record.json"
        record = json.loads(record_path.read_text()) if record_path.exists() else None
        table = ""
        if record:
            rows = "".join(f'<tr><th scope="row">{esc(m["name"])}</th><td class="num">{m["found"]}</td><td class="num">{m["delay"]}</td><td class="num">{m["false_flags"]}</td>'
                           f'<td class="num">{m["district"]}</td></tr>' for m in record["methods"])
            short = lambda name: name.split(":")[0]  # noqa: E731
            drawn = charts.range_bars([(short(m["name"]), m["district_range"][0], m["district_range"][1]) for m in record["methods"]],
                                      "False flags a week across a district of 200 series, for each method", "a week")
            table = f"""<figure class="figure-card"><figcaption>False flags a week for an officer watching 20 units and 10 diseases. Fewer is better: each one is a call that finds nothing.</figcaption>{drawn}</figure>
<div tabindex="0" class="table-wrap how-table"><table><thead><tr><th>Method</th><th class="num">Outbreaks found</th><th class="num">Weeks to first flag</th>
<th class="num">False flags per unit per year</th><th class="num">False flags a week in a district of 200 series</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="small">{esc(record["note"])}</p>"""
        body = f"""<h1>How it works</h1>
<p class="lede">EpiSphere does one job. Each week it looks at the counts every unit reported and says which ones need a person to look.</p>
<section class="block two" id="rules"><div><h2>How it decides</h2><ol class="checks">
<li><strong>What is usual?</strong> It takes the same weeks of the year in up to five earlier years, three weeks either side, because most diseases have a season.</li>
<li><strong>Old outbreaks do not raise the bar.</strong> Past weeks that were far above the rest count for less.</li>
<li><strong>How much do counts bounce?</strong> It measures the spread in the unit's own history, since disease counts vary more than chance alone.</li>
<li><strong>Where is the line?</strong> The count an ordinary week would pass about once in a hundred weeks. Above it is a signal. Two weeks running above a lower line is also a signal.</li>
<li><strong>Late cases.</strong> A report that follows silent weeks may hold their cases, so it is compared with what is usual for all of those weeks together. You can switch this off in Settings.</li>
<li><strong>New units.</strong> A unit with too little history borrows the season from the district's other units.</li>
<li><strong>How strong is the evidence?</strong> Each signal says how rarely an ordinary week would be that high: moderate, strong (about once in 740 weeks) or very strong (once in 9,000 or more).</li></ol></div>
<div><h2>Rules it never breaks</h2><ul class="checks plain">
<li>A missing report is never treated as zero cases.</li><li>Fewer than three cases never raise a signal, except for diseases where every case counts.</li>
<li>Every answer shows the count, what was usual and the line it was compared with.</li><li>It stores weekly counts only. There is nowhere to put a patient's name.</li></ul></div></section>
<section class="block"><div class="block-head"><h2>Does it work? The test record</h2>
<p>A method that flags everything finds every outbreak. So each method is scored on two things at once: how many outbreaks it finds, and how many false flags it costs.</p></div>{table}</section>
<section class="block"><div class="block-head"><h2>Do its assumptions hold for your district?</h2>
<p>The test record above uses simulated reports. The <a href="/checks">model checks</a> test the method's assumptions on your own reports: whether ordinary weeks behave as it expects, whether false flags come as often as promised, and whether late reports carry missed weeks' cases.</p></div></section>
<section class="block" id="limits"><div class="block-head"><h2>What it cannot tell you</h2></div><ul class="checks plain">{"".join(f"<li>{esc(l)}</li>" for l in LIMITS)}</ul></section>"""
        return self.page("How it works", body, "how")

    # ------------------------------------------------------------ model checks
    def model_checks(self, query, form) -> str:
        first, last = self._range()
        if last < first:
            return self.page("Model checks", "<h1>Model checks</h1>" + self._empty(), "checks")
        report = checks.run(self.store, last)
        kind = {checks.HOLDS: "holds", checks.SMALL: "minor", checks.AGAINST: "against", checks.UNKNOWN: "unknown"}
        counts = {v: sum(c.verdict == v for c in report.checks) for v in kind}
        cards = "".join(f"""<article class="check {kind[c.verdict]}" id="{c.key}"><header><h2>{esc(c.assumption)}</h2>
<span class="verdict">{esc(c.verdict)}</span></header>
<p><strong>Why it matters.</strong> {esc(c.why)}</p>
<p><strong>What your data show.</strong> {esc(c.result)}</p>{f'<p class="advice"><strong>What to do.</strong> {esc(c.advice)}</p>' if c.advice else ""}
<details><summary>The test used</summary><p>{esc(c.test)}</p></details></article>""" for c in report.checks)
        summary = " · ".join(f"{v}: {n}" for v, n in counts.items() if n)
        body = f"""<h1>Model checks</h1>
<p class="lede">Every method rests on assumptions. These checks test EpiSphere's assumptions on your own reports, so you can see whether its signals can be trusted here.</p>
<p>Checked on the last two years of reports up to {esc(weeks.label(last))}: {report.series} unit and disease series, {report.weeks:,} weeks. Weeks an officer recorded as a real rise are left out.</p>
<p class="checks-summary"><strong>{esc(summary)}</strong></p>
<p class="small">With thousands of weeks a statistical test detects departures too small to matter. So each verdict weighs the test and the size of the departure:
<strong>Holds</strong> (the test finds nothing), <strong>Small departure</strong> (the test finds something, but within the stated margin) or <strong>Does not hold</strong>.
The full reasoning and references are in <a href="{EVIDENCE}methods/">the methods</a>.</p>
<div class="checks-list">{cards}</div>"""
        return self.page("Model checks", body, "checks")

    # ----------------------------------------------------------------- export
    def signals_csv(self, query, form):
        week = self._week(query)
        s = review.summary(self.store, week)
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["week", "unit", "disease", "cases", "usual", "rare_above", "rule", "state", "reason"])
        safe = lambda text: "'" + text if str(text)[:1] in "=+-@" else text  # noqa: E731  a name must never run as a spreadsheet formula
        for x in s.signals:
            w.writerow([weeks.code(week), safe(x["unit"]), safe(x["disease"]), x["observed"], "" if x["expected"] is None else round(x["expected"], 1),
                        "" if x["threshold"] is None else x["threshold"], x["rule"], STATE_LABEL[x["state"]], x["reason"]])
        return ("csv", f"episphere-signals-{weeks.code(week)}.csv", out.getvalue())

    def example_csv(self, query, form):
        """A made-up file in the right shape, to try the Add reports screen with or to copy the layout from."""
        from . import demo
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["unit", "disease", "week", "cases"])
        for unit, disease, week, cases in demo.build():
            w.writerow([unit, disease, weeks.code(week), cases])
        return ("csv", "episphere-example.csv", out.getvalue())


def ask(app: App, method: str, url: str, body: bytes = b"", kind: str = "") -> Tuple[int, Dict[str, str], bytes]:
    """Put one request to the application without a network: what a browser would send, and what it would get back."""
    from urllib.parse import urlsplit
    parts = urlsplit(url)
    environ = {"REQUEST_METHOD": method, "PATH_INFO": parts.path, "QUERY_STRING": parts.query, "CONTENT_TYPE": kind,
               "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body), "HTTP_HOST": "localhost"}
    seen: Dict[str, object] = {}

    def start(status, headers):
        seen["status"], seen["headers"] = int(status[:3]), dict(headers)

    out = b"".join(app(environ, start))
    return seen["status"], seen["headers"], out
