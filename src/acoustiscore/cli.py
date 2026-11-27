# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Command line interface: ``acoustiscore simulate | measure | report | ...``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ._version import __version__
from .analysis.calibration import load_calibration
from .config import AnalysisConfig
from .datatypes import SweepSpec

SAFETY = (
    "SAFETY: never connect an amplifier output directly to a sound card. Use the speaker "
    "output of the amplifier only for the speaker, and a measurement microphone for the "
    "acoustic path. Keep the volume low for the first sweep."
)


def _formats(values: list[str] | None) -> tuple[str, ...]:
    vals = values or ["html"]
    if "both" in vals:
        return ("html", "pdf")
    return tuple(dict.fromkeys(vals))


def _add_common_report_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--weights", help="YAML with category weights/thresholds (default: built-in)")
    p.add_argument("--format", nargs="+", choices=["html", "pdf", "both"], default=["html"],
                   help="report formats (pdf needs the 'pdf' extra)")
    p.add_argument("--gate-ms", type=float, help="use a fixed gate length instead of auto-detection")
    p.add_argument("--no-report", action="store_true", help="print the score only")


def _sweep_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--levels", type=float, nargs="+", default=[-30.0, -20.0, -10.0],
                   help="sweep peak levels in dBFS (one sweep each)")
    p.add_argument("--duration", type=float, default=6.0, help="nominal sweep duration (s)")
    p.add_argument("--fs", type=int, default=48_000, help="sample rate (Hz)")
    p.add_argument("--angles", type=float, nargs="+", default=[0.0],
                   help="horizontal angles in degrees (0 = on-axis); >=3 enables directivity")
    p.add_argument("--noise-seconds", type=float, default=3.0, help="idle noise recording length")


def _analysis_config(args: argparse.Namespace) -> AnalysisConfig:
    cfg = AnalysisConfig()
    if getattr(args, "gate_ms", None):
        cfg.gate = type(cfg.gate)(mode="fixed", fixed_ms=args.gate_ms)
    if getattr(args, "spl_offset", None) is not None:
        cfg.spl_offset_db = args.spl_offset
    return cfg


def _finish(session, args: argparse.Namespace, out: Path) -> int:
    from .workflow import evaluate, summary_text, write_evaluation_reports

    ev = evaluate(session, args.weights, _analysis_config(args),
                  repeatability_db=getattr(args, "repeatability_db", None))
    print(summary_text(ev))
    if not args.no_report:
        fmts = _formats(args.format)
        try:
            paths = write_evaluation_reports(ev, out, fmts)
        except RuntimeError as exc:  # missing optional PDF dependency
            print(f"warning: {exc}", file=sys.stderr)
            paths = write_evaluation_reports(ev, out, ("html",))
        for p in paths:
            print(f"report: {p}")
    return 0


def cmd_simulate(args: argparse.Namespace) -> int:
    from .capture import SimulationBackend, run_session
    from .simulation import get_profile

    profile = get_profile(args.profile)
    spec = SweepSpec(fs=args.fs, duration_s=args.duration)
    backend = SimulationBackend(profile, seed=args.seed)
    out = Path(args.out or f"runs/sim_{profile.name}")
    print(f"Simulating profile '{profile.name}': {profile.description}")
    session = run_session(
        backend, spec, args.levels, args.angles, noise_s=args.noise_seconds,
        nearfield_level_dbfs=None if args.no_nearfield else min(args.levels),
        with_loopback=not args.no_loopback, name=f"sim_{profile.name}",
        mic_cal_text=profile.mic.calibration_text(),
        meta={"mic_spl_offset_db": profile.mic.spl_offset_db, "simulated": True,
              "profile": profile.name, "seed": args.seed},
        progress=lambda m: print(f"  {m}"),
    )
    session.save(out)
    print(f"session saved to {out}")
    return _finish(session, args, out)


def cmd_measure(args: argparse.Namespace) -> int:
    from .capture import run_session
    from .capture.hardware import HardwareBackend

    print(SAFETY)
    if not args.yes and input("Type 'ok' to continue: ").strip().lower() != "ok":
        return 1
    cal_text = Path(args.mic_cal).read_text(encoding="utf-8", errors="replace") if args.mic_cal else None
    if cal_text:
        load_calibration(args.mic_cal)  # fail early on a malformed file
    spec = SweepSpec(fs=args.fs, duration_s=args.duration)
    device = int(args.device) if args.device and args.device.isdigit() else args.device
    backend = HardwareBackend(device, args.output_channel, args.mic_channel, args.loopback_channel)
    out = Path(args.out or "runs/run_01")
    meta = {"simulated": False, "speaker": args.speaker_type, "notes": args.notes or ""}
    if args.spl_offset is not None:
        meta["mic_spl_offset_db"] = args.spl_offset

    def confirm(msg: str) -> None:
        if not args.yes:
            input(f"{msg} Press Enter when ready... ")

    session = run_session(
        backend, spec, args.levels, args.angles, noise_s=args.noise_seconds,
        nearfield_level_dbfs=min(args.levels) if args.nearfield else None,
        with_loopback=args.loopback_channel is not None, name=out.name, mic_cal_text=cal_text,
        meta=meta, progress=lambda m: print(f"  {m}"), confirm=confirm,
    )
    session.save(out)
    print(f"session saved to {out}")
    return _finish(session, args, out)


def cmd_report(args: argparse.Namespace) -> int:
    from .session import Session

    session = Session.load(args.input)
    out = Path(args.output_dir or args.input)
    if args.mic_cal:
        session.mic_cal_text = Path(args.mic_cal).read_text(encoding="utf-8", errors="replace")
    return _finish(session, args, out)


def cmd_gui(args: argparse.Namespace) -> int:
    from .gui.desktop import main as gui_main

    argv: list[str] = []
    if args.port:
        argv += ["--port", str(args.port)]
    if args.data_dir:
        argv += ["--data-dir", args.data_dir]
    if args.no_window:
        argv.append("--no-window")
    return gui_main(argv)


def cmd_devices(_args: argparse.Namespace) -> int:
    from .capture.hardware import list_devices

    print(list_devices())
    return 0


def cmd_profiles(_args: argparse.Namespace) -> int:
    from .simulation import PROFILES

    for p in PROFILES.values():
        print(f"{p.name:10s} {p.description}")
    return 0


def cmd_repeatability(args: argparse.Namespace) -> int:
    from .session import Session
    from .validation import repeatability

    res = repeatability([Session.load(p) for p in args.inputs])
    print(f"{res.n_repeats} runs; band {res.band_hz[0]:.0f}-{res.band_hz[1]:.0f} Hz")
    print(f"mean std {res.mean_std_db:.2f} dB, max std {res.max_std_db:.2f} dB")
    print(f"use it with: acoustiscore report --input RUN --repeatability-db {res.mean_std_db:.2f}")
    return 0


def cmd_baseline(args: argparse.Namespace) -> int:
    from .session import Session
    from .validation import loopback_distortion_floor

    session = Session.load(args.input)
    rec = max((r for r in session.far_field(0.0) if r.loopback is not None),
              key=lambda r: r.level_dbfs, default=None)
    if rec is None:
        print("error: the session has no loopback channel", file=sys.stderr)
        return 2
    floor = loopback_distortion_floor(rec)
    print(f"Interface loopback THD floor at {floor.level_dbfs:g} dBFS: worst {floor.worst_db:.1f} dB "
          "re fundamental (100 Hz-4 kHz). Distortion measured below this is not trustworthy.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="acoustiscore",
        description="Measure, score, and improve your loudspeaker with DSP.",
    )
    parser.add_argument("--version", action="version", version=f"acoustiscore {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("simulate", help="end-to-end run with a virtual loudspeaker (no hardware)")
    s.add_argument("--profile", default="bookshelf", help="ideal | bookshelf | fullrange | budget")
    s.add_argument("--out", help="session/report directory (default runs/sim_<profile>)")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--no-nearfield", action="store_true", help="skip the simulated near-field sweep")
    s.add_argument("--no-loopback", action="store_true", help="simulate without a loopback channel")
    _sweep_args(s)
    _add_common_report_args(s)
    s.set_defaults(func=cmd_simulate, spl_offset=None)

    m = sub.add_parser("measure", help="measure a real loudspeaker with an audio interface")
    m.add_argument("--mic-cal", help="microphone calibration file (.txt/.cal)")
    m.add_argument("--spl-offset", type=float,
                   help="SPL (dB) of a recorded digital RMS of 1.0; from a calibrator (docs/validation.md)")
    m.add_argument("--device", help="audio device index or name (see `acoustiscore devices`)")
    m.add_argument("--output-channel", type=int, default=1)
    m.add_argument("--mic-channel", type=int, default=1)
    m.add_argument("--loopback-channel", type=int, help="input channel wired to the output (line level)")
    m.add_argument("--nearfield", action="store_true", help="also record a near-field sweep for bass")
    m.add_argument("--speaker-type", default="active 2-way", help="free-text description")
    m.add_argument("--notes", help="free-text notes stored in meta.json")
    m.add_argument("--out", help="session directory (default runs/run_01)")
    m.add_argument("--yes", action="store_true", help="skip interactive confirmations")
    _sweep_args(m)
    _add_common_report_args(m)
    m.set_defaults(func=cmd_measure)

    r = sub.add_parser("report", help="analyse a saved session and write the report")
    r.add_argument("--input", required=True, help="session directory (contains meta.json)")
    r.add_argument("--output-dir", help="where to write the report (default: the session directory)")
    r.add_argument("--mic-cal", help="override the stored calibration file")
    r.add_argument("--spl-offset", type=float, help="override the SPL calibration offset (dB)")
    r.add_argument("--repeatability-db", type=float, help="measured repeatability (see `repeatability`)")
    _add_common_report_args(r)
    r.set_defaults(func=cmd_report)

    g = sub.add_parser("gui", help="open the desktop application (live analyzer + measurement)")
    g.add_argument("--port", type=int, default=0, help="local port (default: automatic)")
    g.add_argument("--data-dir", help="where runs and reports are stored (default ~/AcoustiScore)")
    g.add_argument("--no-window", action="store_true", help="use the web browser instead of a native window")
    g.set_defaults(func=cmd_gui)

    sub.add_parser("devices", help="list audio devices").set_defaults(func=cmd_devices)
    sub.add_parser("profiles", help="list simulation profiles").set_defaults(func=cmd_profiles)

    rp = sub.add_parser("repeatability", help="response variation across repeated sessions")
    rp.add_argument("--inputs", nargs="+", required=True, help="two or more session directories")
    rp.set_defaults(func=cmd_repeatability)

    b = sub.add_parser("baseline", help="interface distortion floor from a session's loopback channel")
    b.add_argument("--input", required=True)
    b.set_defaults(func=cmd_baseline)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (FileNotFoundError, KeyError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
