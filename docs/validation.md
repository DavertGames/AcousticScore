# Calibration and validation procedure

Follow this once per setup. Record every number; do not assume them.

## 0. Safety
Never connect an amplifier output directly to a sound card. Keep the first sweep at a low level
(−40 dBFS) and increase gradually. Use the divider helper (`analysis/impedance.py::divider_design`) for
any electrical measurement.

## 1. Interface check (loopback)
1. Connect the interface output to an input with a short line-level cable.
2. Run a session with `--loopback-channel N`. Check that the loopback IR is a clean impulse and note the
   latency (it must be stable between runs).
3. `acoustiscore baseline --input RUN` prints the distortion floor of the DAC→ADC path. Distortion
   measured on a speaker near that floor is not trustworthy.

## 2. Microphone and SPL calibration
* Use the manufacturer calibration file (`freq  dB  [phase]`, header lines allowed).
* **Absolute SPL** (optional): put a 94 dB SPL @ 1 kHz calibrator on the microphone, record 10 s and compute
  the digital RMS `r` (full scale = 1.0). Then `spl_offset_db = 94 − 20·log10(r)`; pass it as `--spl-offset`.
  Record the calibrator class/tolerance; it limits the absolute accuracy.

## 3. Noise floor
Record 10 s of idle noise (the tool records 3 s by default). Require the idle level to be at least 20 dB
below the lowest sweep level at 1 kHz; the pre-measurement checks warn below 30 dB SNR and fail below 15 dB.
These limits are engineering defaults; adjust them to your interface.

## 4. Repeatability
1. Measure the same speaker **5 times without moving anything**: this gives the electronic/noise repeatability.
2. Measure **5 times re-placing the microphone** (and the speaker): this gives the setup repeatability.
3. `acoustiscore repeatability --inputs run_a run_b ...` prints the mean/max standard deviation (dB) across
   the valid band. Feed the mean into `acoustiscore report --repeatability-db X`: it replaces the default σ in
   the uncertainty computation.
   (The simulation gives ≈ 0 dB because it cannot model re-positioning.)

## 5. Reference speaker
Measure a speaker for which trusted third-party data exist (e.g. a published anechoic/spinorama curve).
Compare the on-axis response over the valid band and record the residual: that residual **is** your measured
accuracy. This project does not claim a number for it.

## 6. Level linearity
Measure at ≥ 3 levels. For a polynomial nonlinearity, H2 should rise ≈ 1 dB per dB of drive and H3
≈ 2 dB per dB. Strong deviations indicate compression/limiting or a measurement problem.

## 7. Results with the simulator (ground truth known)
Produced by the test-suite (`pytest`) and `scripts/make_examples.py` with the library versions listed in
the README:

| Quantity | Result |
|---|---|
| Sweep ⊛ inverse filter flatness | ±0.1 dB, 50 Hz–15 kHz (±0.003 dB measured) |
| Frequency response, anechoic (25 ms gate) | ≤ 0.12 dB error from 100 Hz to 15 kHz; ≤ 0.42 dB from 60 to 100 Hz |
| Frequency response, in-room (3.4 ms gate, f_min 292 Hz) | 0.26 dB RMS, 1.2 dB max error above 1.2·f_min |
| First reflection (floor bounce, truth 3.6 ms) | 3.62 ms detected |
| Loopback latency / distance | within 0.2 ms / 1.5 cm |
| H2, H3 vs closed form (100 Hz–1.6 kHz) | ≤ 0.2 dB / ≤ 0.11 dB |
| Near-field splice vs truth (25–400 Hz) | ≤ 0.35 dB |
| Ported B4 alignment at 52 Hz | f₋₃ recovered at 52.8 Hz |
| Excess group delay of an all-pass (Q = 2, 2 kHz) | within 35 % of the analytic `4Q/ω0` (test tolerance) |

These are *starting targets* for the test-suite, not guarantees for real rooms.
