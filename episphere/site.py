"""EpiSphere's website, written as plain files for a host that only serves files.

It has three parts:

  index.html   the front page: who EpiSphere is for, and why
  demo/        the demonstration: the real screens on made-up data, with nothing that can be changed
  try/         EpiSphere running inside the visitor's own browser, on their own reports

A host such as GitHub Pages cannot run EpiSphere, so it never receives anyone's
reports. In `try/` the program runs in the visitor's browser and the reports
stay on their computer. Only the made-up demonstration is ever written into
these files: there is no option to publish a district's own reports, on purpose.
"""
from __future__ import annotations

import json
import posixpath
import re
import zipfile
import io
from html import escape, unescape
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlsplit

from . import demo, landing, weeks
from .store import Store
from .web import SOURCE, STATIC, App, ask

RUNTIME = "314.0.8"   # the version of Pyodide (Python for the browser) that try/ was tested with
RUNTIME_FILES = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
DEMO = "demo/"        # where the demonstration sits inside the site
PAGES = {"/-/": "index.html", "/-/try/": "try/index.html"}   # pages of the site that are not screens of the program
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
        status, headers, body = ask(self.app, "GET", url)
        return status, headers.get("Content-Type", ""), body

    def place(self, url: str) -> Optional[Tuple[str, str]]:
        """Where an address of the running program lives in the saved site: (address to fetch, file to write)."""
        parts = urlsplit(url)
        path, query = parts.path, {k: v[-1] for k, v in parse_qs(parts.query).items()}
        if path in FORM_ONLY:
            return None
        if path.startswith("/static/"):
            return path, path[1:]
        if path == "/example.csv":
            return path, DEMO + "example.csv"
        if path in ("/add", "/settings", "/how", "/checks"):
            return path, f"{DEMO}{path[1:]}/index.html"
        try:
            week = max(self.first, min(weeks.parse(query["week"]), self.last)) if "week" in query else self.last
        except ValueError:
            return None
        code = weeks.code(week)
        newest = week == self.last
        if path == "/":
            return f"/?week={code}", DEMO + ("index.html" if newest else f"week/{code}/index.html")
        if path == "/units":
            return f"/units?week={code}", DEMO + ("units/index.html" if newest else f"week/{code}/units/index.html")
        if path == "/signals.csv":
            return f"/signals.csv?week={code}", f"{DEMO}week/{code}/signals.csv"
        if path == "/series" and query.get("unit", "").isdigit() and query.get("disease", "").isdigit():
            unit, disease = int(query["unit"]), int(query["disease"])
            return f"/series?unit={unit}&disease={disease}&week={code}", f"{DEMO}week/{code}/unit-{unit}-disease-{disease}/index.html"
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
            if address in PAGES:
                return f'{attr}="{escape(self.link(PAGES[address], here, base))}{"#" + fragment if fragment else ""}"'
            found = None if attr == "action" else self.place(address)   # there is no program behind the pages to receive a form
            if found is None:
                return f'{attr}="#"'
            fetch, file = found
            queue.append(fetch)
            out = self.link(file, here, base) + ("#" + fragment if fragment else "")
            return f'{attr}="{escape(out)}"'

        return LINK.sub(swap, html)

    # ---------------------------------------------------------------- build
    def package(self) -> bytes:
        """EpiSphere itself as one file, for the browser to load."""
        root, held = Path(__file__).parent, io.BytesIO()
        with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as z:
            for file in sorted(root.rglob("*")):
                if file.is_file() and file.suffix in (".py", ".json", ".css", ".js") and "__pycache__" not in file.parts:
                    z.writestr(zipfile.ZipInfo(f"episphere/{file.relative_to(root).as_posix()}"), file.read_bytes(), zipfile.ZIP_DEFLATED)
        return held.getvalue()

    def build(self, out: Path, base: Optional[str] = None, runtime: Optional[Path] = None) -> int:
        """Write the whole site into `out`. Returns the number of files written.

        `runtime` is a folder holding Pyodide's files. Given one, the site carries its own copy
        and asks no other website for anything; without one, try/ fetches Pyodide from a public CDN.
        """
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
        for name in ("style.css", "app.js", "browser.js"):
            done[f"static/{name}"] = (STATIC / name).read_bytes()

        # The front page shows the newest week that has signals, so its pictures are never empty.
        from . import review
        week = next((w for w in range(self.last, self.first - 1, -1) if review.summary(self.store, w).signals), self.last)
        front = landing.page(self.store, week, lambda url: self.link(self.place(url)[1], "index.html"))
        done["index.html"] = front.encode("utf-8")

        if runtime is not None:
            for name in RUNTIME_FILES:
                done[f"runtime/{name}"] = (Path(runtime) / name).read_bytes()
        where = "../runtime/" if runtime is not None else f"https://cdn.jsdelivr.net/npm/pyodide@{RUNTIME}/"
        done["try/episphere.zip"] = self.package()
        from . import docs
        done.update(docs.pages())       # the methods, protocols and results as readable pages
        # What the browser fetches to start (the two script modules it imports are not counted): shown as progress.
        fetched = sum(len(done[f"runtime/{name}"]) for name in RUNTIME_FILES if not name.endswith(".mjs")) if runtime is not None else 0
        expected = fetched + len(done["try/episphere.zip"]) if fetched else 0
        total = sum(len(done[f"runtime/{name}"]) for name in RUNTIME_FILES) + len(done["try/episphere.zip"]) if fetched else 0
        done["try/index.html"] = landing.try_page(SOURCE, where, expected, total).encode("utf-8")

        missing = self.app.page("Page not found", '<h1>Page not found</h1><p>There is nothing at this address. <a href="/">Go to the demonstration</a>.</p>'
                                '<p>Links to the demonstration made before December 2026 lack <code>demo/</code> in the address; '
                                'this page sends them on to the same screen.</p>')
        missing = self.rewrite(missing, "404.html", [], base if base is not None else "/")
        done["404.html"] = moved(missing, base if base is not None else "/", sorted({f.split("/")[1] for f in done if f.startswith("demo/") and f.count("/") > 1})).encode("utf-8")
        done[".nojekyll"] = b""
        for file, body in done.items():
            target = out / file
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
        return len(done)


def moved(page: str, base: str, sections: List[str]) -> str:
    """The demonstration moved from the site's root to demo/ (commit 04442fb). A static host cannot redirect,
    so the not-found page sends an old address such as week/2026W49/unit-11-disease-1/ on to demo/week/... ."""
    names = "|".join(re.escape(n) for n in sections) or "(?!)"
    script = ("<script>(function () {"
              f"var base = {json.dumps(base)}, path = location.pathname;"
              "if (path.indexOf(base) !== 0) return;"
              "var rest = path.slice(base.length);"
              f"if (/^({names})(\\/|$)/.test(rest)) location.replace(base + 'demo/' + rest + location.search + location.hash);"
              "})();</script>")
    return page.replace("</head>", script + "</head>", 1)
