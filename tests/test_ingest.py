"""Reading a file: nothing is guessed, and nothing is saved by accident."""
from episphere import ingest, weeks
from episphere.store import Store

NOW = weeks.parse("2026W49")


def parse(text):
    return ingest.parse(text, this_week=NOW)


def test_a_plain_file_is_read():
    p = parse("unit,disease,week,cases\nChanda Clinic,Malaria,2026W48,41\nChanda Clinic,Measles,2026W48,0\n")
    assert p.problem is None and p.error_count == 0
    assert p.rows == [("Chanda Clinic", "Malaria", weeks.parse("2026W48"), 41), ("Chanda Clinic", "Measles", weeks.parse("2026W48"), 0)]


def test_other_column_names_orders_and_separators_are_understood():
    p = parse("Value;Period;Data element;Organisation unit\n7;2026-11-23;Malaria;Chanda Clinic\n")
    assert p.rows == [("Chanda Clinic", "Malaria", weeks.parse("2026W48"), 7)]
    p = parse("﻿facility\tdisease\tdate\tcount\nChanda Clinic\tMalaria\t2026W48\t7\n")
    assert len(p.rows) == 1


def test_a_missing_column_stops_the_whole_file_and_says_which():
    p = parse("unit,disease,cases\nA,Malaria,3\n")
    assert p.rows == [] and "week" in p.problem


def test_an_empty_file_and_a_file_of_headings_are_refused():
    assert parse("").problem and parse("   \n").problem
    assert parse("unit,disease,week,cases\n").problem


def test_a_blank_count_means_no_report_and_is_never_zero():
    p = parse("unit,disease,week,cases\nA,Malaria,2026W48,\nA,Malaria,2026W47,0\n")
    assert p.blanks == 1
    assert p.rows == [("A", "Malaria", weeks.parse("2026W47"), 0)]


def test_bad_rows_are_refused_with_a_reason_and_good_rows_are_kept():
    text = ("unit,disease,week,cases\n"
            "A,Malaria,2026W48,12\n"      # good
            ",Malaria,2026W48,3\n"        # no unit
            "A,,2026W48,3\n"              # no disease
            "A,Malaria,sometime,3\n"      # not a week
            "A,Malaria,2026W48,many\n"    # not a number
            "A,Measles,2026W48,2.5\n"     # not a whole number
            "A,Measles,2026W47,-1\n"      # below zero
            "A,Measles,2026W46,99999999\n"  # not believable
            "A,Measles,2027W10,1\n"       # in the future
            "A,Measles,1975W10,1\n")      # too long ago
    p = parse(text)
    assert len(p.rows) == 1 and p.error_count == 9
    assert [line for line, _ in p.errors] == list(range(3, 12))
    assert all(why for _, why in p.errors)


def test_a_count_written_with_a_decimal_point_but_whole_is_accepted():
    assert parse("unit,disease,week,cases\nA,Malaria,2026W48,12.0\n").rows[0][3] == 12


def test_the_same_row_twice_is_one_row():
    p = parse("unit,disease,week,cases\nA,Malaria,2026W48,5\na ,MALARIA,2026-W48,5\n")
    assert len(p.rows) == 1 and p.duplicates == 1 and p.error_count == 0


def test_two_different_counts_for_the_same_week_are_both_refused():
    p = parse("unit,disease,week,cases\nA,Malaria,2026W48,5\nA,Malaria,2026W48,9\nA,Malaria,2026W47,4\n")
    assert p.rows == [("A", "Malaria", weeks.parse("2026W47"), 4)]
    assert p.error_count == 1 and "twice" in p.errors[0][1]


def test_preview_changes_nothing_and_apply_saves(tmp_path):
    store = Store(str(tmp_path / "a.db"))
    p = parse("unit,disease,week,cases\nA,Malaria,2026W48,5\nA,Malaria,2026W47,4\n")
    seen = ingest.preview(store, p)
    assert seen["new"] == 2 and seen["new_units"] == ["A"] and not store.has_data() and store.units() == []
    done = ingest.apply(store, p.rows, "first.csv")
    assert done["new"] == 2 and store.has_data()


def test_adding_the_same_file_again_changes_nothing(tmp_path):
    store = Store(str(tmp_path / "a.db"))
    p = parse("unit,disease,week,cases\nA,Malaria,2026W48,5\n")
    ingest.apply(store, p.rows)
    again = ingest.preview(store, p)
    assert again["new"] == 0 and again["same"] == 1 and again["changed"] == 0


def test_a_correction_keeps_the_old_value_on_record(tmp_path):
    store = Store(str(tmp_path / "a.db"))
    ingest.apply(store, parse("unit,disease,week,cases\nA,Malaria,2026W48,5\n").rows)
    fixed = parse("unit,disease,week,cases\nA,Malaria,2026W48,50\n")
    assert ingest.preview(store, fixed)["changed"] == 1
    ingest.apply(store, fixed.rows)
    uid, did, week = store.unit_id("A"), store.disease_id("Malaria"), weeks.parse("2026W48")
    assert store.rows_for(uid, did) == {week: 50}
    change = store.changes_for(uid, did, week)
    assert len(change) == 1 and (change[0]["old_cases"], change[0]["new_cases"]) == (5, 50)


def test_a_file_that_fails_part_way_saves_nothing(tmp_path):
    store = Store(str(tmp_path / "a.db"))
    rows = [("A", "Malaria", weeks.parse("2026W48"), 5), ("A", "Malaria", weeks.parse("2026W47"), "not a number")]
    try:
        ingest.apply(store, rows)
    except ValueError:
        pass
    assert not store.has_data()


def test_names_that_differ_only_in_case_or_spacing_are_one_unit(tmp_path):
    store = Store(str(tmp_path / "a.db"))
    ingest.apply(store, parse("unit,disease,week,cases\nChanda Clinic,Malaria,2026W48,5\n  chanda   CLINIC ,malaria,2026W47,4\n").rows)
    assert len(store.units()) == 1 and len(store.diseases()) == 1
