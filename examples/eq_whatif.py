# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Apply the suggested EQ in software and re-score (what the report's 'computed' gains do)."""

from __future__ import annotations

from acoustiscore.capture import SimulationBackend, run_session
from acoustiscore.datatypes import SweepSpec
from acoustiscore.scoring import compute_scorecard
from acoustiscore.scoring.whatif import with_eq
from acoustiscore.simulation import get_profile
from acoustiscore.workflow import evaluate


def main() -> None:
    profile = get_profile("budget")
    session = run_session(
        SimulationBackend(profile, seed=1),
        SweepSpec(duration_s=4.0),
        (-30.0, -20.0, -10.0),
        (0.0, 30.0, 60.0),
        nearfield_level_dbfs=-30.0,
        mic_cal_text=profile.mic.calibration_text(),
        meta={"mic_spl_offset_db": profile.mic.spl_offset_db},
    )
    ev = evaluate(session)
    print(f"before: {ev.card.total:.1f}")
    for flt in ev.diagnosis.combined_eq:
        print("  EQ:", flt.describe())
    after = compute_scorecard(with_eq(ev.inputs, ev.diagnosis.combined_eq), ev.scoring_cfg)
    print(f"after (software EQ only): {after.total:.1f}  (+{after.total - ev.card.total:.1f})")
    print("Distortion, decay and phase need physical fixes: EQ cannot change them.")


if __name__ == "__main__":
    main()
