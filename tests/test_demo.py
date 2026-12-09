"""The demonstration must always be marked as made up, and must never touch real reports."""
import pytest

from episphere import demo, ingest, review
from episphere.__main__ import main
from episphere.store import Store


def test_the_demonstration_is_marked_and_shows_every_kind_of_finding(tmp_path):
    store = Store(str(tmp_path / "demo.db"))
    demo.fill(store)
    assert store.get("demo") == "1"
    assert all(u["name"].startswith("Demo ") for u in store.units())
    s = review.summary(store, store.week_range()[1])
    rules = {x["rule"] for x in s.signals}
    assert {"single week", "any case"} <= rules and len(s.silent) == 2
    assert any(x["state"] == "checking" for x in s.signals)


def test_the_demonstration_is_the_same_every_time():
    assert demo.build(last_week=2900) == demo.build(last_week=2900)


def test_the_demonstration_refuses_a_file_with_real_reports(tmp_path, capsys):
    path = tmp_path / "real.db"
    store = Store(str(path))
    ingest.apply(store, [("A", "Malaria", 2900, 5)])
    with pytest.raises(ValueError):
        demo.fill(store)
    assert main(["demo", "--db", str(path), "--no-serve"]) == 2
    assert Store(str(path)).get("demo") is None and len(Store(str(path)).units()) == 1


def test_the_command_line_imports_and_reviews(tmp_path, capsys):
    db, csv = str(tmp_path / "d.db"), tmp_path / "r.csv"
    csv.write_text("unit,disease,week,cases\n" + "".join(f"A,Malaria,{d},{20 + i % 3}\n" for i, d in enumerate(
        __import__("episphere").weeks.code(2700 + t) for t in range(150))) + "A,Malaria,bad,1\n")
    assert main(["import", str(csv), "--db", db, "--check"]) == 0 and not Store(db).has_data()
    assert main(["import", str(csv), "--db", db]) == 0 and Store(db).has_data()
    assert main(["review", "--db", db]) == 0
    out = capsys.readouterr().out
    assert "1 refused" in out and "0 signals" in out and "not a declared outbreak" in out
    assert main(["review", "--db", str(tmp_path / "none.db")]) == 2
