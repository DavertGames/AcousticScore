# Design decisions

| Decision | Choice | Why |
|---|---|---|
| Stimulus | Synchronized exponential sweep, 20 Hz–20 kHz, 6 s default | Separates harmonics in time; synchronization keeps harmonic IRs compact. 6 s balances SNR and room stability. |
| Gate | Ends 0.2 ms before the first detected reflection; 0.5 ms pre-window; 30 % cosine taper; clamp 1.5–25 ms | A hard gate rings; the taper trades ~30 % of the length for smooth spectra. `f_min = 1/T` is honest but approximate. |
| Smoothing | Power domain, rectangular, 1/6 oct for scoring | Sensible resolution for tonal balance; power averaging is robust to nulls; cumulative integral makes any resolution exact. |
| Excess vs total group delay | Score excess GD | A high-pass roll-off creates large GD by itself (minimum phase); that is not a defect. |
| Even-harmonic handling | Choose compact version (data or Hilbert) per harmonic | Even harmonics are 90°-rotated; truncating their tails caused 2.5 dB errors (found by the test against the closed form). |
| Distortion band | 200 Hz–4 kHz | H5 stays below `f_end` (20 kHz) up to 4 kHz; the gate invalidates lower. |
| Bass | Near-field splice, else long-window fallback with low confidence | A gated measurement cannot resolve bass; claiming otherwise would be wrong. |
| Weights | Flatness 25, extension 15, distortion 20, phase 10, resonances 15, directivity 15 | **Placeholders.** Frequency-response quality dominates perception in the literature (qualitatively), phase least; no numbers are claimed. |
| Confidence | Per metric; sub-metrics weighted by `weight × confidence` | Reduces the influence of unreliable data instead of hiding it. |
| Uncertainty | Monte Carlo on the response | Simple, transparent; limited to response error. |
| Resonance baseline | 1-octave smoothing, prominence ≥ 1.5 dB | A 1/3-octave baseline absorbs most gated peaks (resolution ≈ 1/T). |
| Q usage | Reported, not scored | Audibility vs Q cannot be sourced here. |
| Simulation | Hammerstein (pre-filter → polynomial → post-filter), 4× oversampled | Closed-form harmonics → exact test oracle; oversampling avoids aliasing of harmonics. |
| Olive model | Applicability only, no embedded coefficients | Unverifiable numbers must not be shipped. |
| Hardware | `sounddevice` imported lazily | CI and users without PortAudio can import the package. |
| PDF | ReportLab (optional extra) | No system libraries needed, unlike WeasyPrint. HTML uses only the standard library. |
| Module name `datatypes.py` | not `types.py` | A module called `types` shadows the standard library when running scripts from inside the package. |
| Style | PEP 8 with a 110-character limit (ruff), annotated code | Line length is a team convention allowed by PEP 8; see CONTRIBUTING.md. |
| Bluetooth | Out of scope | Codec processing and clock drift break sweep deconvolution and distortion separation. |
