"""The copy that runs inside a web browser: the same program, asked without a network."""
from episphere.inbrowser import Session


def boundary_form(fields, file=None):
    mark, parts = "----x", []
    for name, value in fields.items():
        parts.append(f'--{mark}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n')
    if file:
        parts.append(f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="{file[0]}"\r\nContent-Type: text/csv\r\n\r\n{file[1]}\r\n')
    return ("".join(parts) + f"--{mark}--\r\n").encode(), f"multipart/form-data; boundary={mark}"


def test_it_starts_empty_and_says_where_the_reports_are_kept(tmp_path):
    s = Session(str(tmp_path / "r.db"))
    status, _, kind, _, body = s.request("GET", "/")
    html = body.decode()
    assert status == 200 and kind.startswith("text/html")
    assert "No reports yet" in html and "Your reports stay on this computer." in html and "Nothing you add is sent" in html
    assert "python -m episphere demo" not in html and 'href="../demo/"' in html      # no command line in a browser
    assert 'href="../#tell-us"' in html and "Add weekly reports" in html and 'href="/example.csv"' in html
    assert 'data-own="save"' not in html and 'data-own="forget"' not in html            # nothing to save or remove yet


def test_a_file_can_be_added_and_the_week_read(tmp_path):
    s = Session(str(tmp_path / "r.db"))
    status, _, kind, name, example = s.request("GET", "/example.csv")
    assert status == 200 and kind.startswith("text/csv") and name == "episphere-example.csv"
    text = example.decode("utf-8-sig")
    assert text.splitlines()[0] == "unit,disease,week,cases" and len(text.splitlines()) > 10000
    assert s.changed() is False                                                       # nothing saved yet

    token = s.app.token
    body, kind = boundary_form({"token": token}, ("mine.csv", text))
    status, _, _, _, page = s.request("POST", "/add", body, kind)
    assert status == 200 and "Check before saving" in page.decode()
    batch = page.decode().split('name="batch" value="')[1].split('"')[0]
    body, kind = boundary_form({"token": token, "batch": batch})
    status, where, _, _, _ = s.request("POST", "/add/apply", body, kind)
    assert status == 303 and where.startswith("/add?done=")
    assert s.changed() is True and s.changed() is False                               # the browser is told once to write its copy

    status, _, _, _, page = s.request("GET", "/")
    html = page.decode()
    assert status == 200 and 'id="signals"' in html and "<select" in html and "<form class=\"jump\"" not in html
    assert "Demonstration data." not in html                                          # their own reports are never labelled as made up
    assert 'data-own="save"' in html and 'data-own="forget"' in html                  # now there is something to save or remove


def test_a_form_without_the_token_is_refused(tmp_path):
    s = Session(str(tmp_path / "r.db"))
    body, kind = boundary_form({"token": "wrong"}, ("mine.csv", "unit,disease,week,cases\nA,Malaria,2026W48,3\n"))
    assert s.request("POST", "/add", body, kind)[0] == 403
