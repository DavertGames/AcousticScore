# Architecture

AcoustiScore is a linear pipeline. Hardware and simulation implement the same
`AudioBackend` protocol, so everything downstream of capture is identical in both cases.

```
              YAML weights ───────────────────────────────────────────────┐
                                                                           │
┌─────────┐   ┌─────────────────────────┐   ┌───────────────┐             │
│ signals │──▶│ capture (AudioBackend)  │──▶│ session       │             │
│ sweep + │   │  ├ HardwareBackend      │   │ meta.json +   │             │
│ inverse │   │  └ SimulationBackend ◀──┼─┐ │ float32 WAVs  │             │
└─────────┘   │ + validation: clipping, │ │ └──────┬────────┘             │
              │   headroom, noise, SNR  │ │        ▼                      ▼
              └─────────────────────────┘ │ ┌──────────────────────────────────────┐
                    ┌─────────────────────┴┐│ analysis                             │
                    │ simulation           ││ deconvolution → gate → mic cal →     │
                    │ speaker + room + mic ││ FR / phase / excess GD → harmonics   │
                    │ (known ground truth) ││ + THD(+N) → CSD → near-field splice  │
                    └──────────────────────┘│ → directivity   [impedance, T-S]     │
                                            └──────────────────┬───────────────────┘
                                                               ▼
                                     ┌───────────────────────────────────────────┐
                                     │ scoring: metrics → 0-100 → weights →      │
                                     │ ScoreCard (+ confidence, uncertainty)     │
                                     │ diagnosis rules → Findings                │
                                     │ what-if re-scoring → estimated Δ points   │
                                     │ olive: applicability assessment           │
                                     └───────────────────┬───────────────────────┘
                                                         ▼
                                               report (HTML, optional PDF)
```

## Modules (`src/acoustiscore/`)

| Module | Responsibility |
|---|---|
| `datatypes.py` | `SweepSpec`, `Recording`, `ImpulseResponse`, `FrequencyResponse` |
| `dsp.py` | Fractional-octave smoothing, RBJ biquads, A-weighting, minimum phase, group delay |
| `signals/` | Farina sweep (synchronized) and inverse filter |
| `simulation/` | Virtual speaker (Hammerstein), room (reflections + diffuse tail), microphone, profiles |
| `capture/` | `AudioBackend` protocol, `SimulationBackend`, `HardwareBackend`, runner, validation |
| `session.py` | Save/load a measurement run (`meta.json` + float32 WAV) |
| `analysis/` | `impulse`, `windowing`, `calibration`, `spectrum`, `phase`, `distortion`, `csd`, `splice`, `directivity`, `impedance`, `pipeline` |
| `scoring/` | `metrics`, `aggregate`, `whatif`, `diagnosis`, `olive`, `default_weights.yaml` |
| `report/` | `plots`, `html`, `pdf`, shared `content` |
| `workflow.py` | `evaluate(session)` → analysis + score + diagnosis + Olive assessment |
| `validation.py` | Repeatability and interface (loopback) distortion floor |
| `cli.py` | `simulate`, `measure`, `report`, `devices`, `profiles`, `repeatability`, `baseline` |

## Desktop layer (`src/acoustiscore/gui/`, `plugin/`)

```
 browser/pywebview window  <--HTTP + SSE-->  gui/server.py  --> gui/analyzer.py <-- gui/inputs.py (PortAudio | simulated)
   static/ (HTML, CSS, JS)                          |
                                                    +--> gui/measure_job.py --> capture -> analysis -> scoring -> report
 plugin/core/SpectrumCore.h (C++)  == same algorithm as gui/analyzer.py (checked by tests/test_plugin_core.py)
```

## Key data flow facts

* **Time axis.** `deconvolve()` keeps the *full* deconvolved signal. Zero lag is
  `zero_index`; the linear impulse response is at lags ≥ 0, and the n-th harmonic
  impulse response is at the negative lag `-L·ln(n)`.
* **One gate for everything.** The gate is detected on the primary on-axis IR and reused for
  every level, angle and harmonic. `f_min = 1/T_gate` then marks where results are valid.
* **Scoring never reads audio.** It reads `ScoringInputs` (response curves, distortion
  results, phase, CSD, directivity). The what-if engine copies and modifies these inputs, so
  the *same* scoring code evaluates "before" and "after".
* **Every metric reports** value, unit, 0–100 score, confidence and formula.
