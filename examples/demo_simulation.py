# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Run the whole pipeline on a virtual loudspeaker and write an HTML report.

    python examples/demo_simulation.py [profile]        # ideal | bookshelf | fullrange | budget
"""

from __future__ import annotations

import sys
from pathlib import Path

from acoustiscore.capture import SimulationBackend, run_session
from acoustiscore.datatypes import SweepSpec
from acoustiscore.simulation import get_profile
from acoustiscore.workflow import evaluate, summary_text, write_evaluation_reports


def main(profile_name: str = "bookshelf") -> None:
    profile = get_profile(profile_name)
    session = run_session(
        SimulationBackend(profile, seed=1),
        SweepSpec(duration_s=4.0),
        levels_dbfs=(-30.0, -20.0, -10.0),
        angles_deg=(0.0, 30.0, 60.0),
        nearfield_level_dbfs=-30.0,  # bass extension needs a near-field sweep
        name=f"demo_{profile_name}",
        mic_cal_text=profile.mic.calibration_text(),
        meta={"mic_spl_offset_db": profile.mic.spl_offset_db},
        progress=print,
    )
    ev = evaluate(session)
    print(summary_text(ev))
    out = Path("runs") / f"demo_{profile_name}"
    session.save(out)
    for path in write_evaluation_reports(ev, out, ("html",)):
        print("report:", path)


if __name__ == "__main__":
    main(*sys.argv[1:2])
