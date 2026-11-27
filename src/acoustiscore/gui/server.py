# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Local HTTP server (standard library only) behind the desktop interface.

Security model: the server binds to 127.0.0.1 only, rejects requests whose
``Host`` header is not the loopback address it listens on (DNS rebinding) and
requires a random per-run token on every state-changing request, so a web page
open in another tab cannot start a measurement or change the audio device.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .. import __version__
from . import APP_NAME, CREDIT, TAGLINE
from .analyzer import FFT_SIZES, MODES, SpectrumAnalyzer
from .inputs import InputSource, list_devices, open_input
from .measure_job import MeasureJob, validate_params

STATIC_DIR = Path(__file__).parent / "static"
STATIC_FILES = {"index.html": "text/html; charset=utf-8", "app.js": "text/javascript; charset=utf-8",
                "viz.js": "text/javascript; charset=utf-8", "app.css": "text/css; charset=utf-8",
                "favicon.svg": "image/svg+xml"}
RUN_RE = re.compile(r"^run_\d{8}_\d{6}$")
RUN_FILES = {"report.html": "text/html; charset=utf-8", "report.pdf": "application/pdf"}
MAX_BODY = 1_000_000
FRAME_INTERVAL = 1.0 / 30.0


def default_data_dir() -> Path:
    return Path(os.environ.get("ACOUSTISCORE_HOME", str(Path.home() / "AcoustiScore")))


class AppState:
    """Everything the interface can see and change."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.runs_dir = self.data_dir / "runs"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe(16)
        self.analyzer = SpectrumAnalyzer(48_000)
        self.input: InputSource | None = None
        self.input_info: dict[str, Any] = {}
        self.lock = threading.RLock()
        self.cond = threading.Condition()
        self.frame_seq = 0
        self.latest_frame: dict[str, Any] | None = None
        self.axis_version = 1
        self.job: MeasureJob | None = None
        self.last_error: str | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # -- analyzer loop -------------------------------------------------------- #
    def _loop(self) -> None:
        last = time.perf_counter()
        while not self._stop.wait(FRAME_INTERVAL):
            now = time.perf_counter()
            dt, last = now - last, now
            with self.lock:
                src = self.input
                if src is None:
                    continue
                try:
                    samples = src.latest(self.analyzer.settings.fft_size)
                    frame = self.analyzer.process(samples, dt)
                except Exception as exc:  # keep the loop alive; the UI shows the message
                    self.last_error = f"{exc.__class__.__name__}: {exc}"
                    continue
            frame["t"] = round(time.time(), 3)
            with self.cond:
                self.latest_frame = frame
                self.frame_seq += 1
                self.cond.notify_all()

    # -- input control ---------------------------------------------------------- #
    def axis(self) -> dict[str, Any]:
        a = self.analyzer
        return {"version": self.axis_version, "mode": a.settings.mode,
                "centres": [round(float(c), 2) for c in a.centres],
                "resolved_from_hz": round(a.resolved_from_hz, 1),
                "fft_size": a.settings.fft_size, "fs": a.fs}

    def start_input(self, device_id: str, channel: int, fs: int) -> None:
        self.stop_input()
        src = open_input(device_id, channel, fs)
        src.start()  # may raise: the caller reports it
        with self.lock:
            self.analyzer.set_sample_rate(src.fs)
            self.analyzer.reset_peaks()
            self.analyzer.reset_average()
            self.input = src
            self.input_info = {"device": device_id, "channel": channel, "fs": src.fs, "name": src.name}
            self.axis_version += 1
            self.last_error = None

    def stop_input(self) -> None:
        with self.lock:
            src, self.input, self.input_info = self.input, None, {}
        if src is not None:
            src.stop()

    def configure(self, changes: dict[str, Any]) -> None:
        with self.lock:
            if changes.pop("reset_peaks", False):
                self.analyzer.reset_peaks()
            if changes.pop("reset_average", False):
                self.analyzer.reset_average()
            allowed = {k: v for k, v in changes.items() if k in self.analyzer.settings.__dict__}
            if "fft_size" in allowed:
                allowed["fft_size"] = int(allowed["fft_size"])
            for key in ("tilt_db_per_oct", "spl_offset_db"):
                if key in allowed and allowed[key] in ("", None):
                    allowed[key] = None if key == "spl_offset_db" else 0.0
                elif key in allowed:
                    allowed[key] = float(allowed[key])
            if self.analyzer.configure(**allowed) or "fft_size" in allowed:
                self.axis_version += 1

    def snapshot(self) -> dict[str, Any]:
        inputs, outputs, error = list_devices()
        with self.lock:
            return {
                "app": APP_NAME, "version": __version__, "credit": CREDIT, "tagline": TAGLINE,
                "inputs": [d.to_dict() for d in inputs], "outputs": [d.to_dict() for d in outputs],
                "audio_error": error, "running": self.input is not None, "input": self.input_info,
                "settings": dict(self.analyzer.settings.__dict__), "axis": self.axis(),
                "modes": list(MODES), "fft_sizes": list(FFT_SIZES), "error": self.last_error,
                "data_dir": str(self.data_dir),
            }

    # -- measurement ---------------------------------------------------------- #
    def start_measure(self, raw: dict[str, Any]) -> None:
        if self.job is not None and self.job.state in ("running", "waiting"):
            raise ValueError("a measurement is already running")
        params = validate_params(raw)
        self.stop_input()  # never keep the live stream open on the device being measured
        self.job = MeasureJob(params, self.runs_dir)
        self.job.start()

    def shutdown(self) -> None:
        self._stop.set()
        self.stop_input()
        if self.job is not None:
            self.job.cancel()
        with self.cond:
            self.cond.notify_all()


class Handler(BaseHTTPRequestHandler):
    server_version = "AcoustiScore"
    protocol_version = "HTTP/1.0"  # one response per connection: simplest for SSE

    @property
    def state(self) -> AppState:
        return self.server.state  # type: ignore[attr-defined, no-any-return]

    def log_message(self, fmt: str, *args: Any) -> None:  # silence the default stderr log
        return

    # -- helpers --------------------------------------------------------------- #
    def _host_ok(self) -> bool:
        port = self.server.server_address[1]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _send(self, code: int, body: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj: Any, code: int = 200) -> None:
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json")

    def _error(self, code: int, message: str) -> None:
        self._json({"error": message}, code)

    # -- GET --------------------------------------------------------------------- #
    def do_GET(self) -> None:
        if not self._host_ok():
            return self._error(403, "bad host")
        path, _, query = self.path.partition("?")
        if path in ("/", "/index.html"):
            html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
            return self._send(200, html.replace("__TOKEN__", self.state.token).encode("utf-8"),
                              STATIC_FILES["index.html"])
        name = path.lstrip("/")
        if name in STATIC_FILES and name != "index.html":
            return self._send(200, (STATIC_DIR / name).read_bytes(), STATIC_FILES[name])
        if path == "/api/state":
            return self._json(self.state.snapshot())
        if path == "/api/stream":
            return self._stream(query)
        if path == "/api/measure/status":
            job = self.state.job
            return self._json(job.snapshot() if job else {"state": "idle", "log": [], "result": None,
                                                         "error": None, "waiting": None})
        m = re.fullmatch(r"/runs/([^/]+)/([^/]+)", path)
        if m and RUN_RE.match(m.group(1)) and m.group(2) in RUN_FILES:
            f = self.state.runs_dir / m.group(1) / m.group(2)
            if f.is_file():
                return self._send(200, f.read_bytes(), RUN_FILES[m.group(2)])
        return self._error(404, "not found")

    def _stream(self, query: str) -> None:
        if f"token={self.state.token}" not in query:
            return self._error(403, "bad token")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        st = self.state
        last_seq, last_axis = -1, -1
        try:
            while not st._stop.is_set():
                with st.cond:
                    st.cond.wait_for(lambda: st.frame_seq != last_seq or st._stop.is_set(), timeout=1.0)
                    seq, frame = st.frame_seq, st.latest_frame
                if seq == last_seq or frame is None:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                last_seq = seq
                if st.axis_version != last_axis:
                    last_axis = st.axis_version
                    self.wfile.write(b"event: axis\ndata: " + json.dumps(st.axis()).encode() + b"\n\n")
                self.wfile.write(b"data: " + json.dumps(frame).encode() + b"\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return

    # -- POST -------------------------------------------------------------------- #
    def do_POST(self) -> None:
        if not self._host_ok():
            return self._error(403, "bad host")
        if not secrets.compare_digest(self.headers.get("X-Token", ""), self.state.token):
            return self._error(403, "bad token")
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > MAX_BODY:
            return self._error(413, "request too large")
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("JSON object expected")
            self._route_post(self.path, body)
        except (ValueError, KeyError, TypeError) as exc:
            self._error(400, str(exc))
        except Exception as exc:  # e.g. PortAudio errors when opening a device
            self._error(500, f"{exc.__class__.__name__}: {exc}")

    def _route_post(self, path: str, body: dict[str, Any]) -> None:
        st = self.state
        if path == "/api/input":
            st.start_input(str(body["device"]), int(body.get("channel", 1)), int(body.get("fs", 48_000)))
            return self._json(st.snapshot())
        if path == "/api/input/stop":
            st.stop_input()
            return self._json(st.snapshot())
        if path == "/api/settings":
            st.configure(dict(body))
            return self._json(st.snapshot())
        if path == "/api/measure/start":
            st.start_measure(body)
            return self._json({"ok": True})
        if path in ("/api/measure/continue", "/api/measure/cancel"):
            if st.job is None:
                raise ValueError("no measurement")
            (st.job.proceed if path.endswith("continue") else st.job.cancel)()
            return self._json({"ok": True})
        if path == "/api/open":
            url = str(body.get("url", ""))
            m = re.fullmatch(r"/runs/([^/]+)/([^/]+)", url)
            if not (m and RUN_RE.match(m.group(1)) and m.group(2) in RUN_FILES):
                raise ValueError("invalid report url")
            port = self.server.server_address[1]
            webbrowser.open(f"http://127.0.0.1:{port}{url}")
            return self._json({"ok": True})
        return self._error(404, "not found")


def create_server(host: str = "127.0.0.1", port: int = 0, data_dir: Path | None = None
                  ) -> tuple[ThreadingHTTPServer, AppState]:
    """Create the server (not yet serving). ``port=0`` picks a free port."""
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("the interface only listens on the loopback address")
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    state = AppState(data_dir)
    httpd.state = state  # type: ignore[attr-defined]
    return httpd, state
