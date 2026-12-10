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

ROOT = Path(__file__).resolve().parent.parent
SOURCE = "https://github.com/moseschisunka/EpiSphere"

# slug, file in the repository, title on the website, one line on what it holds
DOCS: List[Tuple[str, str, str, str]] = [
    ("methods", "METHODS.md", "Methods, assumptions and evidence",
     "The method step by step, where each part comes from, what it assumes and the statistical test for each assumption."),
    ("trial-protocol", "research/TRIALS.md", "Trial protocol",
     "The rules of the simulation trials, written before they ran: what is compared, how, and what counts as Better, As good or Worse."),
    ("trial-results", "research/results/trials.md", "Trial results",
     "Every pre-specified comparison and its verdict, including the ones that did not come out as hoped."),
    ("partner-trial", "research/PARTNER_TRIAL.md", "Partner trial protocol",
     "How EpiSphere will be tested with partners on real district reports, and what would make it confirmed."),
    ("benchmark", "BENCHMARK.md", "Benchmark record",
     "How often each method found outbreaks, and how many false flags it raised, on simulated district reports."),
]
PAGE_OF = {path: slug for slug, path, _, _ in DOCS}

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


def _table(lines: List[str], link) -> str:
    def cells(line: str) -> List[str]:
        line = line.strip()
        if line.startswith("|"):
            line = line[1:]
        if line.endswith("|"):
            line = line[:-1]
        return [c.strip() for c in re.split(r"(?<!\\)\|", line)]

    head, rule, rows = cells(lines[0]), cells(lines[1]), [cells(x) for x in lines[2:]]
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


def blocks(lines: List[str], link, heads: Optional[List[Tuple[int, str, str]]] = None, ids: Optional[Dict[str, int]] = None, shift: int = 0) -> str:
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
            out.append(_table(lines[i:j], link))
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
<link rel="stylesheet" href="{up}static/style.css"></head>
<body class="land doc-page"><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="{up}"><span class="dot" aria-hidden="true"></span>EpiSphere</a>
<nav aria-label="Main"><div class="menu"><a href="{up}#how">How it works</a><a href="{up}evidence/"{' aria-current="page"' if here == "evidence/index.html" else ""}>Evidence</a><a href="{up}try/">Try it</a></div>
<div class="menu more"><a href="{up}demo/">Demonstration</a><a href="{SOURCE}#readme">Download</a></div></nav></div></header>
<main id="main">{body}</main>
<footer class="foot"><div class="wrap"><span>EpiSphere {__version__}. A signal is a reason to check, not a declared outbreak.</span>
<span class="owner">EpiSphere is owned by the {__owner__}, © 2026. It is free software under the GNU Affero General Public License, version 3:
<a href="{SOURCE}">source code</a>.</span></div></footer>
</body></html>"""


ON_TRIAL = ('<div class="on-trial"><span class="trial-mark">On trial</span><p>Every comparison so far uses simulated reports. '
            'EpiSphere stays on trial until a body outside the task force has tested it on real surveillance data and confirmed the results.</p></div>')


def page(slug: str) -> Optional[str]:
    """One document as a page, or None if the document is not here (an installed copy has no research folder)."""
    _, path, title, about = next(d for d in DOCS if d[0] == slug)
    file = ROOT / path
    if not file.is_file():
        return None
    here = f"evidence/{slug}/index.html"
    lines = file.read_text(encoding="utf-8").splitlines()
    first = next((k for k, x in enumerate(lines) if x.startswith("# ")), None)
    heading = lines[first][2:].strip() if first is not None else title
    if first is not None:
        lines = lines[first + 1:]
    heads: List[Tuple[int, str, str]] = []
    top = min((len(m.group(1)) for m in map(HEADING.match, lines) if m), default=2)   # the results use ### for each trial
    content = blocks(lines, linker(path, here), heads, shift=max(0, top - 2))
    toc = "".join(f'<li class="l{level}"><a href="#{anchor}">{text}</a></li>' for level, anchor, text in heads if level == 2)
    nav = (f'<nav class="toc wide" aria-label="On this page"><p class="toc-head">On this page</p><ol>{toc}</ol></nav>'
           f'<details class="toc narrow"><summary>On this page</summary><ol>{toc}</ol></details>' if toc else "")
    others = "".join(f'<li><a href="../{s}/">{html.escape(t)}</a></li>' for s, _, t, _ in DOCS if s != slug)
    more = f'<p class="kicker">Also in the evidence</p><ul>{others}</ul>'
    body = f"""<div class="wrap doc-wrap">
<p class="crumbs"><a href="../">Evidence</a> › {html.escape(title)}</p>
<div class="doc-grid"><aside class="doc-side" aria-label="Contents">{nav}
<div class="side-more wide">{more}</div></aside>
<article class="doc"><p class="kicker">Evidence</p><h1>{inline(heading, linker(path, here))}</h1>{ON_TRIAL}{content}</article>
<nav class="side-more narrow" aria-label="Also in the evidence">{more}</nav></div></div>"""
    return _frame(title, about, here, body)


def index() -> str:
    cards = "".join(f'<li><a class="doc-card" href="{s}/"><strong>{html.escape(t)}</strong><span>{html.escape(a)}</span></a></li>'
                    for s, path, t, a in DOCS if (ROOT / path).is_file())
    body = f"""<section class="wrap doc-wrap"><p class="kicker">Evidence</p><h1>Check every claim</h1>
<p class="lede">Everything we say about EpiSphere's method and how well it works is set out in these documents, with the protocols written before the trials ran and every result, good or bad.</p>
{ON_TRIAL}
<ul class="doc-cards">{cards}</ul>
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
