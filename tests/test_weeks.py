"""Weeks must mean the same thing however they are written."""
from datetime import date

import pytest

from episphere import weeks


def test_every_way_of_writing_a_week_gives_the_same_week():
    forms = ["2026W49", "2026-W49", "2026 W49", "W49 2026", "week 49, 2026", "2026-11-30", "2026-12-06"]
    assert len({weeks.parse(f) for f in forms}) == 1


def test_weeks_run_monday_to_sunday():
    w = weeks.parse("2026W49")
    assert weeks.monday(w) == date(2026, 11, 30)
    assert weeks.index(date(2026, 12, 6)) == w and weeks.index(date(2026, 12, 7)) == w + 1
    assert weeks.span(w) == "30 Nov to 6 Dec 2026"


def test_the_year_boundary_follows_the_iso_calendar():
    w = weeks.parse("2020W53")          # 2020 had 53 weeks
    assert weeks.code(w) == "2020W53" and weeks.code(w + 1) == "2021W01"
    assert weeks.label(weeks.index(date(2021, 1, 3))) == "Week 53, 2020"


def test_codes_survive_a_round_trip():
    for w in range(weeks.parse("2015W01"), weeks.parse("2027W01")):
        assert weeks.parse(weeks.code(w)) == w


@pytest.mark.parametrize("bad", ["", "2026", "2026W54", "2026W00", "2026-13-01", "2026-02-30", "last week", "49"])
def test_what_is_not_a_week_is_refused(bad):
    with pytest.raises(ValueError):
        weeks.parse(bad)


def test_the_last_complete_week_is_never_the_one_still_running():
    assert weeks.last_complete(date(2026, 12, 9)) == weeks.parse("2026W49")
    assert weeks.last_complete(date(2026, 12, 7)) == weeks.parse("2026W49")
    assert weeks.last_complete(date(2026, 12, 6)) == weeks.parse("2026W48")
