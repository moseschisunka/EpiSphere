"""The evidence documents (methods, trial protocols, trial results) as web pages.

The documents are written in Markdown so that they read well as plain text and on
GitHub. Many readers find a raw Markdown file hard to read, so the website shows
each one as an ordinary page. This module turns the small part of Markdown the
documents use into HTML: headings, paragraphs, lists (one level of nesting),
tables, links, emphasis, inline code and the few HTML tags the equations need
(<sub>, <sup>). It is not a general Markdown converter, and tests keep it honest
on the real documents.
"""
from __future__ import annotations

import html
import posixpath
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import __owner__, __version__
from .theme import BUTTON as THEME_BUTTON, HEAD as THEME_HEAD

ROOT = Path(__file__).resolve().parent.parent
SOURCE = "https://github.com/moseschisunka/EpiSphere"

# slug, file in the repository, title on the website, one line on what it holds; in the order to read them
DOCS: List[Tuple[str, str, str, str]] = [
    ("methods", "METHODS.md", "Methods, assumptions and evidence",
     "The method step by step, where each part comes from, what it assumes and the statistical test for each assumption."),
    ("trial-protocol", "research/TRIALS.md", "Trial protocol",
     "The rules of the simulation trials, written before they ran: what is compared, how, and what counts as Better, As good or Worse."),
    ("trial-results", "research/results/trials.md", "Trial results",
     "Every pre-specified comparison and its verdict, including the ones that did not come out as hoped."),
    ("benchmark", "BENCHMARK.md", "Benchmark record",
     "How often each method found outbreaks, and how many false flags it raised, on simulated district reports."),
    ("partner-trial", "research/PARTNER_TRIAL.md", "Partner trial protocol",
     "How EpiSphere will be tested with partners on real district reports, and what would make it confirmed."),
]
PAGE_OF = {path: slug for slug, path, _, _ in DOCS}
QUESTION = {
    "methods": "How does it work, and what does it assume?",
    "trial-protocol": "What did we promise before the trials ran?",
    "trial-results": "What happened?",
    "benchmark": "How often does each method find outbreaks?",
    "partner-trial": "What comes next, on real reports?",
}
CONFIRMED = "partner-trial/#14-when-on-trial-becomes-confirmed"

# the verdicts the trials give, with a sign that does not rely on colour
VERDICTS = {"Better": ("better", "▲"), "As good": ("same", "="), "Inconclusive": ("unclear", "?"), "Worse": ("worse", "▼")}

ALLOWED_TAGS = ("sub", "sup", "br")


def slugify(text: str) -> str:
    """The anchor GitHub gives a heading, so that links written for GitHub work here too."""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[`*_]|\[|\]\([^)]*\)", "", text).strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def inline(text: str, link: Callable[[str], str]) -> str:
    """One line of Markdown text to HTML."""
    out = []
    for i, part in enumerate(re.split(r"(`[^`]+`)", text)):
        if i % 2:
            out.append(f"<code>{html.escape(part[1:-1], quote=False)}</code>")
            continue
        s = html.escape(part, quote=False)
        tags = "|".join(ALLOWED_TAGS)
        s = re.sub(rf"&lt;(/?(?:{tags}))&gt;", r"<\1>", s)
        s = re.sub(r"&amp;(#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);", r"&\1;", s)
        s = re.sub(r"&lt;(https?://[^\s&]+)&gt;", lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>', s)
        out.append(s)
    s = "".join(out)
    # links may hold code in their text, so they are found after code is rendered
    def anchor(m) -> str:
        to = link(html.unescape(m.group(2)))
        text = m.group(1)
        name = re.sub(r"</?code>", "", text)
        if to is not None and name.endswith(".md"):
            # a file name such as TRIALS.md reads as code; give the page its title instead
            title = next((t for s, _, t, _ in DOCS if f"evidence/{s}/" in to), None)
            text = title or text
        return text if to is None else f'<a href="{html.escape(to)}">{text}</a>'
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", anchor, s)
    s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", s)
    return s


def _cells(line: str) -> List[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", line)]


DIFF = re.compile(r"^([+\-−]?\d+(?:\.\d+)?)\s*\(([+\-−]?\d+(?:\.\d+)?)\s+to\s+([+\-−]?\d+(?:\.\d+)?)\)")


def verdict(cell: str) -> Tuple[str, bool]:
    """The verdict word in a results cell such as '**Worse** (not as hoped)', and whether it came out as hoped."""
    m = re.match(r"\*\*(.+?)\*\*", cell.strip())
    return (m.group(1) if m else cell.strip("* ")).strip(), "not as hoped" not in cell


def _num(x: str) -> float:
    return float(x.replace("−", "-"))


def _forest(lines: List[str], link, section: str, found: list) -> Optional[str]:
    """A table of pre-specified comparisons as a forest plot: each difference with its 95% interval,
    the verdict in words beside it, and every figure still in the table below."""
    head = _cells(lines[0])
    need = ("Condition", "Comparator", "Verdict", "Hypothesis")
    dcol = next((h for h in head if h.startswith("Difference")), None)
    if dcol is None or not all(h in head for h in need):
        return None
    rows = [dict(zip(head, _cells(x))) for x in lines[2:]]
    parsed = [DIFF.match(r.get(dcol, "")) for r in rows]
    if not all(parsed):
        return None
    span = max(max(abs(_num(m.group(2))), abs(_num(m.group(3)))) for m in parsed)
    top = max(5, int(-(-span // 5) * 5))
    def pos(x: float) -> str:
        return f"{(x + top) / (2 * top) * 100:.2f}%"
    items = []
    for k, (r, m) in enumerate(zip(rows, parsed), 1):
        word, hoped = verdict(r["Verdict"])
        cls, sign = VERDICTS.get(word, ("same", "·"))
        est, lo, hi = (_num(m.group(i)) for i in (1, 2, 3))
        rid = f"{section}-{k}" if section else f"result-{k}"
        found.append({"id": rid, "word": word, "hoped": hoped, "label": f'{r["Condition"]}, against {r["Comparator"]}'})
        miss = '' if hoped else '<span class="nh">Not as hoped</span>'
        items.append(
            f'<li class="fr{"" if hoped else " missed"}" id="{rid}">'
            f'<div class="fr-label"><strong>{inline(r["Condition"], link)}</strong><span>against {inline(r["Comparator"], link)}</span></div>'
            f'<div class="fr-plot" aria-hidden="true"><span class="fr-zero"></span>'
            f'<span class="fr-ci" style="left:{pos(lo)};width:{(hi - lo) / (2 * top) * 100:.2f}%"></span>'
            f'<span class="fr-dot" style="left:{pos(est)}"></span></div>'
            f'<div class="fr-val">{html.escape(m.group(0))}<span>points</span></div>'
            f'<div class="fr-verdict"><span class="vd v-{cls}"><b aria-hidden="true">{sign}</b>{html.escape(word)}</span>{miss}'
            f'<span class="fr-hope">Hoped for: {html.escape(r["Hypothesis"])}</span></div></li>')
    axis = (f'<div class="fr fr-foot" aria-hidden="true"><span></span><div><div class="fr-axis"><span style="left:0">−{top}</span>'
            f'<span style="left:50%">0</span><span style="left:100%">+{top}</span></div>'
            f'<div class="fr-sides"><span>← comparator found more</span><span>ours found more →</span></div></div></div>')
    return (f'<figure class="forest"><figcaption>Difference in the share of outbreaks found, in percentage points, '
            f'with its 95% confidence interval. Right of the centre line, ours found more.</figcaption>'
            f'<ul>{"".join(items)}</ul>{axis}</figure>'
            f'<details class="all-figs"><summary>Every figure, as a table</summary>{_table(lines, link)}</details>')


def _table(lines: List[str], link) -> str:
    head, rule, rows = _cells(lines[0]), _cells(lines[1]), [_cells(x) for x in lines[2:]]
    align = ["right" if r.endswith(":") and not r.startswith(":") else "center" if r.startswith(":") and r.endswith(":") else "" for r in rule]

    def td(tag: str, text: str, i: int) -> str:
        a = f' class="{"num" if align[i] == "right" else "mid"}"' if i < len(align) and align[i] else ""
        scope = ' scope="col"' if tag == "th" else ""
        return f"<{tag}{scope}{a}>{inline(text, link)}</{tag}>"

    thead = "".join(td("th", c, i) for i, c in enumerate(head))
    body = "".join("<tr>" + "".join(td("td", c, i) for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="table-wrap" tabindex="0"><table><thead><tr>{thead}</tr></thead><tbody>{body}</tbody></table></div>'


ITEM = re.compile(r"^( *)([-*+]|\d+[.)])\s+(.*)$")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def blocks(lines: List[str], link, heads: Optional[List[Tuple[int, str, str]]] = None, ids: Optional[dict] = None, shift: int = 0) -> str:
    """Markdown lines to HTML blocks. Headings are listed in `heads` for a table of contents,
    and raised by `shift` levels, so a document whose sections start at ### still reads h1, h2, h3."""
    out: List[str] = []
    ids = ids if ids is not None else {}
    i, n = 0, len(lines)

    def is_table(k: int) -> bool:
        return lines[k].lstrip().startswith("|") and k + 1 < n and re.match(r"^\s*\|?\s*:?-{3,}", lines[k + 1]) is not None

    def starts_block(k: int) -> bool:
        return bool(HEADING.match(lines[k]) or ITEM.match(lines[k]) or is_table(k) or re.match(r"^\s*(-{3,}|\*{3,})\s*$", lines[k]))

    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = HEADING.match(line)
        if m:
            level, text = max(1, len(m.group(1)) - shift), m.group(2)
            level = min(level, ids.get("\0level", 1) + 1)       # never skip a level (h1 straight to h3)
            ids["\0level"] = level
            base = slugify(text)
            count = ids.get(base, 0)
            ids[base] = count + 1
            anchor = base if count == 0 else f"{base}-{count}"
            ids["\0last"], ids["\0lasttitle"] = anchor, inline(text, link)
            if heads is not None:
                heads.append((level, anchor, inline(text, link)))
            out.append(f'<h{level} id="{anchor}">{inline(text, link)}</h{level}>')
            i += 1
            continue
        if re.match(r"^\s*(-{3,}|\*{3,})\s*$", line):
            out.append("<hr>")
            i += 1
            continue
        if is_table(i):
            j = i
            while j < n and lines[j].lstrip().startswith("|"):
                j += 1
            found = ids.setdefault("\0results", [])
            mark = len(found)
            forest = _forest(lines[i:j], link, ids.get("\0last", ""), found)
            if forest is not None:
                ids.setdefault("\0groups", []).append((ids.get("\0last", ""), ids.get("\0lasttitle", ""), found[mark:]))
            out.append(forest or _table(lines[i:j], link))
            i = j
            continue
        m = ITEM.match(line)
        if m:
            indent = len(m.group(1))
            ordered = m.group(2)[0].isdigit()
            start = int(re.match(r"\d+", m.group(2)).group()) if ordered else 1
            items: List[List[str]] = []
            loose = False
            while i < n:
                m = ITEM.match(lines[i])
                if not m or len(m.group(1)) != indent or m.group(2)[0].isdigit() != ordered:
                    break
                body_indent = indent + len(m.group(2)) + 1
                body = [m.group(3)]
                i += 1
                while i < n:
                    nxt = lines[i]
                    if not nxt.strip():
                        # a blank line: the item goes on only if the next line is indented under it
                        k = i
                        while k < n and not lines[k].strip():
                            k += 1
                        if k < n and len(lines[k]) - len(lines[k].lstrip()) >= body_indent:
                            body.extend([""] * (k - i))
                            loose = True
                            i = k
                            continue
                        break
                    lead = len(nxt) - len(nxt.lstrip())
                    sub = ITEM.match(nxt)
                    if sub and lead <= indent:
                        break                       # the next item of this list, or of an outer one
                    if lead < body_indent and (HEADING.match(nxt) or is_table(i)):
                        break
                    body.append(nxt[min(lead, body_indent):])
                    i += 1
                items.append(body)
                k = i
                while k < n and not lines[k].strip():
                    k += 1
                if k < n and k > i and ITEM.match(lines[k]) and len(ITEM.match(lines[k]).group(1)) == indent:
                    loose = True
                    i = k
            rendered = []
            for body in items:
                inner = blocks(body, link, None, ids, shift)
                if not loose and inner.startswith("<p>") and inner.count("<p>") == 1:
                    inner = inner[3:].replace("</p>", "", 1)
                rendered.append(f"<li>{inner}</li>")
            tag = "ol" if ordered else "ul"
            first = f' start="{start}"' if ordered and start != 1 else ""
            out.append(f"<{tag}{first}>{''.join(rendered)}</{tag}>")
            continue
        # a paragraph: lines up to a blank line or the start of another block
        j = i
        para: List[str] = []
        while j < n and lines[j].strip() and (j == i or not starts_block(j)):
            para.append(lines[j])
            j += 1
        display = all(p.startswith("  ") for p in para)
        text = " ".join(p.strip() for p in para)
        out.append(f'<p class="eq">{inline(text, link)}</p>' if display else f"<p>{inline(text, link)}</p>")
        i = j
    return "".join(out)


def linker(doc: str, here: str) -> Callable[[str], Optional[str]]:
    """Where a link in the document `doc` should go from the page at `here` (relative to the site root).

    A link to another document opens its page. A link to a file of code is shown as plain text, not a link:
    readers are not sent into the source code (it is offered once, for those who want to get EpiSphere)."""
    up = "../" * here.count("/")

    def link(url: str) -> str:
        if re.match(r"^[a-z]+:|^//|^#", url):
            return url
        path, _, mark = url.partition("#")
        target = posixpath.normpath(posixpath.join(posixpath.dirname(doc), path)) if path else doc
        if target in PAGE_OF:
            return f"{up}evidence/{PAGE_OF[target]}/" + (f"#{mark}" if mark else "")
        return None
    return link


def _frame(title: str, description: str, here: str, body: str) -> str:
    up = "../" * here.count("/")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · EpiSphere</title>
<meta name="description" content="{html.escape(description)}">
{THEME_HEAD}<link rel="stylesheet" href="{up}static/style.css"></head>
<body class="land doc-page"><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="{up}"><span class="dot" aria-hidden="true"></span>EpiSphere</a>
<nav aria-label="Main"><div class="menu"><a href="{up}#how">How it works</a><a href="{up}evidence/"{' aria-current="page"' if here == "evidence/index.html" else ""}>Evidence</a><a href="{up}try/">Try it</a></div>
<div class="menu more"><a href="{up}demo/">Demonstration</a><a href="{SOURCE}#readme">Download</a></div></nav>{THEME_BUTTON}</div></header>
<main id="main">{body}</main>
<footer class="foot"><div class="wrap"><span>EpiSphere {__version__}. A signal is a reason to check, not a declared outbreak.</span>
<span class="owner">EpiSphere is owned by the {__owner__}, © 2026. It is free software under the GNU Affero General Public License, version 3:
<a href="{SOURCE}">source code</a>.</span></div></footer>
</body></html>"""


def on_trial(up: str, here_slug: str = "") -> str:
    """The notice every evidence page carries while EpiSphere is on trial."""
    to = f"#{CONFIRMED.split('#')[1]}" if here_slug == "partner-trial" else f"{up}evidence/{CONFIRMED}"
    return ('<div class="on-trial"><span class="trial-mark">On trial</span><p>Every comparison so far uses simulated reports. '
            'EpiSphere stays on trial until a body outside the task force has tested it on real surveillance data and confirmed the results. '
            f'<a href="{to}">What would confirm it</a></p></div>')


ANCHORS_ONLY = re.compile(r"\[[^\]]+\]\(#[^)]+\)")


def _drop_contents(lines: List[str]) -> List[str]:
    """Remove a document's own list of contents: the page shows its contents beside the text."""
    out, i, n = [], 0, len(lines)
    while i < n:
        if lines[i].strip().rstrip(":").startswith("Contents") and (i == 0 or not lines[i - 1].strip()):
            j = i
            while j < n and lines[j].strip():          # the paragraph that starts with "Contents"
                j += 1
            k = j
            if lines[i].strip() == "Contents":          # a heading line, with the list after it
                while k < n and not lines[k].strip():
                    k += 1
                j = k
                while j < n and ITEM.match(lines[j]):
                    j += 1
            rest = ANCHORS_ONLY.sub("", " ".join(lines[i:j]))
            if j > i + 1 and not re.sub(r"Contents:?|[\s·.\d]", "", rest):
                i = j
                continue
        out.append(lines[i])
        i += 1
    return out


def _read(slug: str):
    """A document rendered: its heading, its HTML, its headings and its pre-specified results by section."""
    _, path, title, _ = next(d for d in DOCS if d[0] == slug)
    file = ROOT / path
    if not file.is_file():
        return None
    here = f"evidence/{slug}/index.html"
    text = file.read_text(encoding="utf-8")
    lines = text.splitlines()
    first = next((k for k, x in enumerate(lines) if x.startswith("# ")), None)
    heading = lines[first][2:].strip() if first is not None else title
    if first is not None:
        lines = lines[first + 1:]
    lines = _drop_contents(lines)
    heads: List[Tuple[int, str, str]] = []
    ids: dict = {}
    top = min((len(m.group(1)) for m in map(HEADING.match, lines) if m), default=2)   # the results use ### for each trial
    content = blocks(lines, linker(path, here), heads, ids, shift=max(0, top - 2))
    minutes = max(1, round(len(re.findall(r"\w+", text)) / 220))
    return {"heading": inline(heading, linker(path, here)), "content": content, "heads": heads,
            "groups": ids.get("\0groups", []), "minutes": minutes}


def _glance(groups) -> str:
    """The results at a glance: every comparison as a mark, trial by trial, and which ones did not come out as hoped."""
    every = [r for _, _, rows in groups for r in rows]
    missed = [r for r in every if not r["hoped"]]
    rows = []
    for anchor, title, found in groups:
        marks = "".join(f'<a class="vd-mark v-{VERDICTS.get(r["word"], ("same", ""))[0]}{"" if r["hoped"] else " missed"}" href="#{r["id"]}" '
                        f'title="{html.escape(r["label"])}: {html.escape(r["word"])}">'
                        f'<span aria-hidden="true">{VERDICTS.get(r["word"], ("", "·"))[1]}</span>'
                        f'<span class="vh">{html.escape(r["label"])}: {html.escape(r["word"])}{"" if r["hoped"] else ", not as hoped"}</span></a>'
                        for r in found)
        ok = sum(r["hoped"] for r in found)
        rows.append(f'<li><a class="g-title" href="#{anchor}">{title}</a><span class="g-marks">{marks}</span>'
                    f'<span class="g-count{"" if ok == len(found) else " short"}">{ok} of {len(found)} as hoped</span></li>')
    which = "".join(f'<li><a href="#{r["id"]}">{html.escape(r["label"])}</a>: {html.escape(r["word"])}</li>' for r in missed)
    key = "".join(f'<li><span class="vd v-{c}"><b aria-hidden="true">{sign}</b>{w}</span></li>' for w, (c, sign) in VERDICTS.items())
    return (f'<section class="glance" aria-labelledby="glance"><h2 id="glance">At a glance</h2>'
            f'<div class="g-stats"><p><b>{len(every)}</b>comparisons, each set before the trials ran</p>'
            f'<p><b>{len(every) - len(missed)}</b>came out as the protocol hoped</p>'
            f'<p class="{"short" if missed else ""}"><b>{len(missed)}</b>did not, and are reported in full</p></div>'
            f'<ul class="g-key" aria-label="Verdicts">{key}</ul>'
            f'<ol class="g-rows">{"".join(rows)}</ol>'
            + (f'<div class="g-missed"><p><strong>Not as hoped:</strong></p><ul>{which}</ul></div>' if missed else "")
            + '</section>')


def results_summary() -> Optional[Tuple[int, int]]:
    """How many pre-specified comparisons there are, and how many came out as hoped."""
    doc = _read("trial-results")
    if doc is None:
        return None
    every = [r for _, _, rows in doc["groups"] for r in rows]
    return len(every), sum(r["hoped"] for r in every)


SPY = """<script>(() => {
  const links = [...document.querySelectorAll('.toc.wide a')];
  const heads = links.map(a => document.getElementById(decodeURIComponent(a.hash.slice(1)))).filter(Boolean);
  if (!heads.length || !('IntersectionObserver' in window)) return;
  let now = null;
  const mark = () => {
    let at = heads[0];
    for (const h of heads) if (h.getBoundingClientRect().top < 140) at = h;
    const a = links[heads.indexOf(at)];
    if (a === now) return;
    if (now) now.removeAttribute('aria-current');
    now = a; a.setAttribute('aria-current', 'location');
  };
  const watch = new IntersectionObserver(mark, { rootMargin: '0px 0px -55% 0px' });
  heads.forEach(h => watch.observe(h)); mark();
})();</script>"""


def page(slug: str) -> Optional[str]:
    """One document as a page, or None if the document is not here (an installed copy has no research folder)."""
    doc = _read(slug)
    if doc is None:
        return None
    _, path, title, about = next(d for d in DOCS if d[0] == slug)
    here = f"evidence/{slug}/index.html"
    heads = doc["heads"]
    sections = [h for h in heads if h[0] == 2]
    toc = "".join(f'<li><a href="#{anchor}">{text}</a></li>' for _, anchor, text in sections)
    glance = _glance(doc["groups"]) if doc["groups"] else ""
    if glance:
        toc = '<li><a href="#glance">At a glance</a></li>' + toc
    nav = (f'<nav class="toc wide" aria-label="On this page"><p class="toc-head">On this page</p><ol>{toc}</ol></nav>'
           f'<details class="toc narrow"><summary>On this page <span>{len(sections)} sections</span></summary><ol>{toc}</ol></details>' if toc else "")
    others = "".join(f'<li><a href="../{s}/">{html.escape(t)}</a></li>' for s, _, t, _ in DOCS if s != slug)
    more = f'<p class="kicker">Also in the evidence</p><ul>{others}</ul>'
    order = [d for d in DOCS if (ROOT / d[1]).is_file()]
    k = next(i for i, d in enumerate(order) if d[0] == slug)
    prev = (f'<a class="prev" href="../{order[k - 1][0]}/"><span>Previous</span>{html.escape(order[k - 1][2])}</a>' if k > 0 else "<span></span>")
    nxt = (f'<a class="next" href="../{order[k + 1][0]}/"><span>Next</span>{html.escape(order[k + 1][2])}</a>' if k + 1 < len(order) else
           '<a class="next" href="../"><span>Back to</span>All the evidence</a>')
    meta = (f'<p class="doc-meta"><span>{html.escape(QUESTION.get(slug, ""))}</span>'
            f'<span>{doc["minutes"]} min read{f" · {len(sections)} sections" if sections else ""}</span></p>')
    body = f"""<div class="wrap doc-wrap">
<p class="crumbs"><a href="../">Evidence</a> › {html.escape(title)}</p>
<div class="doc-grid"><aside class="doc-side" aria-label="Contents">{nav}
<div class="side-more wide">{more}</div></aside>
<article class="doc"><h1>{doc["heading"]}</h1>{meta}{on_trial("../../", slug)}{glance}{doc["content"]}
<nav class="pager" aria-label="Previous and next document">{prev}{nxt}</nav>
<p class="to-top"><a href="#main">Back to the top</a></p></article>
<nav class="side-more narrow" aria-label="Also in the evidence">{more}</nav></div></div>{SPY}"""
    return _frame(title, about, here, body)


def index() -> str:
    steps = []
    for n, (s, path, t, a) in enumerate([d for d in DOCS if (ROOT / d[1]).is_file()], 1):
        doc = _read(s)
        parts = len([h for h in doc["heads"] if h[0] == 2])
        steps.append(f'<li><a class="doc-card" href="{s}/"><span class="step" aria-hidden="true">{n}</span>'
                     f'<span class="dc-body"><span class="dc-q">{html.escape(QUESTION[s])}</span><strong>{html.escape(t)}</strong>'
                     f'<span class="dc-about">{html.escape(a)}</span>'
                     f'<span class="dc-meta">{doc["minutes"]} min read{f" · {parts} sections" if parts else ""}</span></span>'
                     f'<span class="dc-go" aria-hidden="true">→</span></a></li>')
    tally = results_summary()
    stats = ""
    if tally:
        total, hoped = tally
        stats = (f'<div class="g-stats wide-stats"><p><b>{total}</b>comparisons, each set before the trials ran</p>'
                 f'<p><b>{hoped}</b>came out as the protocol hoped</p>'
                 f'<p class="{"short" if total - hoped else ""}"><b>{total - hoped}</b>did not: <a href="trial-results/#glance">see which</a></p></div>')
    body = f"""<section class="wrap doc-wrap ev-index"><p class="kicker">Evidence</p><h1>Check every claim</h1>
<p class="lede">Everything we say about EpiSphere's method and how well it works is set out in these documents, with the protocols written before the trials ran and every result, good or bad.</p>
{stats}
{on_trial("../")}
<h2 class="path-head">Read them in this order</h2>
<ol class="doc-cards">{''.join(steps)}</ol>
<p class="small">Every number can be reproduced. Researchers who <a href="{SOURCE}#readme">download EpiSphere</a> can run <code>python research/trials.py --verify</code> to check the saved results against their checksums.</p></section>"""
    return _frame("Evidence", "EpiSphere's methods, trial protocols and trial results.", "evidence/index.html", body)


def pages() -> Dict[str, bytes]:
    """Every evidence page, by its file in the site."""
    out = {"evidence/index.html": index().encode("utf-8")}
    for slug, *_ in DOCS:
        text = page(slug)
        if text is not None:
            out[f"evidence/{slug}/index.html"] = text.encode("utf-8")
    return out
