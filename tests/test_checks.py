"""The model checks: each statistical test gives the right answer on data whose truth we know."""
import random
from math import exp

from episphere import checks
from episphere.detect import Settings
from episphere.store import Store
from episphere.web import App, ask


def test_chi_square_tail_matches_known_values():
    assert abs(checks.chi2_sf(16.919, 9) - 0.05) < 1e-3          # table value
    assert abs(checks.chi2_sf(21.666, 9) - 0.01) < 1e-3
    assert abs(checks.chi2_sf(2.0, 2) - exp(-1.0)) < 1e-9          # exact for two degrees of freedom


def test_binomial_tail_matches_a_direct_sum():
    from math import comb
    n, k, p = 50, 4, 0.03
    direct = sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))
    assert abs(checks.binom_sf(k, n, p) - direct) < 1e-9


def fill(store: Store, series=12, years=4, catch_up=False, seed=1):
    """Poisson counts with a season and missing weeks; with catch_up, the next report carries the missed week's cases."""
    from math import cos, pi
    rng = random.Random(seed)

    def poisson(m):
        L, k, p = exp(-m), 0, 1.0
        while True:
            p *= rng.random()
            if p <= L:
                return k
            k += 1
    from episphere import weeks
    start = weeks.parse("2022W01")
    rows = []
    for u in range(series):
        carry = 0
        for i in range(years * 52):
            y = poisson(10 * (1 + 0.5 * cos(2 * pi * i / 52)))
            if rng.random() < 0.08:
                carry += y if catch_up else 0
                continue
            rows.append((f"Unit {u}", "Malaria", start + i, y + carry))
            carry = 0
    from episphere import ingest
    ingest.apply(store, rows, "test")
    return store


def verdicts(store):
    week = store.week_range()[1]
    return {c.key: c for c in checks.run(store, week).checks}


def test_the_checks_pass_when_the_setting_matches_the_data(tmp_path):
    carried = verdicts(fill(Store(str(tmp_path / "a.db")), catch_up=True))     # missed weeks' cases come with the next report; the rule is on
    for key in ("calibration", "exceedances", "late"):
        assert carried[key].verdict == checks.HOLDS, carried[key].result
    plain = fill(Store(str(tmp_path / "b.db")))                                # the cases of missed weeks are lost
    plain.set("catch_up", "0")
    assert plain.settings == Settings(catch_up=False)
    found = verdicts(plain)
    for key in ("calibration", "exceedances", "late"):
        assert found[key].verdict == checks.HOLDS, found[key].result


def test_the_checks_catch_a_wrong_setting(tmp_path):
    found = verdicts(fill(Store(str(tmp_path / "c.db"))))                      # cases are lost, but the rule is on
    assert found["late"].verdict == checks.AGAINST
    assert "switching this rule off" in found["late"].advice
    assert found["calibration"].verdict == checks.AGAINST                      # reports after a gap look too low
    wrong = fill(Store(str(tmp_path / "d.db")), catch_up=True)                 # cases are carried, but the rule is off
    wrong.set("catch_up", "0")
    assert verdicts(wrong)["late"].verdict == checks.AGAINST


def test_the_screen_shows_every_check(tmp_path):
    store = fill(Store(str(tmp_path / "e.db")))
    status, _, body = ask(App(store), "GET", "/checks")
    text = body.decode()
    assert status == 200
    for c in checks.run(store, store.week_range()[1]).checks:
        assert c.verdict in text
    assert "Model checks" in text
