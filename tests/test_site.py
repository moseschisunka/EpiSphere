"""EpiSphere's website: a front page, the demonstration (made-up data, nothing can be changed) and the copy that runs in a browser."""
import re
from pathlib import Path

import pytest

from episphere import weeks
from episphere.__main__ import main
from episphere.site import Site

LAST = weeks.parse("2026W49")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    count = Site(weeks_shown=2, last_week=LAST).build(out, base="/EpiSphere/")
    return out, count


def pages(out: Path):
    """The pages of the demonstration."""
    return [p for p in (out / "demo").rglob("*.html")]


def test_every_part_is_written(site):
    out, count = site
    for file in ("index.html", "404.html", ".nojekyll", "static/style.css", "static/app.js", "static/browser.js", "try/index.html", "try/episphere.zip",
                 "demo/index.html", "demo/units/index.html", "demo/how/index.html", "demo/checks/index.html", "demo/add/index.html", "demo/settings/index.html", "demo/example.csv",
                 "demo/week/2026W48/index.html", "demo/week/2026W48/units/index.html", "demo/week/2026W49/signals.csv"):
        assert (out / file).is_file(), file
    assert not (out / "demo/week/2026W47").exists()                  # only the weeks asked for
    assert not (out / "runtime").exists()                            # no copy of Pyodide unless one was given
    assert count == sum(1 for p in out.rglob("*") if p.is_file())
    assert len(list((out / "demo/week/2026W49").glob("unit-*-disease-*/index.html"))) >= 60


def test_every_link_leads_to_a_page_that_was_written(site):
    out, _ = site
    checked = 0
    for page in pages(out) + [out / "index.html", out / "try/index.html"]:
        html = page.read_text(encoding="utf-8")
        assert not re.search(r'\b(?:href|src|action|data-href)="/', html), page          # nothing points at the root of the host
        for url in re.findall(r'\b(?:href|src|data-href)="([^"#][^"]*)"', html):
            if url.startswith("https://"):
                continue
            target = (page.parent / url.split("#")[0]).resolve()
            if target.is_dir():
                target = target / "index.html"
            assert target.is_file() and out.resolve() in target.parents, f"{page}: {url}"
            checked += 1
    assert checked > 1000


def test_the_demonstration_says_what_it_is_on_every_page(site):
    out, _ = site
    for page in pages(out) + [out / "404.html"]:
        html = page.read_text(encoding="utf-8")
        assert "Demonstration." in html and "made up" in html and "owned by the Africa Public Health Task Force" in html
        assert "Try EpiSphere on your own data" in html


def test_nothing_can_be_sent_from_the_demonstration(site):
    out, _ = site
    signal = next(p for p in (out / "demo/week/2026W49").glob("unit-*-disease-*/index.html") if "Record what you found" in p.read_text(encoding="utf-8"))
    for page in (signal, out / "demo/add/index.html", out / "demo/settings/index.html"):
        html = page.read_text(encoding="utf-8")
        assert 'type="submit" disabled>' in html and 'type="submit">' not in html
        assert "Nothing can be saved in the online demonstration." in html
        assert 'name="token"' not in html
    assert all("<form" not in p.read_text(encoding="utf-8") or 'action="#"' in p.read_text(encoding="utf-8") for p in pages(out))


def test_the_page_not_found_page_works_from_any_address(site):
    out, _ = site
    html = (out / "404.html").read_text(encoding="utf-8")
    assert 'href="/EpiSphere/static/style.css"' in html and 'href="/EpiSphere/demo/"' in html and 'href="/EpiSphere/demo/how/"' in html
    assert 'href="/EpiSphere/try/"' in html and 'href="/EpiSphere/"' in html


def test_the_front_page_says_who_it_is_for_and_sends_them_to_try_it(site):
    out, _ = site
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "Know which health units to call this week." in html
    assert html.count('href="try/"') >= 2 and 'href="demo/"' in html                       # try it on your own data comes first, twice
    assert "Why it matters now" in html and "Tell us" in html and 'id="tell-us"' in html
    assert "simulated reports" in html                                                    # the test record is labelled for what it is
    assert "Every unit and number in it is made up." in html                              # and so are the pictures
    assert 'class="card ' in html and "<svg" in html                                      # the pictures are real screens, not drawings
    assert "owned by the" in html and "GNU Affero General Public License" in html


def test_the_browser_copy_carries_the_whole_program(site):
    import io, zipfile
    out, _ = site
    names = set(zipfile.ZipFile(io.BytesIO((out / "try/episphere.zip").read_bytes())).namelist())
    for name in ("episphere/__init__.py", "episphere/inbrowser.py", "episphere/web.py", "episphere/detect.py", "episphere/record.json", "episphere/static/style.css"):
        assert name in names, name
    assert not any("__pycache__" in n or n.endswith(".db") for n in names)                # the program only: never anyone's reports
    html = (out / "try/index.html").read_text(encoding="utf-8")
    assert 'name="episphere-runtime" content="https://cdn.jsdelivr.net/npm/pyodide@' in html and "Nothing you add is sent to us or to anyone else." in html
    assert 'name="episphere-bytes" content="0"' in html and 'role="progressbar"' in html  # size unknown from a CDN: progress without a total


def test_the_site_can_carry_its_own_copy_of_the_runtime(tmp_path):
    from episphere.site import RUNTIME_FILES
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    for name in RUNTIME_FILES:
        (runtime / name).write_bytes(b"x")
    Site(weeks_shown=1, last_week=LAST).build(tmp_path / "s", runtime=runtime)
    assert all((tmp_path / "s" / "runtime" / name).is_file() for name in RUNTIME_FILES)
    html = (tmp_path / "s" / "try/index.html").read_text(encoding="utf-8")
    assert 'name="episphere-runtime" content="../runtime/"' in html
    fetched = sum(1 for name in RUNTIME_FILES if not name.endswith(".mjs")) + (tmp_path / "s" / "try/episphere.zip").stat().st_size
    assert f'name="episphere-bytes" content="{fetched}"' in html                       # real progress while it downloads


def test_the_command_writes_the_site(tmp_path, capsys):
    assert main(["demo-site", "--out", str(tmp_path / "s"), "--weeks", "1"]) == 0
    assert (tmp_path / "s" / "index.html").is_file() and (tmp_path / "s" / "demo" / "index.html").is_file()
    assert "made-up data only" in capsys.readouterr().out


def test_old_demonstration_addresses_are_sent_on_to_demo(site):
    # The demonstration lived at the site's root until it moved to demo/; old links such as
    # /EpiSphere/week/2026W49/unit-11-disease-1/ must reach the same screen, not a dead end.
    out, _ = site
    html = (out / "404.html").read_text(encoding="utf-8")
    pattern = re.search(r"/\^\(([^)]*)\)", html).group(1).split("|")
    assert {"week", "units", "how", "checks", "settings", "add"} <= set(pattern) and "demo" not in pattern and "try" not in pattern
    assert "location.replace(base + 'demo/' + rest" in html and 'var base = "/EpiSphere/"' in html
