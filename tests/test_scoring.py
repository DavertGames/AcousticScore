# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Scoring: monotonicity, determinism, weights, what-if and Olive applicability."""

import copy
from dataclasses import replace

import numpy as np
import pytest

from acoustiscore.config import load_scoring_config, validate_scoring_config
from acoustiscore.scoring import compute_scorecard
from acoustiscore.scoring.metrics import linear_score, log_score
from acoustiscore.scoring.olive import assess_olive, preference_from_terms
from acoustiscore.scoring.whatif import EQFilter, delta_points, with_eq


def test_linear_and_log_score_helpers():
    assert linear_score(1.0, 1.0, 5.0) == 100.0
    assert linear_score(5.0, 1.0, 5.0) == 0.0
    assert linear_score(3.0, 1.0, 5.0) == pytest.approx(50.0)
    assert linear_score(10.0, 1.0, 5.0) == 0.0 and linear_score(-1.0, 1.0, 5.0) == 100.0
    assert log_score(100.0, 50.0, 200.0) == pytest.approx(50.0)
    assert linear_score(-60.0, -60.0, -30.0) == 100.0  # works for "lower is better" too


def test_ranking_follows_known_quality(evaluations):
    totals = {k: v.card.total for k, v in evaluations.items()}
    assert totals["ideal"] > totals["bookshelf"] > totals["fullrange"] > totals["budget"]
    assert totals["ideal"] > 95 and totals["budget"] < 75


def test_scores_are_bounded_and_documented(evaluations):
    for ev in evaluations.values():
        assert 0.0 <= ev.card.total <= 100.0
        for cat in ev.card.categories.values():
            assert cat.provenance.get("thresholds") in {"sourced", "derived", "placeholder"}
            if cat.available:
                assert 0.0 <= cat.score <= 100.0
                assert all(m.formula for m in cat.metrics)


def test_scoring_is_deterministic(bookshelf_eval):
    again = compute_scorecard(bookshelf_eval.inputs, bookshelf_eval.scoring_cfg)
    assert again.total == bookshelf_eval.card.total
    assert again.uncertainty == bookshelf_eval.card.uncertainty


def test_missing_directivity_renormalises_weights(evaluations):
    ev = evaluations["bookshelf"]
    no_dir = compute_scorecard(replace(ev.inputs, directivity=None), ev.scoring_cfg)
    assert no_dir.coverage == pytest.approx(0.85)
    assert sum(c.effective_weight for c in no_dir.categories.values()) == pytest.approx(1.0)
    assert not no_dir.categories["directivity"].available
    assert any("covers" in n for n in no_dir.notes)


def test_custom_weights_change_total(bookshelf_eval):
    cfg = copy.deepcopy(bookshelf_eval.scoring_cfg)
    cfg["weights"] = {k: (1.0 if k == "distortion" else 0.0) for k in cfg["weights"]}
    only_dist = compute_scorecard(bookshelf_eval.inputs, cfg, with_uncertainty=False)
    assert only_dist.total == pytest.approx(only_dist.categories["distortion"].score, abs=0.1)


def test_config_requires_provenance():
    cfg = load_scoring_config()
    bad = copy.deepcopy(cfg)
    del bad["categories"]["flatness"]["provenance"]
    with pytest.raises(ValueError):
        validate_scoring_config(bad)
    bad = copy.deepcopy(cfg)
    bad["weights"]["unknown"] = 0.1
    with pytest.raises(ValueError):
        validate_scoring_config(bad)


def test_extension_matches_known_alignment(bookshelf_eval):
    by = {m.name: m for m in bookshelf_eval.card.categories["extension"].metrics}
    assert by["bass_f3"].value == pytest.approx(52.0, rel=0.08)  # B4 alignment at 52 Hz
    assert by["bass_f6"].value < by["bass_f3"].value


def test_degrading_the_response_never_raises_the_score(bookshelf_eval):
    ev = bookshelf_eval
    worse = with_eq(ev.inputs, [EQFilter("peak", 2000.0, 6.0, 1.5), EQFilter("peak", 700.0, -6.0, 2.0)])
    assert delta_points(ev.inputs, worse, ev.scoring_cfg) < 0.0


def test_eq_suggestions_improve_the_score(evaluations):
    ev = evaluations["budget"]
    assert ev.diagnosis.combined_eq_delta > 3.0
    for f in ev.diagnosis.findings:
        if f.eq and f.delta_kind.startswith("computed"):
            assert f.delta_points > 0.0  # never recommend an EQ that lowers the score
        assert f.observation and f.cause and f.fix and f.severity in {"high", "medium", "low"}


def test_findings_are_prioritised_and_labelled(evaluations):
    findings = evaluations["budget"].diagnosis.findings
    pri = [f.priority for f in findings]
    assert pri == sorted(pri, reverse=True)
    assert all(f.delta_kind.startswith(("computed", "assumed")) for f in findings)


def test_good_speaker_needs_few_fixes(evaluations):
    assert len(evaluations["ideal"].diagnosis.findings) <= 1
    assert len(evaluations["budget"].diagnosis.findings) > len(evaluations["bookshelf"].diagnosis.findings)


def test_olive_assessment_is_honest(bookshelf_eval):
    o = assess_olive(bookshelf_eval.analysis)
    status = {t.name: t.status for t in o.terms}
    assert status["NBD_PIR"] == "not computable" and status["SM_PIR"] == "not computable"
    assert status["NBD_ON"] == "partial"  # gate truncates the 100 Hz-12 kHz band
    assert o.preference_estimate is None and "N/A" in o.verdict


def test_preference_formula_needs_user_supplied_coefficients():
    terms = {"a": 1.0, "b": 2.0}
    assert preference_from_terms(terms, {"a": 2.0, "b": -1.0}, 10.0) == pytest.approx(10.0)
    with pytest.raises(ValueError):
        preference_from_terms(terms, {"c": 1.0}, 0.0)


def test_uncertainty_grows_without_calibration(bookshelf_eval):
    ev = bookshelf_eval
    no_cal = compute_scorecard(replace(ev.inputs, cal_applied=False), ev.scoring_cfg)
    assert no_cal.uncertainty >= ev.card.uncertainty


def test_curves_are_finite(bookshelf_eval):
    v = bookshelf_eval.inputs.view
    for arr in (v.l6, v.l12, v.l3, v.l_base, v.bass_l3):
        assert np.all(np.isfinite(arr))
