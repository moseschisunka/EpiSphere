"""The screens, driven the way a browser drives them, without starting a server."""
import io
import re
from urllib.parse import urlencode
from pathlib import Path

import pytest

from episphere import demo, ingest, weeks
from episphere.store import Store
from episphere.web import App
from episphere.theme import BUTTON as THEME_BUTTON

LAST = weeks.parse("2026W49")


def call(app, method, path, form=None, upload=None, host="localhost:8765"):
    path, _, query = path.partition("?")
    body, kind = b"", ""
    if upload is not None:
        boundary = "xxBOUNDARYxx"
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in (form or {}).items()]
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{upload[0]}"\r\nContent-Type: text/csv\r\n\r\n'.encode() + upload[1] + b"\r\n")
        body, kind = b"".join(parts) + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"
    elif form is not None:
        body, kind = urlencode(form).encode(), "application/x-www-form-urlencoded"
    environ = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query, "CONTENT_TYPE": kind,
               "CONTENT_LENGTH": str(len(body)), "wsgi.input": io.BytesIO(body), "HTTP_HOST": host}
    seen = {}

    def start(status, headers):
        seen["status"], seen["headers"] = int(status[:3]), dict(headers)

    out = b"".join(app(environ, start))
    return seen["status"], seen["headers"], out.decode("utf-8")


@pytest.fixture
def empty(tmp_path):
    return App(Store(str(tmp_path / "empty.db")))


@pytest.fixture(scope="module")
def filled(tmp_path_factory):
    store = Store(str(tmp_path_factory.mktemp("demo") / "demo.db"))
    rows = demo.build(last_week=LAST)
    ingest.apply(store, rows, "made-up demonstration data")
    store.set("demo", "1")
    return App(store)


def test_an_empty_file_says_how_to_begin(empty):
    for path in ("/", "/units"):
        status, _, html = call(empty, "GET", path)
        assert status == 200 and "No reports yet" in html
    assert call(empty, "GET", "/settings")[0] == 200 and call(empty, "GET", "/how")[0] == 200 and call(empty, "GET", "/add")[0] == 200


def test_every_screen_opens_and_names_its_owner(filled):
    for path in ("/", "/units", "/add", "/settings", "/how", "/checks", "/?week=2026W40", "/units?week=2025W10"):
        status, headers, html = call(filled, "GET", path)
        assert status == 200, path
        assert "owned by the Africa Public Health Task Force" in html
        assert "Demonstration data" in html                      # made-up data always says so
        assert headers["Content-Type"].startswith("text/html") and "Content-Security-Policy" in headers


def test_this_week_puts_words_beside_the_figures(filled):
    _, _, html = call(filled, "GET", "/")
    assert "In plain words" in html and "What to do" in html and "What this cannot tell you" in html
    assert "Week 49, 2026" in html and 'class="card ' in html and "Units that sent no report" in html
    assert 'href="#signals"' in html and 'href="#silent"' in html and 'id="signals"' in html and 'id="silent"' in html
    assert "Demo Health Post 08" in html and "<svg" in html
    assert re.search(r'class="evidence \w+" title="An ordinary week would be this high about once in [\d,]+ weeks">(Moderate|Strong|Very strong) evidence', html)


def test_a_signal_can_be_opened_recorded_and_stays_recorded(filled):
    _, _, html = call(filled, "GET", "/")
    href = re.search(r'href="(/series\?[^"]+)"', html).group(1).replace("&amp;", "&")
    status, _, page = call(filled, "GET", href)
    assert status == 200 and "Record what you found" in page and "Before you call" in page
    assert "Show these figures as a table" in page and page.replace(THEME_BUTTON, "").count("<svg") == 1
    q = dict(p.split("=") for p in href.split("?")[1].split("&"))
    form = {"token": filled.token, "unit": q["unit"], "disease": q["disease"], "week": q["week"], "outcome": "checking", "note": "Called the unit. <b>Count is right.</b>"}
    status, headers, _ = call(filled, "POST", "/series/action", form)
    assert status == 303 and headers["Location"].startswith("/series?")
    _, _, page = call(filled, "GET", href)
    assert "Being checked" in page and "Called the unit." in page
    assert "<b>Count is right.</b>" not in page and "&lt;b&gt;" in page   # what is typed is shown as text, never run


def test_the_way_around_is_on_every_screen(filled):
    _, _, html = call(filled, "GET", "/")
    for label in ("This week", "All units", "Add reports", "How it works", "Settings"):
        assert f">{label}</a>" in html
    assert 'aria-current="page">This week' in html
    for path in ("/", "/units", "/series?unit=1&disease=1"):                   # the same week picker wherever a week is shown
        page = call(filled, "GET", path)[2]
        assert 'name="week"' in page and "Previous week" in page and "Go to week" in page
    older = call(filled, "GET", "/units?week=2026W30")[2]
    assert "Newest week" in older and re.search(r'<option value="2026W30" data-href="[^"]+" selected>', older)
    assert 'id="find"' in older and "data-needs" in older


def test_signals_can_be_worked_through_one_after_another(tmp_path):
    store = Store(str(tmp_path / "q.db"))
    ingest.apply(store, demo.build(last_week=LAST))
    filled = App(store)
    _, _, html = call(filled, "GET", "/")
    hrefs = [h.replace("&amp;", "&") for h in re.findall(r'<h3><a href="(/series\?[^"]+)"', html)]
    assert len(hrefs) >= 2
    seen = set()
    href = hrefs[0]
    for _ in range(len(hrefs)):
        page = call(filled, "GET", href)[2]
        assert f"of {len(hrefs)} this week" in page and "All signals" in page
        seen.add(href)
        q = dict(p.split("=") for p in href.split("?")[1].split("&"))
        form = {"token": filled.token, "unit": q["unit"], "disease": q["disease"], "week": q["week"], "outcome": "not_real", "note": ""}
        status, headers, _ = call(filled, "POST", "/series/action", form)
        after = call(filled, "GET", headers["Location"])[2]
        assert "Saved." in after
        nxt = re.search(r'href="(/series\?[^"]+)">Next new signal', after)
        if not nxt:
            assert "Every signal this week has been looked at" in after
            break
        href = nxt.group(1).replace("&amp;", "&")
        assert href not in seen
    assert seen == set(hrefs)
    assert f"{len(hrefs)} of {len(hrefs)} looked at" in call(filled, "GET", "/")[2]


def test_a_series_page_links_sideways(filled):
    _, _, html = call(filled, "GET", "/")
    href = re.search(r'href="(/series\?[^"]+)"', html).group(1).replace("&amp;", "&")
    page = call(filled, "GET", href)[2]
    assert "Other diseases at " in page and " in other units this week" in page and "You are here" in page


def test_forms_without_the_page_token_are_refused(filled):
    status, _, _ = call(filled, "POST", "/series/action", {"unit": "1", "disease": "1", "week": "2026W49", "outcome": "real"})
    assert status == 403
    status, _, _ = call(filled, "POST", "/settings", {"token": "guess", "blanks": "0"})
    assert status == 403 and filled.store.blanks_are_zero


def test_requests_for_another_address_are_refused(filled):
    assert call(filled, "GET", "/", host="evil.example")[0] == 400
    assert call(filled, "GET", "/", host="127.0.0.1:8765")[0] == 200


def test_bad_addresses_give_a_plain_answer_not_a_crash(filled):
    assert call(filled, "GET", "/nothing-here")[0] == 404
    assert call(filled, "GET", "/series?unit=999&disease=1")[0] == 400
    assert call(filled, "GET", "/series?unit=abc&disease=1")[0] == 400
    assert call(filled, "GET", "/?week=nonsense")[0] == 400
    assert call(filled, "GET", "/static/../store.py")[0] == 404
    status, headers, css = call(filled, "GET", "/static/style.css")
    assert status == 200 and headers["Content-Type"].startswith("text/css") and "--series" in css


def test_a_file_is_checked_first_and_saved_only_when_told(empty):
    csv = b"unit,disease,week,cases\nChanda Clinic,Malaria,2026W40,41\nChanda Clinic,Malaria,2026W41,many\nChanda Clinic,Measles,2026W41,\n"
    status, _, html = call(empty, "POST", "/add", {"token": empty.token}, upload=("reports.csv", csv))
    assert status == 200 and "Check before saving" in html and "Nothing has been saved yet" in html
    assert "is not a number" in html and not empty.store.has_data()
    batch = re.search(r'name="batch" value="(\d+)"', html).group(1)
    status, headers, _ = call(empty, "POST", "/add/apply", {"token": empty.token, "batch": batch})
    assert status == 303 and empty.store.has_data()
    assert "Saved." in call(empty, "GET", headers["Location"])[2]
    assert call(empty, "POST", "/add/apply", {"token": empty.token, "batch": batch})[0] == 400   # cannot be saved twice


def test_a_checked_file_can_be_discarded(empty):
    csv = b"unit,disease,week,cases\nA,Malaria,2026W40,41\n"
    _, _, html = call(empty, "POST", "/add", {"token": empty.token}, upload=("r.csv", csv))
    batch = re.search(r'name="batch" value="(\d+)"', html).group(1)
    assert call(empty, "POST", "/add/discard", {"token": empty.token, "batch": batch})[0] == 303
    assert not empty.store.has_data()
    assert call(empty, "POST", "/add/apply", {"token": empty.token, "batch": batch})[0] == 400


def test_a_file_that_is_not_a_table_is_refused_plainly(empty):
    status, _, html = call(empty, "POST", "/add", {"token": empty.token}, upload=("x.csv", b"hello\nworld\n"))
    assert status == 200 and "was not accepted" in html and not empty.store.has_data()
    assert call(empty, "POST", "/add", {"token": empty.token})[0] == 400


def test_names_in_a_file_cannot_inject_markup(empty):
    csv = b'unit,disease,week,cases\n"<script>alert(1)</script>",Malaria,2026W40,41\n'
    _, _, html = call(empty, "POST", "/add", {"token": empty.token}, upload=("r.csv", csv))
    batch = re.search(r'name="batch" value="(\d+)"', html).group(1)
    call(empty, "POST", "/add/apply", {"token": empty.token, "batch": batch})
    assert "<script>alert(1)</script>" not in html
    for path, shows_name in (("/", False), ("/units", True), ("/series?unit=1&disease=1", True), ("/signals.csv", False)):
        page = call(empty, "GET", path)[2]
        assert "<script>alert(1)</script>" not in page
        assert ("&lt;script&gt;" in page) == shows_name


def test_settings_change_how_a_disease_is_judged(tmp_path):
    store = Store(str(tmp_path / "s.db"))
    ingest.apply(store, [("A", "Rabies", LAST - t, 0 if t else 1) for t in range(120)])
    app = App(store)
    did = store.disease_id("Rabies")
    assert "Signals still to settle</span><span class=\"value\">0<" in call(app, "GET", "/")[2]
    status, _, _ = call(app, "POST", "/settings", {"token": app.token, f"rule_{did}": "1", "blanks": "1"})
    assert status == 303 and store.disease(did)["any_case"] == 1
    assert "Signals still to settle</span><span class=\"value\">1<" in call(app, "GET", "/")[2]


def test_the_signal_list_downloads_as_a_spreadsheet(filled):
    status, headers, text = call(filled, "GET", "/signals.csv")
    assert status == 200 and headers["Content-Type"].startswith("text/csv") and "2026W49" in headers["Content-Disposition"]
    lines = text.lstrip("﻿").strip().splitlines()
    assert lines[0] == "week,unit,disease,cases,usual,rare_above,rule,state,reason" and len(lines) >= 2


def test_how_it_works_shows_the_test_record_and_the_limits(filled):
    _, _, html = call(filled, "GET", "/how")
    assert "The test record" in html and "simulated reports, not real ones" in html
    assert "What it cannot tell you" in html and "not a declared outbreak" in html


def test_a_signal_page_says_which_rule_raised_it_and_how_strong_the_evidence_is(filled):
    _, _, html = call(filled, "GET", "/")
    href = re.search(r'href="(/series\?[^"]+)"', html).group(1).replace("&amp;", "&")
    page = call(filled, "GET", href)[2]
    assert re.search(r"Raised (by the (single-week|two-weeks-running) rule|because any case)", page)


def test_a_report_after_missed_weeks_is_marked_on_the_chart(filled):
    # Find a series whose last two years include a report straight after a missed week.
    for uid in range(1, 25):
        for did in range(1, 7):
            page = call(filled, "GET", f"/series?unit={uid}&disease={did}&week=2026W49")[2]
            if 'class="usual held"' in page:
                assert "judged against those weeks together" in page and "weeks)</span>" in page
                return
    pytest.fail("no catch-up report found in the demonstration")


def test_pages_open_in_light_and_offer_a_dark_switch(tmp_path):
    """Every page opens in the light theme; dark is applied only when the reader has chosen it."""
    from episphere.theme import HEAD
    assert "'light'" in HEAD and "episphere-theme" in HEAD and "prefers-color-scheme" not in HEAD
    css = (Path(__file__).resolve().parent.parent / "episphere" / "static" / "style.css").read_text()
    assert "prefers-color-scheme" not in css and ":root[data-theme='dark']" in css
