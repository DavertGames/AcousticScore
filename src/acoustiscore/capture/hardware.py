# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Real audio interface backend (PortAudio via ``sounddevice``).

NOTE: this module could not be exercised against physical hardware in the
project's CI. It is deliberately thin; test it with the loopback-only
procedure in ``docs/validation.md`` before trusting any measurement.

``sounddevice`` is imported lazily so that the rest of the package (and CI)
works on machines without PortAudio.
"""

from __future__ import annotations

import time
from typing import Any

import numpy as np

from ..signals import build_stimulus
from ..datatypes import FloatArray, Recording, SweepSpec


def _sd() -> Any:
    try:
        import sounddevice as sd
    except (ImportError, OSError) as exc:  # OSError: PortAudio library missing
        raise RuntimeError(
            "sounddevice/PortAudio is not available. Install with "
            "`pip install 'acoustiscore[hardware]'` (and PortAudio on Linux: "
            "`sudo apt install libportaudio2`)."
        ) from exc
    return sd


def list_devices() -> str:
    """Human-readable list of audio devices."""
    return str(_sd().query_devices())


class HardwareBackend:
    """Synchronized playback + recording on one full-duplex interface.

    Channel numbers are 1-based, as shown by ``acoustiscore devices``. ``device`` may be an
    ``(input, output)`` pair; the same full-duplex interface is recommended (separate devices
    drift apart because they have different clocks).
    If ``loopback_channel`` is given, connect the interface's output to that
    input with a short cable *through the interface's line level only*
    (never connect an amplifier output to a sound card).
    """

    def __init__(
        self,
        device: int | str | tuple[int, int] | None = None,
        output_channel: int = 1,
        mic_channel: int = 1,
        loopback_channel: int | None = None,
    ) -> None:
        self.device = device
        self.output_channel = output_channel
        self.mic_channel = mic_channel
        self.loopback_channel = loopback_channel
        self.name = f"hardware:{device if device is not None else 'default'}"

    def _input_mapping(self, with_loopback: bool) -> list[int]:
        mapping = [self.mic_channel]
        if with_loopback and self.loopback_channel is not None:
            mapping.append(self.loopback_channel)
        return mapping

    def play_record(
        self,
        spec: SweepSpec,
        *,
        angle_deg: float = 0.0,
        nearfield: bool = False,
        with_loopback: bool = True,
    ) -> Recording:
        sd = _sd()
        stim = build_stimulus(spec).astype(np.float32)
        mapping = self._input_mapping(with_loopback)
        rec = sd.playrec(
            stim[:, None],
            samplerate=spec.fs,
            input_mapping=mapping,
            output_mapping=[self.output_channel],
            device=self.device,
            dtype="float32",
            blocking=True,
        )
        data = np.asarray(rec, dtype=np.float64)
        loop = data[:, 1] if data.shape[1] > 1 else None
        return Recording(data[:, 0], spec.fs, spec, loop, angle_deg, nearfield)

    def record_idle(self, duration_s: float, fs: int) -> FloatArray:
        sd = _sd()
        rec = sd.rec(
            int(duration_s * fs),
            samplerate=fs,
            channels=1,
            device=self.device,
            dtype="float32",
        )
        sd.wait()
        time.sleep(0.05)
        return np.asarray(rec[:, 0], dtype=np.float64)
