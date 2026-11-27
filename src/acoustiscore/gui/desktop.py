# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""Entry point of the desktop application (``acoustiscore-gui`` / ``acoustiscore gui``)."""

from __future__ import annotations

import argparse
import threading
import time
import webbrowser
from pathlib import Path

from .. import __version__
from . import APP_NAME, CREDIT
from .server import create_server

PREFERRED_PORT = 47651  # stable origin: the interface remembers its settings between runs

WINDOW_TITLE = f"{APP_NAME} - {CREDIT}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="acoustiscore-gui", description=f"{APP_NAME} desktop application")
    p.add_argument("--port", type=int, default=0, help="local port (default: a free one)")
    p.add_argument("--data-dir", type=Path, help="where runs/reports are stored (default ~/AcoustiScore)")
    p.add_argument("--no-window", action="store_true",
                   help="do not open a native window: use the default web browser instead")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        httpd, state = create_server(port=args.port or PREFERRED_PORT, data_dir=args.data_dir)
    except OSError:  # preferred port busy: let the system choose
        httpd, state = create_server(port=0, data_dir=args.data_dir)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"{APP_NAME} {__version__} - {CREDIT}\nInterface: {url}")
    try:
        if args.no_window:
            raise ImportError("native window disabled")
        import webview  # pywebview: native window (WebView2 / WKWebView / GTK / Qt)

        webview.create_window(WINDOW_TITLE, url, width=1380, height=880, min_size=(1100, 720),
                              background_color="#080c18")
        webview.start()
    except Exception as exc:  # no pywebview, or no GUI toolkit available: fall back to the browser
        if not args.no_window:
            print(f"Native window unavailable ({exc.__class__.__name__}); opening your browser.")
        webbrowser.open(url)
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
    finally:
        state.shutdown()
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
