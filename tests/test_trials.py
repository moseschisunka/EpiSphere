"""The statistics behind the trial verdicts (research/trials.py), checked against known answers."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).parent.parent / "research"))
import trials as T  # noqa: E402


def test_mcnemar_matches_the_exact_binomial():
    # 10 discordant pairs split 9 to 1: two-sided exact p = 2 * P(X <= 1), X ~ Bin(10, 0.5) = 2 * 11 / 1024
    assert T.mcnemar(9, 1) == pytest.approx(22 / 1024)
    assert T.mcnemar(1, 9) == pytest.approx(22 / 1024)
    assert T.mcnemar(5, 5) == 1.0 and T.mcnemar(0, 0) == 1.0


def test_holm_matches_a_worked_example():
    # Holm (1979): sorted p 0.01, 0.02, 0.03, 0.04 with m = 4 -> 0.04, 0.06, 0.06, 0.06
    assert T.holm([0.03, 0.01, 0.04, 0.02]) == pytest.approx([0.06, 0.04, 0.06, 0.06])
    assert T.holm([0.9, 0.5]) == pytest.approx([1.0, 1.0])


def test_verdicts_follow_the_protocol():
    assert T.verdict(0.05, 0.02, 0.08, 0.001, 1.0) == "Better"
    assert T.verdict(0.05, 0.02, 0.08, 0.001, 0.7) == "As good"           # ahead in too few replications to be Better
    assert T.verdict(0.05, -0.04, 0.14, 0.2, 0.9) == "Inconclusive"       # not significant, and the CI reaches below -3 points
    assert T.verdict(-0.01, -0.025, 0.005, 0.3, 0.4) == "As good"         # within the non-inferiority margin
    assert T.verdict(-0.06, -0.09, -0.03, 0.001, 0.0) == "Worse"
    assert T.meets("As good", "As good or Better") and not T.meets("Inconclusive", "Better")
    assert T.meets("Better", "As good") and not T.meets("As good", "Better")       # Better is also non-inferior


def test_every_trial_names_methods_that_exist():
    for trial in T.TRIALS:
        for name in [trial["ours"], *trial["against"]]:
            assert name in T.METHODS, name
        assert trial["reps"] - 1 in T.T_975


SAVED = Path(__file__).parent.parent / "research" / "results" / "trials.json"


@pytest.mark.skipif(not SAVED.exists(), reason="no saved trial results")
def test_saved_results_match_their_checksums():
    import json
    assert T.verify(json.loads(SAVED.read_text()))


@pytest.mark.skipif(not SAVED.exists(), reason="no saved trial results")
def test_report_states_holm_by_family_and_every_trial():
    import json
    saved = json.loads(SAVED.read_text())
    text = T.report(saved["results"], saved["provenance"])
    assert "within its family" in text and "over all" not in text
    for trial in {r["trial"] for r in saved["results"]}:
        assert f"### {trial}." in text


def test_verify_catches_a_changed_result():
    rows = [{"trial": "T1", "verdict": "Better", "hypothesis": "Better", "as_hoped": True, "difference": 0.1}]
    import hashlib
    import json
    prov = {"sha256": hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()}
    assert T.verify({"results": rows, "provenance": prov})
    rows[0]["difference"] = 0.2
    assert not T.verify({"results": rows, "provenance": prov})
