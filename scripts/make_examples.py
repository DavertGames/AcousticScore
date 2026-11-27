# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Regenerate the sample data, example reports and README images.

Run from the repository root (after ``pip install -e ".[pdf]"``)::

    python scripts/make_examples.py

Everything is produced in simulation mode with fixed seeds, so the outputs are
reproducible (up to library versions).
"""

from __future__ import annotations

import time
from pathlib import Path

from acoustiscore.capture import SimulationBackend, run_session
from acoustiscore.datatypes import SweepSpec
from acoustiscore.report import plots
from acoustiscore.simulation import get_profile
from acoustiscore.workflow import evaluate, write_evaluation_reports

ROOT = Path(__file__).resolve().parents[1]
SEED = 1


def capture(profile_name: str, *, duration: float, angles: tuple[float, ...], loopback: bool,
            noise_s: float = 3.0):
    prof = get_profile(profile_name)
    return run_session(
        SimulationBackend(prof, SEED),
        SweepSpec(duration_s=duration),
        (-30.0, -20.0, -10.0),
        angles,
        noise_s=noise_s,
        nearfield_level_dbfs=-30.0,
        with_loopback=loopback,
        name=f"sim_{profile_name}",
        mic_cal_text=prof.mic.calibration_text(),
        meta={"mic_spl_offset_db": prof.mic.spl_offset_db, "simulated": True,
              "profile": profile_name, "seed": SEED},
    )


def main() -> None:
    t0 = time.time()
    # 1. Small sample session + calibration file for data/ (mic only, short sweep).
    sample = capture("bookshelf", duration=3.0, angles=(0.0,), loopback=False, noise_s=2.0)
    sample.save(ROOT / "data" / "sample_run_bookshelf")
    (ROOT / "data" / "sample_mic_cal.txt").write_text(sample.mic_cal_text or "", encoding="utf-8")

    # 2. Full-featured runs for the example reports and the README table.
    rows = []
    evals = {}
    for name in ("ideal", "bookshelf", "fullrange", "budget"):
        session = capture(name, duration=6.0, angles=(0.0, 30.0, 60.0), loopback=True)
        ev = evaluate(session)
        evals[name] = ev
        rows.append((name, ev))
        if name in ("bookshelf", "budget"):
            write_evaluation_reports(ev, ROOT / "reports" / f"example_{name}", ("html", "pdf"))

    # 3. README images from the bookshelf run.
    ev = evals["bookshelf"]
    images = ROOT / "docs" / "images"
    images.mkdir(parents=True, exist_ok=True)
    files = {
        "frequency_response.png": plots.plot_response(ev.analysis),
        "distortion.png": plots.plot_distortion(ev.analysis),
        "waterfall.png": plots.plot_waterfall(evals["fullrange"].analysis),
        "phase_group_delay.png": plots.plot_phase(ev.analysis, ev.scoring_cfg),
        "scores_budget.png": plots.plot_scores(evals["budget"].card),
        "impulse_response.png": plots.plot_ir(ev.analysis),
    }
    for fname, png in files.items():
        (images / fname).write_bytes(png)

    print("| profile | total | " + " | ".join(c.name for c in ev.card.categories.values()) + " |")
    for name, e in rows:
        cats = " | ".join("n/a" if not c.available else f"{c.score:.0f}" for c in e.card.categories.values())
        print(f"| {name} | {e.card.total:.1f} +/- {e.card.uncertainty:.1f} | {cats} |")
    print(f"done in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
