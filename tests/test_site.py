"""The online demonstration: plain pages, made-up data, nothing that can be changed."""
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
    return [p for p in out.rglob("*.html") if p.name != "404.html"]


def test_every_screen_is_written(site):
    out, count = site
    for file in ("index.html", "units/index.html", "how/index.html", "add/index.html", "settings/index.html", "404.html", ".nojekyll",
                 "static/style.css", "static/app.js", "week/2026W48/index.html", "week/2026W48/units/index.html", "week/2026W49/signals.csv"):
        assert (out / file).is_file(), file
    assert not (out / "week/2026W47").exists()                  # only the weeks asked for
    assert count == sum(1 for p in out.rglob("*") if p.is_file())
    assert len(list((out / "week/2026W49").glob("unit-*-disease-*/index.html"))) >= 60


def test_every_link_leads_to_a_page_that_was_written(site):
    out, _ = site
    checked = 0
    for page in pages(out):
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
        assert "Online demonstration." in html and "made up" in html and "owned by the Africa Public Health Task Force" in html


def test_nothing_can_be_sent_from_the_demonstration(site):
    out, _ = site
    signal = next(p for p in (out / "week/2026W49").glob("unit-*-disease-*/index.html") if "Record what you found" in p.read_text(encoding="utf-8"))
    for page in (signal, out / "add/index.html", out / "settings/index.html"):
        html = page.read_text(encoding="utf-8")
        assert 'type="submit" disabled>' in html and 'type="submit">' not in html
        assert "Nothing can be saved in the online demonstration." in html
        assert 'name="token"' not in html
    assert all("<form" not in p.read_text(encoding="utf-8") or 'action="#"' in p.read_text(encoding="utf-8") for p in pages(out))


def test_the_page_not_found_page_works_from_any_address(site):
    out, _ = site
    html = (out / "404.html").read_text(encoding="utf-8")
    assert 'href="/EpiSphere/static/style.css"' in html and 'href="/EpiSphere/"' in html and 'href="/EpiSphere/how/"' in html


def test_the_command_writes_the_site(tmp_path, capsys):
    assert main(["demo-site", "--out", str(tmp_path / "s"), "--weeks", "1"]) == 0
    assert (tmp_path / "s" / "index.html").is_file() and "made-up data" in capsys.readouterr().out
