# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026

### Added
- **Desktop application** (`acoustiscore gui` / `acoustiscore-gui`): professional dark interface with a
  real-time spectrum analyzer (FFT, 1/3 to 1/48 octave, spectrogram, peak hold, A/C weighting, level meters),
  audio **input device, channel and sample-rate selection**, simulated demo microphones, and a *Measure & score*
  tab that runs the whole pipeline and shows the score, categories and prioritised fixes. Credit line
  "Made by David García (DavertBlaze) · Medellín, Colombia · 2026".
- Local engine server (standard library only) protected by a per-run token and loopback `Host` check.
- Packaging: PyInstaller spec, icons, Inno Setup script, build scripts and a GitHub Actions workflow that builds
  `AcoustiScore.exe` (Windows) and `AcoustiScore.app` / `.dmg` (macOS).
- **AcoustiScore RTA plug-in** (`plugin/`, JUCE: VST3 / AU / Standalone): real-time analyzer with a dependency-free
  C++ DSP core verified against the Python analyzer.
- JavaScript tests (node) and C++ core tests wired into the pytest suite.

### Changed
- `HardwareBackend` accepts an `(input, output)` device pair.
- `GateConfig` moved to `acoustiscore.config` (still re-exported by `acoustiscore.analysis`).

### Known limitations
- The interface was not rendered in a real browser/window and the binaries and the JUCE layer of the plug-in were
  not built where this release was prepared (see `docs/desktop_app.md` and `plugin/README.md`).

## [0.1.0] - 2024

First public release.

### Added
- Synchronized logarithmic sweep generation and Farina inverse filter.
- Simulation mode: virtual loudspeaker (Hammerstein nonlinearity), room (reflections and diffuse
  tail), microphone and four profiles (`ideal`, `bookshelf`, `fullrange`, `budget`).
- Capture layer with a backend protocol, simulation and (untested on hardware) PortAudio backends,
  pre-measurement validation (clipping, headroom, noise floor, SNR, loopback).
- Analysis: deconvolution, automatic time gating with minimum valid frequency, microphone
  calibration, fractional-octave smoothing, phase and excess group delay, harmonic distortion
  (H2-H5), approximate THD+N, waterfall/CSD with excess-ringing metric, near-field splice,
  directivity, impedance and Thiele-Small estimation (library API).
- Scoring: six configurable categories with explicit formulas, provenance labels, confidence,
  coverage and Monte Carlo uncertainty; Olive/Harman applicability assessment.
- Diagnosis and what-if engine: observation, likely cause, fix and estimated score gain (computed or
  assumed, always labelled).
- HTML and PDF reports; CLI (`simulate`, `measure`, `report`, `devices`, `profiles`,
  `repeatability`, `baseline`).
- Documentation, pytest suite, GitHub Actions workflow, sample data and example reports.

### Known limitations
- Scoring thresholds are placeholders (not calibrated against listening tests).
- Hardware backend not yet validated on physical hardware.
- No CTA-2034 import; no preference estimate.
