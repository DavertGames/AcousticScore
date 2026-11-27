# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Audio inputs for the live analyzer: real devices (PortAudio) and a simulator.

Device ids are strings: ``"sim:<profile>"`` for the simulated microphone and
``"hw:<index>"`` for a PortAudio device. All inputs expose the same tiny
interface (``start``, ``stop``, ``latest``) so the analyzer does not care where
the samples come from.
"""

from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass
from typing import Any, Protocol

import numpy as np
from scipy import signal as sps

from ..datatypes import FloatArray
from ..simulation import PROFILES, get_profile
from ..simulation.speaker import sections_to_sos

SIM_PREFIX = "sim:"
HW_PREFIX = "hw:"

# 3-pole/3-zero pink-noise filter (J. O. Smith / R. Bristow-Johnson); verified here
# to follow -3 dB/octave within +/-0.6 dB from 20 Hz to 20 kHz at 48 kHz.
_PINK_B = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
_PINK_A = [1.0, -2.494956002, 2.017265875, -0.522189400]


@dataclass
class DeviceInfo:
    id: str
    name: str
    kind: str  # "simulated" | "hardware"
    channels: int
    default_fs: float
    hostapi: str = ""
    is_default: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _sounddevice() -> Any:
    import sounddevice as sd  # lazy: PortAudio may be missing

    return sd


def list_devices() -> tuple[list[DeviceInfo], list[DeviceInfo], str | None]:
    """``(inputs, outputs, error)``. Simulated microphones are always listed first."""
    inputs = [
        DeviceInfo(f"{SIM_PREFIX}{name}", f"Simulated microphone: {name} speaker (demo)",
                   "simulated", 1, 48_000.0)
        for name in PROFILES
    ]
    outputs: list[DeviceInfo] = []
    try:
        sd = _sounddevice()
        devices = sd.query_devices()
        host_names = [h["name"] for h in sd.query_hostapis()]
        default_in, default_out = sd.default.device
    except (ImportError, OSError) as exc:
        return inputs, outputs, f"Audio devices unavailable ({exc.__class__.__name__}): {exc}"
    except Exception as exc:  # PortAudioError and friends
        return inputs, outputs, f"Audio devices unavailable: {exc}"
    for idx, dev in enumerate(devices):
        host = host_names[dev["hostapi"]] if dev["hostapi"] < len(host_names) else ""
        if dev["max_input_channels"] > 0:
            inputs.append(DeviceInfo(f"{HW_PREFIX}{idx}", dev["name"], "hardware",
                                     int(dev["max_input_channels"]),
                                     float(dev["default_samplerate"]), host, idx == default_in))
        if dev["max_output_channels"] > 0:
            outputs.append(DeviceInfo(f"{HW_PREFIX}{idx}", dev["name"], "hardware",
                                      int(dev["max_output_channels"]),
                                      float(dev["default_samplerate"]), host, idx == default_out))
    return inputs, outputs, None


class RingBuffer:
    """Thread-safe float ring buffer returning the most recent samples."""

    def __init__(self, size: int) -> None:
        self._buf = np.zeros(size)
        self._pos = 0
        self._filled = 0
        self._lock = threading.Lock()

    def write(self, x: FloatArray) -> None:
        x = np.asarray(x, dtype=np.float64)[-len(self._buf):]
        with self._lock:
            n, end = len(x), self._pos + len(x)
            if end <= len(self._buf):
                self._buf[self._pos:end] = x
            else:
                k = len(self._buf) - self._pos
                self._buf[self._pos:] = x[:k]
                self._buf[: n - k] = x[k:]
            self._pos = end % len(self._buf)
            self._filled = min(self._filled + n, len(self._buf))

    def latest(self, n: int) -> FloatArray:
        n = min(n, len(self._buf))
        with self._lock:
            idx = (self._pos - n + np.arange(n)) % len(self._buf)
            out = self._buf[idx].copy()
            filled = self._filled
        if filled < n:
            out[: n - filled] = 0.0  # not enough history yet
        return out


class InputSource(Protocol):
    fs: int
    name: str

    def start(self) -> None: ...
    def stop(self) -> None: ...
    def latest(self, n: int) -> FloatArray: ...


class SimulatedInput:
    """Pink noise through the *linear* response of a virtual loudspeaker plus a
    quiet noise floor: the live spectrum shows the speaker's response against a
    pink reference. Runs in real time on a background thread."""

    BLOCK = 1024

    def __init__(self, profile_name: str, fs: int = 48_000, level_dbfs: float = -20.0,
                 seed: int = 0) -> None:
        profile = get_profile(profile_name)
        self.fs = int(fs)
        self.name = f"Simulated microphone: {profile.name}"
        self.level = 10.0 ** (level_dbfs / 20.0)
        # Sections above 0.45*fs (e.g. a 40 kHz low-pass designed for the 192 kHz simulation
        # rate) cannot be realised at this sample rate and lie outside the display anyway.
        usable = tuple(sec for sec in profile.speaker.sections if sec.f0 < 0.45 * fs)
        self._sos = sections_to_sos(usable, float(fs))
        self._zi_speaker = np.zeros((self._sos.shape[0], 2))
        self._zi_pink = np.zeros(max(len(_PINK_A), len(_PINK_B)) - 1)
        self._rng = np.random.default_rng(seed)
        self._ring = RingBuffer(self.fs * 2)
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._noise_floor = 10.0 ** (-85.0 / 20.0)

    def fill(self, n: int) -> None:
        """Generate ``n`` samples synchronously (the thread calls this in real time)."""
        white = self._rng.standard_normal(n)
        pink, self._zi_pink = sps.lfilter(_PINK_B, _PINK_A, white, zi=self._zi_pink)
        pink = pink / 0.0863 * self.level  # measured: unit-variance white -> 0.0863 rms pink
        out, self._zi_speaker = sps.sosfilt(self._sos, pink, zi=self._zi_speaker)
        out = out + self._rng.standard_normal(n) * self._noise_floor
        self._ring.write(np.clip(out, -1.0, 1.0))

    def _run(self) -> None:
        start, produced = time.perf_counter(), 0
        while not self._stop.is_set():
            due = int((time.perf_counter() - start) * self.fs) - produced
            if due >= self.BLOCK:
                self.fill(self.BLOCK)
                produced += self.BLOCK
            else:
                time.sleep(0.004)

    def start(self) -> None:
        if self._thread is None:
            self.fill(self.fs // 2)  # pre-roll so the first frame is meaningful
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None

    def latest(self, n: int) -> FloatArray:
        return self._ring.latest(n)


class SoundDeviceInput:
    """One channel of a PortAudio input device."""

    def __init__(self, device_index: int, channel: int, fs: int) -> None:
        self.device_index = device_index
        self.channel = max(int(channel), 1)
        self.fs = int(fs)
        self.name = f"hardware device {device_index}, channel {self.channel}"
        self._ring = RingBuffer(self.fs * 2)
        self._stream: Any = None
        self.status_message = ""

    def _callback(self, indata: FloatArray, frames: int, _time: Any, status: Any) -> None:
        if status:
            self.status_message = str(status)
        self._ring.write(indata[:, self.channel - 1])

    def start(self) -> None:
        sd = _sounddevice()
        self._stream = sd.InputStream(
            device=self.device_index, channels=self.channel, samplerate=self.fs,
            dtype="float32", callback=self._callback, blocksize=0,
        )
        self._stream.start()

    def stop(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def latest(self, n: int) -> FloatArray:
        return self._ring.latest(n)


def open_input(device_id: str, channel: int = 1, fs: int = 48_000) -> InputSource:
    """Create (but do not start) the input for ``device_id``."""
    if device_id.startswith(SIM_PREFIX):
        return SimulatedInput(device_id[len(SIM_PREFIX):], fs)
    if device_id.startswith(HW_PREFIX):
        try:
            index = int(device_id[len(HW_PREFIX):])
        except ValueError as exc:
            raise ValueError(f"invalid device id {device_id!r}") from exc
        return SoundDeviceInput(index, channel, fs)
    raise ValueError(f"invalid device id {device_id!r}")
