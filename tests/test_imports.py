# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Every module must import on its own in a fresh interpreter (no circular imports)."""

import pkgutil
import subprocess
import sys

import pytest

import acoustiscore

MODULES = sorted(
    m.name
    for m in pkgutil.walk_packages(acoustiscore.__path__, prefix="acoustiscore.")
    if not m.name.endswith("__main__")
)


@pytest.mark.parametrize("name", MODULES)
def test_module_imports_in_isolation(name):
    result = subprocess.run(
        [sys.executable, "-c", f"import {name}"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr[-500:]
