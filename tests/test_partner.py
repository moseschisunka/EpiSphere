"""The partner trial analysis (research/partner.py): its statistics, its inputs, and a full rehearsal on simulated reports."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("numpy")
pytest.importorskip("scipy")
sys.path.insert(0, str(Path(__file__).parent.parent / "research"))
import partner as P  # noqa: E402


def test_outbreaks_needed_matches_connors_formula():
    # Connor (1987): p10 = 0.25, p01 = 0.05, two-sided 5%, power 80%: about 57 pairs
    assert P.outbreaks_needed(0.25, 0.05) == 57
    assert P.outbreaks_needed(0.20, 0.05) == 85          # the protocol's planning assumption


def test_verdicts_follow_the_protocol():
    assert P.verdict({"difference": 0.15, "ci": [0.05, 0.25], "p_holm": 0.01}) == "Better"
    assert P.verdict({"difference": 0.15, "ci": [-0.01, 0.25], "p_holm": 0.01}) == "As good"     # interval reaches below zero
    assert P.verdict({"difference": 0.0, "ci": [-0.12, 0.10], "p_holm": 1.0}) == "Inconclusive"  # reaches below the 10-point margin
    assert P.verdict({"difference": -0.2, "ci": [-0.3, -0.1], "p_holm": 0.001}) == "Worse"
    assert P.verdict({"difference": None, "ci": None, "p_holm": 1.0}) == "Not enough outbreaks"


def test_the_reference_standard_is_read_and_checked():
    rows = P.read_outbreaks("unit,disease,first_week,last_week,recognised_week,source\nA,Malaria,2025W10,2025W14,,register\n")
    assert rows[0]["unit"] == "A" and rows[0]["recognised"] is None and rows[0]["last"] - rows[0]["first"] == 4
    with pytest.raises(SystemExit):
        P.read_outbreaks("unit,disease,first_week,last_week\nA,Malaria,2025W14,2025W10\n")


@pytest.fixture(scope="module")
def rehearsal():
    reports, outbreaks, start = P.rehearsal_data()
    store, _ = P.load(reports)
    return P.analyse(store, P.read_outbreaks(outbreaks), start)


def test_the_primary_analysis_holds_every_method_to_the_same_alarm_rate(rehearsal):
    rates = [m["false_alarms_per_unit_year"] for m in rehearsal["results"]["matched"][1.0].values()]
    assert max(rates) - min(rates) < 0.05 and abs(rates[0] - rehearsal["budgets"]["matched"]) < 1e-9


def test_the_rehearsal_reads_every_outbreak_and_chooses_the_setting_from_the_data(rehearsal):
    main = rehearsal["results"]["matched"][1.0][P.EPISPHERE]
    assert rehearsal["unmatched_outbreaks"] == 0 and main["outbreaks"] == 72
    assert rehearsal["setting"]["catch_up"] is True and "reports followed silent weeks" in rehearsal["setting"]["why"]
    primary = next(c for c in rehearsal["comparisons"]["matched"] if c["comparator"] == P.PRIMARY)
    assert primary["p_holm"] == primary["p"]          # one pre-specified primary test, not corrected


def test_only_totals_are_written_for_publication(rehearsal, tmp_path):
    names = {("unit", i): f"U{i}" for i in range(1, 200)} | {("disease", i): f"D{i}" for i in range(1, 10)}
    P.write(rehearsal, {"commit": "x", "uncommitted_changes": False, "method_version": "v", "python": "3", "numpy": "1", "scipy": "1",
                        "inputs_sha256": {"reports": "0" * 64}}, tmp_path, "test", names)
    public = (tmp_path / "results.json").read_text() + (tmp_path / "results.md").read_text()
    assert "U1" not in public and '"rows"' not in public and '"hits"' not in public
    assert "U1" in (tmp_path / "detail.csv").read_text()
