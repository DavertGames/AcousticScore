# Scoring system

**This is an objective measurement score.** It is derived from measured quantities and
configurable thresholds. It is not a prediction of listener preference (see `olive.md`).

## Composite

```
Score = Σ_i w_i · S_i      over the categories that could be computed (weights renormalised)
```

* Weights and thresholds live in `src/acoustiscore/scoring/default_weights.yaml`; pass your own with
  `--weights my.yaml`. The loader refuses a category without a declared `provenance`.
* `coverage` = share of the configured weights that was computable. `confidence` = weighted mean of
  the per-category confidence. Inside a category, sub-metrics are weighted by `weight × confidence`
  so unreliable information counts less.
* **Uncertainty**: Monte Carlo (64 draws): the measured response is perturbed with a smooth
  (1/3-octave correlated) Gaussian error of σ = 0.5 dB (1.5 dB without a microphone calibration, or the
  repeatability you measured) and the whole score recomputed; the printed ± is the standard deviation.
  It covers response measurement error only.
* Descriptive grades (≥90 Excellent, ≥75 Good, ≥60 Fair, ≥40 Poor) are **not** a standard.

## Provenance of numbers

| Label | Meaning |
|---|---|
| `sourced` | taken from a cited standard or paper |
| `derived` | obtained empirically from data (state how) |
| `placeholder` | engineering starting point **without published backing** |

At the time of writing **every threshold is a placeholder**. The *methods* are sourced
(IEC 60268-5 measurement practice, Farina, Olive's NBD definition, CTA-2034 for directivity), but
no threshold has been calibrated against listening tests. The report prints this table.

## Metrics

| Category (default weight) | Metric and formula | Mapping (placeholders) |
|---|---|---|
| **Flatness** (25 %) | `σ` = std of the 1/6-oct response (dB) on a log-f grid, 100 Hz–10 kHz ∩ valid range | σ ≤ 1 dB → 100; σ ≥ 5 dB → 0 |
| **Extension** (15 %) | `f₋₃`, `f₋₆` = lowest (bass) / highest (treble) frequency with `L ≥ mean(300 Hz–10 kHz) − 3/6 dB`; bass 60 %, treble 40 % | linear in log₁₀ f: bass f₋₃ 50→200 Hz, f₋₆ 40→150 Hz; treble f₋₃ 18→8 kHz, f₋₆ 20→10 kHz |
| **Distortion** (20 %) | `wTHD = 10·log₁₀( mean_f Σ_n (w_n·H_n(nf)/H_1(f))² )`, w = (1,2,3,4) for H2..H5, band 200 Hz–4 kHz, per level; levels combined with weight = rank × confidence | −60 dB → 100; −30 dB → 0 |
| **Phase / group delay** (10 %) | (a) mean over band of `max(0, |GD_ex|/T(f) − 1)` with `T(f)` an audibility curve; (b) RMS excess phase; 70 % / 30 % | (a) mean exceedance 1.0 → 0; (b) 0° → 100, 150° → 0 |
| **Resonances** (15 %) | peaks: `100 − Σ 25·clip((P−1.5)/(8−1.5), 0, 1)` with `P` the prominence (dB) of the 1/12-oct curve over the 1-oct baseline; decay: P90 of excess ringing minus its median | ringing 2 dB → 100, 10 dB → 0; 60 % / 40 % |
| **Directivity** (15 %, needs ≥ 3 angles) | DI residual (dB) and off-axis irregularity (dB) | 0.3/0.25 dB → 100; 1.5 dB → 0 |

Design notes:

* The group-delay audibility curve in the YAML is a **placeholder shape**, not the published
  Blauert & Laws values (they must be transcribed from the paper before use).
* Q of a resonance is *reported* (and used to size the suggested notch) but **not** used for scoring:
  the Q-dependence of audibility is not something we can source here.
* `THD` is a weak predictor of audibility; the order weighting is a placeholder that reflects the common
  engineering view that higher orders are more objectionable (to be verified; see references).

## Deriving your own thresholds (recommended procedure)

1. Measure N ≥ 15 loudspeakers with this tool in a consistent setup.
2. Get a ground truth: blind listening scores, or published preference scores for the same models.
3. Fit the weights/thresholds (e.g. ridge regression of listening score on category scores) with
   cross-validation; report the cross-validated error.
4. Replace the YAML values, set `provenance.thresholds: derived`, and document the dataset.
5. For the group-delay curve, run ABX tests with all-pass filters, or transcribe the published curve.

## What-if and diagnosis

For every category scoring low, `scoring/diagnosis.py` emits: observation (measured) → likely cause
(a hypothesis ranked by frequency range) → fix → estimated gain. The gain is

* **computed**: the suggested EQ is applied to the response arrays and the whole score recomputed
  (EQ is never recommended if it lowers the score; boosts are capped at +3 dB; bass shelf gains assume
  the driver can deliver the extra excursion), or
* **assumed**: a stated physical improvement (e.g. "harmonics 6 dB lower") is fed to the same scoring.
  The report labels each gain. Individual gains overlap, so the combined EQ is re-scored separately.
