"""The weekly review: what is flagged, what is silent, and what is never assumed."""
from episphere import ingest, review, weeks
from episphere.store import Store

LAST = weeks.parse("2026W49")


def make(tmp_path, series, name="a.db"):
    """series: {(unit, disease): [counts, oldest first, None = no report]} ending at LAST."""
    store = Store(str(tmp_path / name))
    rows = []
    for (unit, disease), counts in series.items():
        first = LAST - len(counts) + 1
        rows += [(unit, disease, first + t, c) for t, c in enumerate(counts) if c is not None]
    ingest.apply(store, rows)
    return store


def steady(value=20, n=300):
    return [value + (t * 7) % 5 - 2 for t in range(n)]


def test_a_rise_is_a_signal_and_an_ordinary_week_is_not(tmp_path):
    store = make(tmp_path, {("A", "Malaria"): steady() + [70], ("B", "Malaria"): steady() + [21]})
    s = review.summary(store, LAST)
    assert [(x["unit"], x["disease"]) for x in s.signals] == [("A", "Malaria")]
    assert s.assessed == 2 and s.within_usual == 1 and s.silent == []
    assert s.signals[0]["state"] == "new" and "70 cases" in s.signals[0]["reason"]


def test_a_unit_that_sends_nothing_is_silent_not_zero(tmp_path):
    store = make(tmp_path, {("A", "Malaria"): steady() + [20], ("B", "Malaria"): steady() + [None]})
    s = review.summary(store, LAST)
    assert [u.unit for u in s.silent] == ["B"] and s.silent[0].weeks_silent == 1 and s.silent[0].usual_rate == 1.0
    assert s.expected_units == 2 and s.reporting_units == 1 and s.completeness == 0.5
    b = store.assessment(store.unit_id("B"), store.disease_id("Malaria"), LAST)
    assert b["status"] == "no_report" and b["observed"] is None


def test_a_unit_silent_for_over_half_a_year_is_no_longer_expected(tmp_path):
    store = make(tmp_path, {("A", "Malaria"): steady() + [20], ("Closed", "Malaria"): steady(n=200) + [None] * 40})
    s = review.summary(store, LAST)
    assert s.expected_units == 1 and s.silent == []


def test_a_disease_left_out_of_a_report_is_zero_only_if_the_setting_says_so(tmp_path):
    # The unit reports malaria every week. It reported measles once, long ago, and has left it out since.
    measles = [1] + [None] * 299
    store = make(tmp_path, {("A", "Malaria"): steady(), ("A", "Measles"): measles})
    uid, did = store.unit_id("A"), store.disease_id("Measles")
    assert store.blanks_are_zero
    review.ensure(store, LAST)
    assert store.assessment(uid, did, LAST)["status"] == "expected" and store.assessment(uid, did, LAST)["observed"] == 0
    store.set("blanks_are_zero", "0")
    store.bump()
    review.ensure(store, LAST)
    assert store.assessment(uid, did, LAST)["status"] == "no_report"


def test_any_case_diseases_flag_one_case_and_are_recognised_by_name(tmp_path):
    store = make(tmp_path, {("A", "Malaria"): steady(), ("A", "Cholera"): [0] * 299 + [1]})
    assert store.disease(store.disease_id("Cholera"))["any_case"] == 1
    assert store.disease(store.disease_id("Malaria"))["any_case"] == 0
    s = review.summary(store, LAST)
    assert [(x["disease"], x["rule"]) for x in s.signals] == [("Cholera", "any case")]


def test_too_little_history_is_said_not_guessed(tmp_path):
    store = make(tmp_path, {("New", "Malaria"): [4, 6, 30]})
    s = review.summary(store, LAST)
    assert s.signals == [] and s.too_little_history == 1 and s.assessed == 0


def test_a_week_is_judged_only_on_what_was_known_then(tmp_path):
    counts = steady() + [70] + [20] * 10
    store = make(tmp_path, {("A", "Malaria"): counts})
    then = LAST - 10
    before = dict(store.assessment(store.unit_id("A"), store.disease_id("Malaria"), then) or {}) or None
    assert before is None
    s = review.summary(store, then)
    assert len(s.signals) == 1 and s.signals[0]["observed"] == 70
    # the same answer as if the later weeks had never arrived
    alone = make(tmp_path, {("A", "Malaria"): [None] * 0 + steady() + [70]}, "b.db")
    a = review.summary(alone, LAST).signals[0]
    assert (a["expected"], a["threshold"]) == (s.signals[0]["expected"], s.signals[0]["threshold"])


def test_answers_are_worked_out_again_when_data_changes(tmp_path):
    store = make(tmp_path, {("A", "Malaria"): steady() + [70]})
    assert len(review.summary(store, LAST).signals) == 1
    ingest.apply(store, [("A", "Malaria", LAST, 21)])            # the unit corrects a typing slip
    assert review.summary(store, LAST).signals == []


def test_what_was_recorded_stays_with_the_signal_and_orders_the_list(tmp_path):
    store = make(tmp_path, {("A", "Malaria"): steady() + [70], ("B", "Malaria"): steady() + [90]})
    a = store.unit_id("B"), store.disease_id("Malaria")
    store.add_action(a[0], a[1], LAST, "not_real", "Two weeks entered as one.")
    s = review.summary(store, LAST)
    assert [(x["unit"], x["state"]) for x in s.signals] == [("A", "new"), ("B", "not_real")]
    ingest.apply(store, [("C", "Malaria", LAST, 3)])              # unrelated new data must not lose the record
    assert review.summary(store, LAST).signals[1]["state"] == "not_real"


def test_history_gives_the_chart_its_points(tmp_path):
    store = make(tmp_path, {("A", "Malaria"): steady() + [None, 70]})
    pts = review.history(store, store.unit_id("A"), store.disease_id("Malaria"), LAST)
    assert len(pts) == 104 and pts[-1]["week"] == LAST
    assert pts[-1]["status"] == "signal" and pts[-1]["cases"] == 70 and pts[-1]["line"] < 70
    assert pts[-2]["cases"] is None and pts[-2]["status"] == "no_report"
