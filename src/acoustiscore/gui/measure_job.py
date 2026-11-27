# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Background measurement + scoring job driven by the interface.

The job reuses the exact pipeline of the command line (``run_session`` ->
``evaluate`` -> reports); this module only adds validation of the form data,
progress reporting, the "move the microphone" hand-shake and a JSON summary.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from ..analysis.calibration import parse_calibration
from ..capture import SimulationBackend, run_session
from ..datatypes import SweepSpec
from ..simulation import PROFILES, get_profile
from ..workflow import Evaluation, evaluate, write_evaluation_reports

HW_MAX_LEVEL_DBFS = -6.0  # hard cap for real hardware: the interface never gets a hot signal
MAX_CAL_BYTES = 200_000


class Cancelled(Exception):
    """Raised inside the job when the user presses Cancel."""


def validate_params(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalise the measurement form. Raises ``ValueError``."""
    source = raw.get("source", "simulation")
    if source not in ("simulation", "hardware"):
        raise ValueError("source must be 'simulation' or 'hardware'")
    p: dict[str, Any] = {"source": source}
    cap = HW_MAX_LEVEL_DBFS if source == "hardware" else 0.0
    levels = [float(v) for v in raw.get("levels", [-30.0, -20.0, -10.0])]
    if not 1 <= len(levels) <= 5:
        raise ValueError("use between 1 and 5 sweep levels")
    if any(v > cap or v < -60.0 for v in levels):
        raise ValueError(f"levels must be between -60 and {cap:g} dBFS")
    p["levels"] = sorted(levels)
    angles = [float(a) for a in raw.get("angles", [0.0])]
    if not 1 <= len(angles) <= 9 or 0.0 not in angles or any(abs(a) > 180 for a in angles):
        raise ValueError("angles: 1 to 9 values within +/-180 deg, including 0 (on-axis)")
    p["angles"] = angles
    duration = float(raw.get("duration", 4.0))
    if not 2.0 <= duration <= 12.0:
        raise ValueError("sweep duration must be between 2 and 12 s")
    p["duration"] = duration
    p["nearfield"] = bool(raw.get("nearfield", True))
    p["fs"] = int(raw.get("fs", 48_000))
    if p["fs"] not in (44_100, 48_000, 88_200, 96_000):
        raise ValueError("sample rate must be 44100, 48000, 88200 or 96000")
    spl = raw.get("spl_offset_db")
    p["spl_offset_db"] = None if spl in (None, "") else float(spl)
    cal = raw.get("mic_cal_text") or None
    if cal:
        if len(cal.encode("utf-8")) > MAX_CAL_BYTES:
            raise ValueError("calibration file is too large")
        parse_calibration(cal)  # raises ValueError on a malformed file
    p["mic_cal_text"] = cal
    if source == "simulation":
        profile = raw.get("profile", "bookshelf")
        if profile not in PROFILES:
            raise ValueError(f"unknown profile {profile!r}")
        p["profile"] = profile
    else:
        if not raw.get("ack_safety"):
            raise ValueError("confirm the safety checklist before measuring real hardware")
        for key in ("input_device", "output_device"):
            if not str(raw.get(key, "")).startswith("hw:"):
                raise ValueError(f"select a hardware {key.replace('_', ' ')}")
            p[key] = int(str(raw[key])[3:])
        p["mic_channel"] = int(raw.get("mic_channel", 1))
        lb = raw.get("loopback_channel")
        p["loopback_channel"] = None if lb in (None, "", 0, "0") else int(lb)
        p["output_channel"] = int(raw.get("output_channel", 1))
        if min(p["mic_channel"], p["output_channel"]) < 1:
            raise ValueError("channel numbers start at 1")
    return p


def summarize(ev: Evaluation) -> dict[str, Any]:
    """JSON-friendly digest of an evaluation for the interface."""
    card, q = ev.card, ev.analysis.quality
    return {
        "total": card.total,
        "uncertainty": card.uncertainty,
        "grade": card.grade,
        "coverage": round(card.coverage, 3),
        "confidence": round(card.confidence, 3),
        "categories": [
            {"name": c.name, "label": c.label, "score": None if c.score is None else round(c.score, 1),
             "weight": round(c.effective_weight, 3), "confidence": round(c.confidence, 2),
             "available": c.available, "reason": c.reason,
             "provenance": c.provenance.get("thresholds", "?")}
            for c in card.categories.values()
        ],
        "findings": [
            {"title": f.title, "severity": f.severity, "gain": round(f.delta_points, 1),
             "kind": f.delta_kind, "observation": f.observation, "cause": f.cause, "fix": f.fix}
            for f in ev.diagnosis.findings[:8]
        ],
        "combined_eq_gain": round(ev.diagnosis.combined_eq_delta, 1),
        "quality": {"f_min_hz": round(q.f_min_hz, 0), "gate_ms": round(q.gate_ms, 2),
                    "snr_db": round(q.snr_db, 1), "cal_applied": q.cal_applied,
                    "spl_calibrated": q.spl_calibrated, "nearfield_used": q.nearfield_used},
        "olive": ev.olive.verdict,
        "notes": list(card.notes) + list(ev.analysis.notes),
    }


class MeasureJob:
    """Runs one measurement in a thread. Safe to poll from the HTTP handlers."""

    def __init__(self, params: dict[str, Any], runs_dir: Path) -> None:
        self.params = params
        self.runs_dir = runs_dir
        self.run_id = time.strftime("run_%Y%m%d_%H%M%S")
        self.state = "idle"  # idle | running | waiting | done | error
        self.log: list[str] = []
        self.waiting: str | None = None
        self.result: dict[str, Any] | None = None
        self.error: str | None = None
        self._continue = threading.Event()
        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    # -- control ------------------------------------------------------------ #
    def start(self) -> None:
        self.state = "running"
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def proceed(self) -> None:
        self._continue.set()

    def cancel(self) -> None:
        self._cancel.set()
        self._continue.set()

    def wait(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {"state": self.state, "log": list(self.log), "waiting": self.waiting,
                    "result": self.result, "error": self.error, "run_id": self.run_id}

    # -- internals ---------------------------------------------------------- #
    def _say(self, message: str) -> None:
        if self._cancel.is_set():
            raise Cancelled()
        with self._lock:
            self.log.append(message)

    def _confirm(self, message: str) -> None:
        with self._lock:
            self.waiting, self.state = message, "waiting"
        self._continue.clear()
        self._continue.wait()
        if self._cancel.is_set():
            raise Cancelled()
        with self._lock:
            self.waiting, self.state = None, "running"

    def _backend(self) -> Any:
        p = self.params
        if p["source"] == "simulation":
            return SimulationBackend(get_profile(p["profile"]), seed=1)
        from ..capture.hardware import HardwareBackend

        return HardwareBackend((p["input_device"], p["output_device"]), p["output_channel"],
                               p["mic_channel"], p["loopback_channel"])

    def _run(self) -> None:
        p = self.params
        try:
            spec = SweepSpec(fs=p["fs"], duration_s=p["duration"])
            meta: dict[str, Any] = {"source": p["source"], "gui": True}
            cal_text = p["mic_cal_text"]
            if p["source"] == "simulation":
                prof = get_profile(p["profile"])
                cal_text = cal_text or prof.mic.calibration_text()
                meta.update(profile=p["profile"], mic_spl_offset_db=prof.mic.spl_offset_db, simulated=True)
            elif p["spl_offset_db"] is not None:
                meta["mic_spl_offset_db"] = p["spl_offset_db"]
            if p["source"] == "simulation" and p["spl_offset_db"] is not None:
                meta["mic_spl_offset_db"] = p["spl_offset_db"]
            use_loop = p["source"] == "simulation" or p.get("loopback_channel") is not None
            session = run_session(
                self._backend(), spec, p["levels"], p["angles"], noise_s=2.0,
                nearfield_level_dbfs=min(p["levels"]) if p["nearfield"] else None,
                with_loopback=use_loop, name=self.run_id, mic_cal_text=cal_text, meta=meta,
                progress=self._say,
                confirm=self._confirm if p["source"] == "hardware" else None,
            )
            out = self.runs_dir / self.run_id
            session.save(out)
            self._say("Analysing...")
            ev = evaluate(session)
            fmts: tuple[str, ...] = ("html",)
            try:
                import reportlab  # noqa: F401

                fmts = ("html", "pdf")
            except ImportError:
                pass
            write_evaluation_reports(ev, out, fmts)
            summary = summarize(ev)
            summary["report_url"] = f"/runs/{self.run_id}/report.html"
            summary["pdf_url"] = f"/runs/{self.run_id}/report.pdf" if "pdf" in fmts else None
            summary["folder"] = str(out)
            with self._lock:
                self.result, self.state = summary, "done"
            self._say(f"Done: score {ev.card.total:.1f}")
        except Cancelled:
            with self._lock:
                self.state, self.error = "error", "Cancelled by the user."
        except Exception as exc:  # report any failure to the interface, never crash the server
            with self._lock:
                self.state, self.error = "error", f"{exc.__class__.__name__}: {exc}"
