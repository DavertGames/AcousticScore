# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2026
"""The C++ spectrum core of the plugin must agree with the Python analyzer."""

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from acoustiscore.gui.analyzer import Settings, SpectrumAnalyzer

CORE = Path(__file__).resolve().parents[1] / "plugin" / "core"
COMPILER = shutil.which("g++") or shutil.which("clang++") or shutil.which("c++")
pytestmark = pytest.mark.skipif(COMPILER is None, reason="no C++ compiler available")


def build(tmp_dir: Path, source: str) -> Path:
    exe = tmp_dir / source.replace(".cpp", "")
    cmd = [COMPILER, "-std=c++17", "-O2", "-Wall", "-Wextra", "-pedantic", str(CORE / source), "-o", str(exe)]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr[-1500:]
    assert result.stderr == "", "the core must compile without warnings"
    return exe


def test_cpp_self_tests_pass(tmp_path):
    out = subprocess.run([str(build(tmp_path, "test_core.cpp"))], capture_output=True, text=True, check=False)
    assert out.returncode == 0 and "all core tests passed" in out.stdout, out.stdout


MODES = [(3, "1/3"), (6, "1/6"), (12, "1/12")]
CASES = [(bands, mode, fft) for bands, mode in MODES for fft in (8192, 16384)]


@pytest.mark.parametrize("bands,mode,fft", CASES)
def test_cpp_core_matches_the_python_analyzer(tmp_path, bands, mode, fft):
    exe = build(tmp_path, "core_cli.cpp")
    fs = 48_000
    rng = np.random.default_rng(7)
    t = np.arange(fft) / fs
    x = (0.3 * np.sin(2 * np.pi * 440 * t) + 0.1 * np.sin(2 * np.pi * 3150 * t + 1.0)
         + 0.05 * rng.standard_normal(fft)).astype(np.float32)
    out = subprocess.run([str(exe), str(fs), str(fft), str(bands)], input=x.tobytes(), capture_output=True,
                         check=False)
    assert out.returncode == 0, out.stderr
    rows = [line.split() for line in out.stdout.decode().splitlines()]
    meters = [r for r in rows if r[0] == "meters"][0]
    table = np.array([[float(v) for v in r] for r in rows if r[0] != "meters"])

    analyzer = SpectrumAnalyzer(fs, Settings(mode=mode, fft_size=fft, averaging="fast"))
    frame = analyzer.process(x.astype(np.float64), 0.03)
    assert len(table) == len(analyzer.centres)
    assert np.allclose(table[:, 0], analyzer.centres, rtol=1e-6)  # the CLI prints 6 decimals
    # The Python frame is rounded to 0.1 dB, hence the 0.06 dB tolerance.
    assert np.max(np.abs(table[:, 1] - np.array(frame["bands"]))) < 0.06
    assert abs(float(meters[1]) - frame["peak_dbfs"]) < 0.06
    assert abs(float(meters[2]) - frame["rms_dbfs"]) < 0.06
    assert float(meters[3]) == pytest.approx(analyzer.resolved_from_hz, rel=1e-6)
