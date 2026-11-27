# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Score every simulation profile and print a comparison table."""

from __future__ import annotations

from acoustiscore.capture import SimulationBackend, run_session
from acoustiscore.datatypes import SweepSpec
from acoustiscore.simulation import PROFILES
from acoustiscore.workflow import evaluate


def main() -> None:
    print(f"{'profile':<10} {'score':>12}  categories")
    for name, profile in PROFILES.items():
        session = run_session(
            SimulationBackend(profile, seed=1),
            SweepSpec(duration_s=4.0),
            (-30.0, -20.0, -10.0),
            (0.0, 30.0, 60.0),
            nearfield_level_dbfs=-30.0,
            mic_cal_text=profile.mic.calibration_text(),
            meta={"mic_spl_offset_db": profile.mic.spl_offset_db},
        )
        card = evaluate(session).card
        cats = "  ".join(f"{k[:4]}={c.score:.0f}" for k, c in card.categories.items() if c.available)
        print(f"{name:<10} {card.total:6.1f} +/-{card.uncertainty:3.1f}  {cats}")


if __name__ == "__main__":
    main()
