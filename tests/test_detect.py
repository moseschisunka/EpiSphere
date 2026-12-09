"""What the core must always get right."""
import sys
from math import cos, pi
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from episphere import Settings, assess, scan  # noqa: E402
from episphere.detect import _upper  # noqa: E402
from episphere.simulate import HISTORY_WEEKS, SCENARIOS, make_series  # noqa: E402


def steady(value=20, weeks=300):
    # A unit that reports about the same number every week, with a little variation.
    return [value + (t * 7) % 5 - 2 for t in range(weeks)]


def test_an_ordinary_week_is_not_flagged():
    assert assess(steady()).status == "expected"


def test_a_clear_rise_is_flagged_and_explained():
    result = assess(steady() + [60])
    assert result.status == "signal"
    assert result.rule == "single week"
    assert "60 cases reported" in result.reason
    assert result.threshold < 60


def test_a_missing_report_is_not_zero_cases():
    result = assess(steady() + [None])
    assert result.status == "no_report"
    assert "not the same as zero" in result.reason
    assert "usually reports" in result.reason


def test_missing_weeks_do_not_lower_what_is_usual():
    counts = steady()
    gaps = [None if t % 4 == 0 else c for t, c in enumerate(counts)]
    full, with_gaps = assess(counts + [22]), assess(gaps + [22])
    assert with_gaps.status == "expected"
    assert abs(with_gaps.expected - full.expected) < 1.5
    # Reading the same gaps as zero cases drags the usual level down and, because the
    # counts then seem to swing wildly, pushes the line up so real rises are missed.
    as_zero = assess([0 if c is None else c for c in gaps] + [22])
    assert as_zero.expected < full.expected - 2
    assert as_zero.threshold > full.threshold + 5


def test_too_few_cases_never_raise_a_signal():
    quiet = [0] * 300
    assert assess(quiet + [2]).status == "expected"
    assert assess(quiet + [3]).status == "signal"


def test_any_case_diseases_signal_on_one_case():
    assert assess([0] * 10 + [1], any_case=True).status == "signal"
    assert assess([0] * 10 + [0], any_case=True).status == "expected"


def test_too_little_history_is_said_plainly():
    assert assess([4, 5, 6]).status == "too_little_history"


def test_a_short_history_falls_back_to_recent_weeks():
    result = assess([10, 11, 9, 10, 12, 10, 11, 9, 10, 11, 40])
    assert result.status == "signal"
    assert result.basis == "recent weeks"


def test_the_usual_seasonal_peak_is_not_an_outbreak():
    # Cases triple every rainy season. The peak is high, but it is what always happens.
    counts = [round(40 * (1 + 0.8 * cos(2 * pi * t / 52))) + (t * 3) % 4 for t in range(6 * 52 + 1)]
    peak = assess(counts)  # week 312 is the top of the season
    assert peak.basis == "season"
    assert peak.status == "expected"
    # The same count in the dry season, half a year earlier, is far above usual.
    dry = counts[: 6 * 52 - 26] + [counts[-1]]
    assert assess(dry).status == "signal"


def test_an_old_outbreak_does_not_raise_the_bar():
    counts = steady(weeks=312)
    with_old_outbreak = list(counts)
    for t in range(312 - 52 - 2, 312 - 52 + 3):  # same weeks, one year earlier
        with_old_outbreak[t] = 150
    clean, dirty = assess(counts + [45]), assess(with_old_outbreak + [45])
    assert clean.status == dirty.status == "signal"
    assert dirty.threshold <= clean.threshold + 8


def test_two_high_weeks_running_are_flagged_when_one_is_not():
    counts = steady()
    one = assess(counts + [27])
    two = assess(counts + [27, 27])
    assert one.status == "expected"
    assert two.status == "signal" and two.rule == "two weeks running"


def test_threshold_matches_known_values():
    assert _upper(5.0, 5.0, 0.01) == 11     # Poisson, mean 5: 99% of weeks are 11 or fewer
    assert _upper(5.0, 10.0, 0.01) > 11     # more spread, higher line
    assert 245 <= _upper(200.0, 400.0, 0.01) <= 248


def test_scan_only_uses_earlier_weeks():
    counts = steady() + [60, 21, 20]
    results = scan(counts, start=300)
    assert [r.status for r in results] == ["signal", "expected", "expected"]
    assert results[0] == assess(counts[:301])


def test_false_flags_stay_rare_on_simulated_units():
    flags = weeks = 0
    for scenario in SCENARIOS:
        for unit in range(15):
            series = make_series(scenario, seed=90000 + unit)
            busy = {t for first, last, _ in series.outbreaks for t in range(first, last + 3)}
            for t in range(HISTORY_WEEKS, len(series.counts)):
                if t not in busy:
                    weeks += 1
                    flags += assess(series.counts, t).status == "signal"
    assert 52 * flags / weeks < 1.5  # fewer than one and a half false flags per unit per year


def test_settings_change_the_answer():
    counts = steady() + [29]
    assert assess(counts, settings=Settings(alpha=0.2)).status == "signal"
    assert assess(counts, settings=Settings(alpha=0.0001, sustained_alpha=0.0001)).status == "expected"


def test_the_chart_learns_how_many_weeks_a_catch_up_report_is_judged_against():
    from episphere.detect import _limits
    counts = [20, 22, 19, 25, 21, 23, 20, 22, 24, 21, None, 40]
    assert _limits(counts, 9, Settings())[4] == 1
    assert _limits(counts, 11, Settings())[4] == 2
    assert _limits(counts, 11, Settings(catch_up=False))[4] == 1
