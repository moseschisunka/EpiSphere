"""Weeks. Surveillance weeks run Monday to Sunday and are numbered the ISO way."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

_EPOCH = date(1970, 1, 5)  # a Monday
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def index(day: date) -> int:
    """A whole number for the week that contains `day`; consecutive weeks differ by one."""
    return (day - _EPOCH).days // 7


def monday(i: int) -> date:
    return _EPOCH + timedelta(weeks=i)


def parse(text: str) -> int:
    """Read a week written as 2026W49, 2026-W49, W49 2026 or a date such as 2026-12-07."""
    t = str(text).strip()
    m = re.fullmatch(r"(\d{4})\s*-?\s*[Ww]\s*(\d{1,2})", t)
    if m:
        year, week = int(m.group(1)), int(m.group(2))
    else:
        m = re.fullmatch(r"[Ww](?:eek)?\s*(\d{1,2})\s*[,/ -]\s*(\d{4})", t)
        if m:
            year, week = int(m.group(2)), int(m.group(1))
        else:
            m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
            if not m:
                raise ValueError(f'"{t}" is not a week. Write it as 2026W49 or as a date like 2026-12-07.')
            try:
                return index(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
            except ValueError:
                raise ValueError(f'"{t}" is not a real date.') from None
    try:
        return index(date.fromisocalendar(year, week, 1))
    except ValueError:
        raise ValueError(f'"{t}": {year} has no week {week}.') from None


def code(i: int) -> str:
    year, week, _ = monday(i).isocalendar()
    return f"{year}W{week:02d}"


def label(i: int) -> str:
    year, week, _ = monday(i).isocalendar()
    return f"Week {week}, {year}"


def span(i: int) -> str:
    start, end = monday(i), monday(i) + timedelta(days=6)
    if start.year != end.year:
        return f"{start.day} {_MONTHS[start.month - 1]} {start.year} to {end.day} {_MONTHS[end.month - 1]} {end.year}"
    if start.month != end.month:
        return f"{start.day} {_MONTHS[start.month - 1]} to {end.day} {_MONTHS[end.month - 1]} {end.year}"
    return f"{start.day} to {end.day} {_MONTHS[end.month - 1]} {end.year}"


def month_label(i: int) -> str:
    d = monday(i)
    return f"{_MONTHS[d.month - 1]} {d.year}"


def last_complete(today: Optional[date] = None) -> int:
    """The newest week that has fully ended."""
    return index(today or date.today()) - 1
