# Limitations and error sources

## Room
* **Gating** removes reflections but sets the lowest valid frequency, `f_min ≈ 1/T_gate`
  (e.g. 290 Hz with a 3.4 ms gate). Raise the speaker and microphone, or measure outdoors, for lower `f_min`.
* Reflections arriving *inside* the gate (e.g. a very close boundary) are not removed. The reflection
  detector uses a −20 dB threshold and a 1 ms minimum gap; a weak or very early reflection can be missed.
  `--gate-ms` overrides detection.
* Bass below `f_min` uses a near-field splice (confidence 0.85) or an in-room long-window fallback (0.4).
* Decay longer than the gate is invisible in the waterfall.

## Microphone
* Calibration accuracy degrades above ~10 kHz and with off-axis incidence; point the mic at the speaker
  (on-axis) or follow the manufacturer's orientation. Without a calibration file the score
  carries a larger uncertainty and the report says so.
* `Sens Factor` in the file is stored but **never used implicitly**: its convention depends on the
  microphone and interface. Absolute SPL needs `--spl-offset` from a calibrator (see `validation.md`).
* Excess phase assumes a minimum-phase microphone.

## Position and environment
* Distance error of 1 cm at 1 m changes level by ≈ 0.09 dB and shifts the gate; angle errors change
  the HF response. Repeat with re-positioning to measure repeatability (`acoustiscore repeatability`).
* **Temperature**: the speed of sound changes ≈ 0.17 %/°C, shifting delays (and the distance estimate)
  and slightly `f_min`.
* SPL is reported at the measurement distance as a *sine-equivalent* level; it is never extrapolated to 1 m.

## Level, amplifier and interface
* THD at high SPL may come from the amplifier, the DAC/ADC or the microphone preamp. Run
  `acoustiscore baseline` (loopback THD floor) and compare. With the synthetic data the method floor
  is about −67 to −77 dB (it includes sweep-edge artefacts): lower distortion cannot be measured.
* Thermal compression and power limiting change the response with level: compare the levels.
* A noisy room limits low-level distortion data. Values within 6 dB of the noise floor are flagged as upper bounds.

## Method
* A sweep gives THD, not a rigorous THD+N: our THD+N is an approximation (idle noise).
* Harmonics `n·f > f_end` are not excited; the distortion band stops at 4 kHz so H2–H5 stay valid.
* Group delay and excess phase are unreliable where the magnitude is near zero (nulls) or below `f_min`.
* Directivity uses horizontal angles only; it is not CTA-2034.
* Impedance/Thiele–Small is a library API in v0.1 and is not wired to the CLI.

## Desktop application and plug-in
* The interface was verified against a fake DOM and the local API, but **not rendered in a real browser or
  window**; the `.exe`/`.app` are built by CI and **not tested by the author**. See `desktop_app.md`.
* Live levels are *uncalibrated dBFS* unless you enter an SPL offset; bands narrower than four FFT bins under-read
  tones (shown on screen).
* The JUCE plug-in is an analyzer only; its JUCE layer is **not compiled** here (its DSP core is tested).
  Distributing a JUCE binary requires complying with JUCE's AGPLv3/commercial license.

## Software status
* The **hardware backend has not been exercised on physical hardware** in this project. It is thin and
  guarded, but validate it with the loopback procedure first.
* The scoring **thresholds are placeholders** (see `scoring.md`): scores are comparable between runs of the
  same configuration, not calibrated against listening tests.
* The simulation validates the algorithms against known truth; it cannot validate the thresholds, the
  hardware path or the real-room behaviour.
