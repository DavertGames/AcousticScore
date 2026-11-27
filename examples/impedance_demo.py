# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Estimate Thiele-Small parameters from a (synthetic) impedance curve.

With real hardware, build Z(f) from two deconvolved voltage transfer functions with
``impedance_from_transfers`` (see docs/methodology.md, section 11, and the SAFETY notes).
"""

from __future__ import annotations

import numpy as np

from acoustiscore.analysis.impedance import (
    divider_design,
    driver_impedance,
    estimate_thiele_small,
)


def main() -> None:
    f = np.linspace(5.0, 20_000.0, 200_000)
    z = driver_impedance(f, re=6.0, le_h=0.4e-3, fs_hz=55.0, qms=4.5, qes=0.55)
    est = estimate_thiele_small(f, z)
    print(f"Fs  {est.fs_hz:.1f} Hz (true 55.0)")
    print(f"Re  {est.re_ohm:.2f} ohm (true 6.00)")
    print(f"Qms {est.qms:.2f} (true 4.50), Qes {est.qes:.3f} (true 0.550), Qts {est.qts:.3f}")
    print(f"Le  {est.le_mh:.2f} mH (true 0.40)")
    print("Divider for a 20 V amplifier peak into a 2 V interface:",
          divider_design(20.0, 2.0, speaker_ohm=4.0, r_shunt_ohm=1.0))


if __name__ == "__main__":
    main()
