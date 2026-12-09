"""The online demonstration: EpiSphere's screens saved as plain web pages.

A web host such as GitHub Pages can only serve files. It cannot run EpiSphere,
so it cannot save reports. What it can show is the demonstration: the same
screens, on made-up data, with nothing that can be changed.

Only the made-up demonstration can be written this way. There is no option to
write a district's own reports to a public website, on purpose.
"""
from __future__ import annotations

import io
import posixpath
import re
from html import escape, unescape
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlsplit

from . import demo, weeks
from .store import Store
from .web import STATIC, App

FORM_ONLY = {"/series/action", "/add/apply", "/add/discard"}   # addresses that only receive forms
LINK = re.compile(r'\b(href|src|action|data-href)="(/[^"]*)"')


class Site:
    def __init__(self, weeks_shown: int = 8, last_week: Optional[int] = None):
        self.store = Store(":memory:")
        rows = demo.build(last_week=last_week)
        from . import ingest
        ingest.apply(self.store, rows, "made-up demonstration data")
        self.store.set("demo", "1")
        self.app = App(self.store, readonly=True, shown_weeks=weeks_shown)
        self.first, self.last = self.app._range()

    # ---------------------------------------------------------------- pages
    def get(self, url: str) -> Tuple[int, str, bytes]:
        parts = urlsplit(url)
        environ = {"REQUEST_METHOD": "GET", "PATH_INFO": parts.path, "QUERY_STRING": parts.query, "CONTENT_TYPE": "",
                   "CONTENT_LENGTH": "0", "wsgi.input": io.BytesIO(b""), "HTTP_HOST": "localhost"}
        seen: Dict[str, object] = {}

        def start(status, headers):
            seen["status"], seen["type"] = int(status[:3]), dict(headers).get("Content-Type", "")

        body = b"".join(self.app(environ, start))
        return seen["status"], str(seen["type"]), body

    def place(self, url: str) -> Optional[Tuple[str, str]]:
        """Where an address of the running program lives in the saved site: (address to fetch, file to write)."""
        parts = urlsplit(url)
        path, query = parts.path, {k: v[-1] for k, v in parse_qs(parts.query).items()}
        if path in FORM_ONLY:
            return None
        if path.startswith("/static/"):
            return path, path[1:]
        if path in ("/add", "/settings", "/how"):
            return path, f"{path[1:]}/index.html"
        try:
            week = max(self.first, min(weeks.parse(query["week"]), self.last)) if "week" in query else self.last
        except ValueError:
            return None
        code = weeks.code(week)
        newest = week == self.last
        if path == "/":
            return f"/?week={code}", "index.html" if newest else f"week/{code}/index.html"
        if path == "/units":
            return f"/units?week={code}", "units/index.html" if newest else f"week/{code}/units/index.html"
        if path == "/signals.csv":
            return f"/signals.csv?week={code}", f"week/{code}/signals.csv"
        if path == "/series" and query.get("unit", "").isdigit() and query.get("disease", "").isdigit():
            unit, disease = int(query["unit"]), int(query["disease"])
            return f"/series?unit={unit}&disease={disease}&week={code}", f"week/{code}/unit-{unit}-disease-{disease}/index.html"
        return None

    @staticmethod
    def link(target: str, here: str, base: Optional[str] = None) -> str:
        """The address of one saved file as written inside another."""
        if target.endswith("index.html"):
            target = target[:-len("index.html")]
        if base is not None:
            return base + target
        there = posixpath.relpath(target or ".", posixpath.dirname(here) or ".")
        if target == "" or target.endswith("/"):
            there = "./" if there == "." else there + "/"
        return there

    def rewrite(self, html: str, here: str, queue: List[str], base: Optional[str] = None) -> str:
        def swap(match):
            attr, raw = match.group(1), unescape(match.group(2))
            address, _, fragment = raw.partition("#")
            found = None if attr == "action" else self.place(address)   # there is no program behind the pages to receive a form
            if found is None:
                return f'{attr}="#"'
            fetch, file = found
            queue.append(fetch)
            out = self.link(file, here, base) + ("#" + fragment if fragment else "")
            return f'{attr}="{escape(out)}"'

        return LINK.sub(swap, html)

    # ---------------------------------------------------------------- build
    def build(self, out: Path, base: Optional[str] = None) -> int:
        """Write the whole site into `out`. Returns the number of files written."""
        out = Path(out)
        queue, done = ["/"], {}
        while queue:
            url = queue.pop()
            found = self.place(url)
            if found is None or found[1] in done:
                continue
            fetch, file = found
            status, kind, body = self.get(fetch)
            if status != 200:
                raise RuntimeError(f"{fetch} answered {status} while the demonstration was being written")
            if kind.startswith("text/html"):
                body = self.rewrite(body.decode("utf-8"), file, queue).encode("utf-8")
            done[file] = body
        for name in ("style.css", "app.js"):
            done[f"static/{name}"] = (STATIC / name).read_bytes()
        missing = self.app.page("Page not found", '<h1>Page not found</h1><p>There is nothing at this address. <a href="/">Go to this week</a>.</p>')
        done["404.html"] = self.rewrite(missing, "404.html", [], base if base is not None else "/").encode("utf-8")
        done[".nojekyll"] = b""
        for file, body in done.items():
            target = out / file
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
        return len(done)
