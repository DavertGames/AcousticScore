# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Measurement orchestration: noise floor, level steps, angles, near field."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from ..session import Session
from ..datatypes import Recording, SweepSpec
from .backend import AudioBackend


def run_session(
    backend: AudioBackend,
    spec: SweepSpec,
    levels_dbfs: Sequence[float] = (-30.0, -20.0, -10.0),
    angles_deg: Sequence[float] = (0.0,),
    *,
    noise_s: float = 3.0,
    nearfield_level_dbfs: float | None = None,
    with_loopback: bool = True,
    name: str = "run",
    mic_cal_text: str | None = None,
    meta: dict[str, Any] | None = None,
    progress: Callable[[str], None] | None = None,
    confirm: Callable[[str], None] | None = None,
) -> Session:
    """Capture a full session through ``backend``.

    ``confirm`` is called before each mic repositioning (new angle or the
    near-field position) so interactive front-ends can pause.
    """
    say = progress or (lambda _msg: None)
    wait = confirm or (lambda _msg: None)
    say("Recording idle noise floor...")
    noise = backend.record_idle(noise_s, spec.fs) if noise_s > 0 else None

    recordings: list[Recording] = []
    for angle in angles_deg:
        if angle != angles_deg[0]:
            wait(f"Rotate the speaker/mic to {angle:g} deg off-axis.")
        for level in levels_dbfs:
            say(f"Sweep: angle {angle:g} deg, level {level:g} dBFS")
            recordings.append(
                backend.play_record(
                    spec.with_level(level), angle_deg=angle, with_loopback=with_loopback
                )
            )
    if nearfield_level_dbfs is not None:
        wait("Place the microphone ~5 cm from the woofer dust cap (near-field).")
        say(f"Sweep: near-field, level {nearfield_level_dbfs:g} dBFS")
        recordings.append(
            backend.play_record(
                spec.with_level(nearfield_level_dbfs), nearfield=True, with_loopback=with_loopback
            )
        )
    info = {"backend": backend.name, **(meta or {})}
    return Session(name, spec, recordings, noise, mic_cal_text, info)
