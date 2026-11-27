# AcoustiScore

**Measure, score, and improve your loudspeaker with DSP.**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![CI](https://github.com/DavertGames/acoustiscore/actions/workflows/ci.yml/badge.svg)](https://github.com/DavertGames/acoustiscore/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-0.2.0-orange.svg)](CHANGELOG.md)

AcoustiScore measures a loudspeaker with a swept sine, a USB audio interface and a calibrated
microphone in an **ordinary (non-anechoic) room**, computes a transparent **0-100 score**, and writes a
report that answers two questions: *why this score?* and *what is still missing?* — with the observation,
the likely physical cause, a concrete fix and the estimated score gain for each problem.

It runs end to end **without any hardware** using a virtual loudspeaker with a known response, so you can try
it in minutes.

| Frequency response (gated, near-field spliced bass) | Harmonic distortion from one sweep |
|---|---|
| ![Frequency response](docs/images/frequency_response.png) | ![Distortion](docs/images/distortion.png) |
| **Waterfall / CSD** (simulated small full-range driver) | **Score by category** (simulated budget speaker) |
| ![Waterfall](docs/images/waterfall.png) | ![Scores](docs/images/scores_budget.png) |

> Objective measurement score ≠ perceived quality. The score is computed from measured quantities and
> configurable thresholds. **All default thresholds are placeholders** (see [Limitations](#honest-limitations)).

## Why it matters

Loudspeaker quality is usually judged by ear or by a single frequency-response curve. Real measurements in
a living room are contaminated by reflections, the microphone is not flat, bass cannot be measured with a
short gate, and distortion depends on level. AcoustiScore handles those problems explicitly, states the
**validity range and uncertainty of every number**, and turns the data into prioritised, actionable advice.

## Desktop app (v0.2): live spectrum + measurement, no terminal needed

```bash
pip install -e ".[gui]"
acoustiscore gui
```

A professional dark interface with a **real-time spectrum analyzer** (1/3 to 1/48 octave, spectrogram, peak hold,
A/C weighting, meters), **audio input selection** (device, channel, sample rate) and a *Measure & score* tab.
It shows *Made by David García (DavertBlaze) · Medellín, Colombia · 2026*.
Windows `.exe` and macOS `.app` are built by GitHub Actions (*Actions → Build desktop apps*); a JUCE
**VST3/AU/Standalone** real-time analyzer lives in [`plugin/`](plugin/). Details, safety rules and what has *not*
been verified yet: [`docs/desktop_app.md`](docs/desktop_app.md), [`plugin/README.md`](plugin/README.md).

## Quick start (3 commands, no hardware)

```bash
pip install -e ".[pdf]"                                   # numpy, scipy, matplotlib, pyyaml (+ ReportLab for PDF)
acoustiscore simulate --profile budget --format both      # sweeps, analysis, score, report
python -c "import webbrowser; webbrowser.open('runs/sim_budget/report.html')"
```

Profiles: `ideal`, `bookshelf`, `fullrange`, `budget` (`acoustiscore profiles`). The same pipeline runs on real
data; ready-made outputs are in [`reports/`](reports/) and a sample session in [`data/`](data/).

### With real hardware

```bash
pip install -e ".[hardware,pdf]"          # needs PortAudio (Linux: sudo apt install libportaudio2)
acoustiscore devices
acoustiscore measure --mic-cal umik.txt --device 3 --loopback-channel 2 \
    --nearfield --spl-offset 120.5 --angles 0 30 60 --out runs/my_speaker
acoustiscore report --input runs/my_speaker --format both
```

> **Safety:** never connect an amplifier output directly to a sound card. Start at a low level.
> The hardware backend has not been exercised on physical hardware in this project's CI: run the loopback
> checks in [`docs/validation.md`](docs/validation.md) first.

## What it does

| Stage | Method |
|---|---|
| Stimulus | Synchronized logarithmic sweep (Farina) 20 Hz–20 kHz, fades, inverse filter |
| Capture | Synchronized play/record, optional loopback, clipping/headroom/noise/SNR checks |
| Impulse response | Deconvolution with the inverse filter |
| Room | **Time gating** at the first reflection; the minimum reliable frequency `f_min ≈ 1/T` is reported and masked |
| Response | Microphone calibration, magnitude and phase, 1/3, 1/6, 1/12-octave smoothing |
| Phase | Group delay and **excess** group delay (minimum phase removed via the cepstrum) |
| Distortion | H2–H5 separated in time from one sweep, THD vs frequency at several levels, approximate THD+N |
| Decay | Waterfall/CSD and an excess-ringing metric |
| Bass | Near-field splice (otherwise flagged low confidence) |
| Optional | Directivity from multi-angle data; impedance and Thiele–Small (library API) |

### Architecture and data flow

```mermaid
flowchart LR
    S[signals<br/>sweep + inverse] --> C[capture<br/>AudioBackend]
    SIM[simulation<br/>virtual speaker] -. same interface .-> C
    C --> SES[(session<br/>meta.json + WAV)]
    SES --> A[analysis<br/>IR, gate, FR, phase,<br/>THD, CSD, splice]
    A --> SC[scoring<br/>metrics, weights,<br/>uncertainty]
    SC --> D[diagnosis +<br/>what-if]
    D --> R[report<br/>HTML / PDF]
    Y[(YAML weights)] --> SC
```

More detail: [`docs/architecture.md`](docs/architecture.md).

## Scoring in one table

Weights and thresholds are configurable (`--weights my.yaml`). Missing categories are dropped and the rest
renormalised; the report shows coverage, confidence and a Monte-Carlo uncertainty.

| Category | Default weight | Metric |
|---|---|---|
| Flatness | 25 % | σ (dB) of the 1/6-oct response, 100 Hz–10 kHz |
| Extension | 15 % | −3 dB / −6 dB points, bass and treble |
| Distortion | 20 % | Order-weighted THD per level (H2–H5) |
| Phase / group delay | 10 % | Excess group delay vs an audibility curve, excess phase |
| Resonances / decay | 15 % | Peak prominence over a 1-oct baseline, excess ringing (CSD) |
| Directivity | 15 % | DI smoothness and off-axis irregularity (≥ 3 angles) |

Every threshold carries a provenance label (`sourced`, `derived`, `placeholder`) that is printed in the
report. Formulas: [`docs/scoring.md`](docs/scoring.md). Whether Olive's (Harman) preference model applies:
[`docs/olive.md`](docs/olive.md) (short answer: not fully; v0.1 reports applicability, not a preference).

## Example result (simulation, `acoustiscore simulate`)

| Profile | Score | Flatness | Extension | Distortion | Phase | Resonances | Directivity |
|---|---|---|---|---|---|---|---|
| `ideal` | 99.4 ± 0.0 | 100 | 100 | 97 | 100 | 100 | 100 |
| `bookshelf` | 93.8 ± 0.1 | 100 | 97 | 80 | 90 | 95 | 100 |
| `fullrange` | 76.5 ± 0.8 | 89 | 44 | 61 | 99 | 86 | 84 |
| `budget` | 59.3 ± 0.8 | 49 | 48 | 39 | 85 | 76 | 80 |

These show that the pipeline separates a good from a bad *simulated* speaker and recovers the known response
(see validation numbers in [`docs/validation.md`](docs/validation.md)); they do **not** validate the
thresholds against listeners.

Excerpt of the `budget` report ([full HTML](reports/example_budget/report.html) ·
[PDF](reports/example_budget/report.pdf)):

```text
AcoustiScore: 59.3 / 100 (+/- 0.8) - Poor
  coverage 100%, confidence 79%, gate 3.4 ms (f_min 292 Hz), SNR 48 dB

Top improvements (estimated gain):
  + 4.1  [high] Broad peak near 375 Hz
  + 3.3  [high] Broad dip near 3134 Hz
  + 2.3  [high] Distortion at 99 dB SPL
  + 2.3  [medium] Treble extension limited
  Combined EQ suggestion: about +15.0 points

Broad peak near 375 Hz
  observed : +4.3 dB peak (about 1.0 octave wide) relative to the 100-10000 Hz mean
  cause    : baffle-step transition, cabinet/panel resonance or a box mode
  fix      : parametric EQ, peaking 375 Hz, -4.3 dB, Q 1.4; add internal damping, brace panels
  gain     : +4.1 points (computed: EQ applied to the response and the whole score recomputed)

Distortion at 99 dB SPL
  gain     : +2.3 points (assumed: harmonics below 855 Hz reduced by 6 dB)
```

Gains are **computed** (EQ re-applied, score recomputed) when EQ can do the job and **assumed** (and labelled
so) when only a physical change can.

## Honest limitations

* **Thresholds and weights are placeholders**, not calibrated against listening tests. Scores are comparable
  between runs with the same configuration; they are not a verdict.
* **Room:** the gate limits the valid range to `f ≳ 1/T_gate` (≈ 290 Hz in the typical example). Bass needs a
  near-field sweep; decay longer than the gate cannot be seen.
* **Microphone/SPL:** calibration accuracy degrades above ~10 kHz; absolute SPL needs a calibrator.
* **Distortion:** the sweep gives THD, not a rigorous THD+N; amplifier/interface distortion adds to it
  (`acoustiscore baseline`).
* **Preference:** no preference estimate (Olive/Harman) because the CTA-2034 data set is not measured.
* **Not validated on hardware yet** (the simulator validates the algorithms against known truth only), and
  Bluetooth speakers are out of scope.

Full list: [`docs/limitations.md`](docs/limitations.md).

## Roadmap

- [ ] Validate the PortAudio backend, the desktop builds and the JUCE layer on real machines
- [ ] Publish a reference-speaker comparison (accuracy against trusted third-party data)
- [ ] CLI for impedance / Thiele–Small (voltage method)
- [ ] Import CTA-2034 / spinorama data; quantify the horizontal-only PIR approximation error
- [ ] Stepped-sine THD+N; temperature compensation
- [ ] Derive thresholds empirically from a measured dataset (`provenance: derived`)

## Repository layout

```text
src/acoustiscore/   signals, simulation, capture, analysis, scoring, report, cli, gui (desktop app)
plugin/             JUCE real-time analyzer plug-in (+ C++ core tested against Python)
packaging/          PyInstaller spec, icons, installer and build scripts for the .exe / .app
tests/              pytest suite using synthetic data with a known response
examples/           demo scripts and a notebook (all in simulation mode)
docs/               methodology, scoring, olive, limitations, validation, design decisions, references
data/               sample calibration file and a small sample session
reports/            example HTML/PDF reports
scripts/            make_examples.py regenerates data, reports and images
```

Tests: `pip install -e ".[dev]" && pytest` (about a minute). The suite recovers the response, delay, harmonic
distortion and extension of simulated speakers within stated tolerances. Developed and run with Python 3.12,
NumPy 2.5, SciPy 1.18 and Matplotlib 3.11; CI also targets Python 3.11.

## About the author

**David García (DavertBlaze)** — Medellín, Colombia, 2024. Interested in DSP, electroacoustics and
measurement-driven design.

* GitHub: [github.com/DavertGames](https://github.com/DavertGames)
* LinkedIn: [linkedin.com/in/your-profile](https://www.linkedin.com/in/your-profile) *(replace with your profile URL)*

## License

MIT © 2024 David García (DavertBlaze). See [LICENSE](LICENSE).
