# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Session-scoped fixtures: simulated measurements are computed once."""

from __future__ import annotations

import pytest
from helpers import make_session, nonlinear_ideal

from acoustiscore.analysis import analyze_session
from acoustiscore.workflow import evaluate

ANGLES = (0.0, 30.0, 60.0)


@pytest.fixture(scope="session")
def ideal_session():
    return make_session("ideal")


@pytest.fixture(scope="session")
def ideal_analysis(ideal_session):
    return analyze_session(ideal_session)


@pytest.fixture(scope="session")
def bookshelf_session():
    return make_session("bookshelf", angles=ANGLES)


@pytest.fixture(scope="session")
def bookshelf_eval(bookshelf_session):
    return evaluate(bookshelf_session)


@pytest.fixture(scope="session")
def nonlinear_session():
    return make_session(nonlinear_ideal(), levels=(-20.0, -10.0), nearfield=False)


@pytest.fixture(scope="session")
def evaluations():
    """One evaluation per profile, for ranking tests."""
    return {
        name: evaluate(make_session(name, angles=ANGLES))
        for name in ("ideal", "bookshelf", "fullrange", "budget")
    }


class GuiServer:
    """A running local interface server (daemon threads: no teardown needed)."""

    def __init__(self, httpd, state):
        import threading

        self.httpd, self.state, self.token = httpd, state, state.token
        self.port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def request(self, method, path, body=None, token=True, host=None):
        import http.client
        import json

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        data = None
        if body is not None:
            data = json.dumps(body)
            headers["Content-Type"] = "application/json"
        if token and method == "POST":
            headers["X-Token"] = self.token
        conn.request(method, path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = raw
        return resp.status, parsed


@pytest.fixture(scope="session")
def gui_server():
    import tempfile
    from pathlib import Path

    from acoustiscore.gui.server import create_server

    httpd, state = create_server(data_dir=Path(tempfile.mkdtemp(prefix="acoustiscore_test_")))
    return GuiServer(httpd, state)
