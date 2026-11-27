# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""On-disk measurement sessions: ``meta.json`` + float32 WAV files."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from scipy.io import wavfile

from ._version import __version__
from .datatypes import FloatArray, Recording, SweepSpec

FORMAT_VERSION = 1


@dataclass
class Session:
    """Everything captured in one measurement run (raw data, no analysis)."""

    name: str
    spec: SweepSpec
    recordings: list[Recording]
    noise: FloatArray | None = None
    mic_cal_text: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    # -- convenience selectors ------------------------------------------- #
    def far_field(self, angle_deg: float = 0.0) -> list[Recording]:
        recs = [r for r in self.recordings if not r.nearfield and r.angle_deg == angle_deg]
        return sorted(recs, key=lambda r: r.level_dbfs)

    def near_field(self) -> list[Recording]:
        return sorted((r for r in self.recordings if r.nearfield), key=lambda r: r.level_dbfs)

    @property
    def angles(self) -> list[float]:
        return sorted({r.angle_deg for r in self.recordings if not r.nearfield})

    # -- persistence ------------------------------------------------------ #
    @staticmethod
    def _file_name(rec: Recording) -> str:
        tag = "nf" if rec.nearfield else f"a{rec.angle_deg:g}"
        return f"rec_{tag}_L{rec.level_dbfs:g}.wav"

    def save(self, path: str | Path) -> Path:
        root = Path(path)
        root.mkdir(parents=True, exist_ok=True)
        entries = []
        for rec in self.recordings:
            cols = [rec.mic] if rec.loopback is None else [rec.mic, rec.loopback]
            fname = self._file_name(rec)
            wavfile.write(root / fname, rec.fs, np.stack(cols, axis=1).astype(np.float32))
            entries.append(
                {
                    "file": fname,
                    "angle_deg": rec.angle_deg,
                    "level_dbfs": rec.level_dbfs,
                    "nearfield": rec.nearfield,
                    "label": rec.label,
                    "has_loopback": rec.loopback is not None,
                }
            )
        if self.noise is not None:
            wavfile.write(root / "noise.wav", self.spec.fs, self.noise.astype(np.float32))
        if self.mic_cal_text:
            (root / "mic_cal.txt").write_text(self.mic_cal_text, encoding="utf-8")
        meta = {
            "format_version": FORMAT_VERSION,
            "software_version": __version__,
            "name": self.name,
            "spec": self.spec.to_dict(),
            "recordings": entries,
            "noise_file": "noise.wav" if self.noise is not None else None,
            "mic_cal_file": "mic_cal.txt" if self.mic_cal_text else None,
            "meta": self.meta,
        }
        (root / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return root

    @classmethod
    def load(cls, path: str | Path) -> Session:
        root = Path(path)
        meta_path = root / "meta.json"
        if not meta_path.is_file():
            raise FileNotFoundError(f"{meta_path} not found: not an AcoustiScore session")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        spec = SweepSpec.from_dict(meta["spec"])
        recs = []
        for e in meta["recordings"]:
            fs, data = wavfile.read(root / e["file"])
            data = np.asarray(data, dtype=np.float64).reshape(len(data), -1)
            recs.append(
                Recording(
                    mic=data[:, 0],
                    fs=int(fs),
                    spec=spec.with_level(e["level_dbfs"]),
                    loopback=data[:, 1] if e.get("has_loopback") and data.shape[1] > 1 else None,
                    angle_deg=e["angle_deg"],
                    nearfield=e["nearfield"],
                    label=e.get("label", ""),
                )
            )
        noise = None
        if meta.get("noise_file"):
            _, nd = wavfile.read(root / meta["noise_file"])
            noise = np.asarray(nd, dtype=np.float64)
        cal = None
        if meta.get("mic_cal_file"):
            cal = (root / meta["mic_cal_file"]).read_text(encoding="utf-8")
        return cls(meta["name"], spec, recs, noise, cal, meta.get("meta", {}))
