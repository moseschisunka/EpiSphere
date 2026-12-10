"""The evidence documents shown as web pages."""
import re

from episphere import docs


def md(text, link=lambda u: u):
    return docs.blocks(text.splitlines(), link)


def test_the_markdown_the_documents_use():
    out = md("## 7.1 What the *trials* found\n\nA **bold** claim, `code*not*em` and a [link](x.md#a).\n")
    assert '<h2 id="71-what-the-trials-found">' in out and "<em>trials</em>" in out
    assert "<strong>bold</strong>" in out and "<code>code*not*em</code>" in out and '<a href="x.md#a">link</a>' in out
    table = md("| a | b |\n|---|--:|\n| 1 | 2 |\n")
    assert "<table>" in table and '<th scope="col">a</th>' in table and '<td class="num">2</td>' in table
    lists = md("1. one\n   still one\n2. two\n   - inner\n     still inner\n3. three\n")
    assert lists.count("<li>") == 4 and "one still one" in lists and "<ul><li>inner still inner</li></ul>" in lists


def test_only_the_tags_the_equations_need_pass_through():
    out = md("y<sub>t</sub> &lt; m <script>alert(1)</script> <https://doi.org/10.1/x>\n")
    assert "y<sub>t</sub>" in out and "&lt; m" in out and "<script>" not in out and "&lt;script&gt;" in out
    assert '<a href="https://doi.org/10.1/x">' in out


def test_indented_lines_are_shown_as_equations():
    assert '<p class="eq">' in md("Text:\n\n  R = { i : i reported }\n\nMore.\n")


def test_headings_never_skip_a_level():
    out = md("### First\n\n## Second\n")
    assert '<h2 id="first">' in out and '<h2 id="second">' in out


def test_links_open_pages_and_never_code():
    link = docs.linker("research/PARTNER_TRIAL.md", "evidence/partner-trial/index.html")
    assert link("../METHODS.md#5-assumptions") == "../../evidence/methods/#5-assumptions"
    assert link("TRIALS.md") == "../../evidence/trial-protocol/"
    assert link("partner.py") is None and link("https://doi.org/x") == "https://doi.org/x" and link("#3-design") == "#3-design"
    assert docs.inline("[`partner.py`](partner.py)", link) == "<code>partner.py</code>"            # shown as text, not a link
    assert docs.inline("[TRIALS.md](TRIALS.md)", link) == '<a href="../../evidence/trial-protocol/">Trial protocol</a>'


def test_every_document_becomes_a_clean_page():
    pages = docs.pages()
    assert set(pages) == {"evidence/index.html"} | {f"evidence/{s}/index.html" for s, *_ in docs.DOCS}
    for name, body in pages.items():
        text = body.decode("utf-8")
        visible = re.sub(r"<code>.*?</code>|<[^>]+>", "", text)
        assert "**" not in visible and "](" not in visible and not re.search(r"^\s*\|", visible, re.M), name   # no Markdown left over
        assert "On trial" in text, name
        github = set(re.findall(r'href="(https://github\.com[^"]*)"', text))
        assert github <= {docs.SOURCE, docs.SOURCE + "#readme"}, (name, github)                           # GitHub only to download


def test_results_show_every_verdict_and_count_the_ones_not_as_hoped():
    table = ("### T9. A trial\n\n| Condition | Comparator | Difference, points (95% CI) | Hypothesis | Verdict |\n|---|---|---|---|---|\n"
             "| a | X | +3.0 (+1.0 to +5.0) | Better | **Better** |\n| b | Y | -2.0 (-4.0 to -0.5) | As good | **Worse** (not as hoped) |\n")
    ids: dict = {}
    out = docs.blocks(table.splitlines(), lambda u: u, [], ids)
    assert 'class="forest"' in out and 'id="t9-a-trial-2"' in out and "Not as hoped" in out
    assert "<table>" in out and "<details" in out                            # every figure is still there, as a table
    (_, _, rows), = ids["\0groups"]
    assert [(r["word"], r["hoped"]) for r in rows] == [("Better", True), ("Worse", False)]
    total, hoped = docs.results_summary()
    assert total >= hoped and total - hoped >= 0


def test_a_document_list_of_contents_is_left_to_the_page():
    lines = "Intro.\n\nContents\n\n1. [One](#1-one)\n2. [Two](#2-two)\n\n## 1. One\n".splitlines()
    assert docs._drop_contents(lines) == ["Intro.", "", "", "## 1. One"]
    kept = "Contents of the box: [a link](#x) and words.\n".splitlines()
    assert docs._drop_contents(kept) == kept
