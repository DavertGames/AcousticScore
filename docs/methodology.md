# DSP methodology

All formulas below are implemented in `src/acoustiscore/`. Section titles name the module.

## 1. Stimulus (`signals/sweep.py`)

Exponential (logarithmic) sine sweep, Farina (2000):

```
x(t) = sin( 2π f1 L (e^{t/L} − 1) ),    L = T / ln(f2/f1),    0 ≤ t ≤ T
```

* Raised-cosine fade-in (50 ms) and fade-out (5 ms) avoid clicks.
* **Synchronized sweep** (Novak et al.): the rate is rounded so that `f1·L` is an integer.
  Then every harmonic impulse response has the same phase as the linear one. The effective
  duration differs slightly from the requested one (`SweepSpec.effective_duration_s`).
* **Inverse filter**: the time-reversed sweep multiplied by `e^{−t/L}` (−6 dB/octave), scaled
  so that `sweep ⊛ inverse` has unit magnitude in 200 Hz–2 kHz. Test: flat within ±0.1 dB
  from 50 Hz to 15 kHz.

## 2. Capture and validation (`capture/`)

Play and record in one full-duplex call. An optional loopback channel (output wired to an
input at line level) gives the interface latency, hence the *acoustic* time of flight
(`distance = c · (t_mic − t_loopback)`) and an absolute time reference.
Pre-measurement checks (`validate.py`): clipping, headroom, SNR, idle noise floor in dB(A)
(IEC 61672-1 weighting formula), loopback presence.

## 3. Impulse response (`analysis/impulse.py`)

`h = (recording ⊛ inverse) / A`, with `A` the sweep amplitude, so a unity system gives a
unit spectrum. The direct arrival is the largest |h| within 250 ms of zero lag.

## 4. Gating and f_min (`analysis/windowing.py`)

The first reflection is the first prominent (≥ 3 dB) local maximum of the smoothed Hilbert
envelope above −20 dB re the direct sound and at least 1 ms after it. The gate is

```
T_gate = t_reflection − t_direct − 0.2 ms        (clamped to 1.5–25 ms)
window = rising half-cosine (0.5 ms before the peak) · flat · falling half-cosine (last 30 %)
f_min  ≈ 1 / T_gate                               (rule of thumb)
```

Example: speaker and microphone both 1 m above the floor and 1 m apart → floor bounce at
3.6 ms → `f_min ≈ 280–290 Hz`. Below `f_min` data are **masked in scoring**, never trusted
silently. `f_min = 1/T` is an approximation (the window shape moves the exact value); it is
printed in every report.

## 5. Frequency response (`analysis/spectrum.py`, `dsp.py`)

`H(f) = FFT(window · h) · e^{+j2π f n_pre/fs} / M(f)` where `M(f)` is the microphone
calibration. The phase is therefore referenced to the direct peak.

**Fractional-octave smoothing** is done in the *power* domain with a rectangular window of
width `1/N` octave, evaluated on any grid through a cumulative-trapezoid integral of the
power spectrum (exact and O(N)). 1/6 octave is used for scoring, 1/12 for resonance
detection, 1/3 for extension, 1 octave as the baseline for peak prominence.

## 6. Distortion (`analysis/distortion.py`)

The n-th harmonic impulse response sits `L·ln(n)` before the linear one. Windowing it
(same gate) and taking the FFT gives `H_n(f_out)`, the harmonic level *at the output
frequency*. For excitation frequency `f`:

```
THD_n(f) = |H_n(n·f)| / |H_1(f)|           THD(f) = sqrt( Σ_n THD_n(f)² ),  n = 2..5
```

* Valid for `n·f ≤ 0.98·f_end` (the sweep does not excite above `f_end`) and `f ≥ f_min`.
* **Even harmonics are rotated by 90°.** For `y = x + a2·x² + …`, `sin²θ = (1 − cos 2θ)/2`:
  the 2nd harmonic arrives as *cosine*, so its deconvolved impulse response is the Hilbert
  transform of a compact pulse and has long 1/t tails that a 25 ms gate truncates (we measured
  2.5 dB of error at 100 Hz before handling this). For every harmonic we therefore evaluate
  both the data and its Hilbert transform and keep the version that puts more energy inside
  the window. After this, the error against the closed form is ≤ 0.2 dB from 100 Hz to 1.6 kHz.
* **THD+N (approximate).** `THD+N = sqrt(THD² + N²)`, with `N` the idle-noise level in a 1/3-octave
  band re the fundamental. A rigorous THD+N needs stepped sines with a notch filter; this value
  is labelled approximate.
* Distortion is measured at several levels (stepped sweeps) and labelled with the
  sine-equivalent SPL when the SPL offset is known.

## 7. Phase and group delay (`analysis/phase.py`)

Group delay by `GD = Re{ FFT(n·h[n]) / FFT(h[n]) }` (no unwrapping). Total group delay is
dominated by minimum-phase behaviour, so the score uses **excess** group delay:

```
H_min   = exp( fold( real cepstrum of ln|H| ) )          (minimum phase from the magnitude)
GD_ex   = GD_measured − GD_min     (constant delay removed with the band median)
```

The excess phase (phase of `H/H_min` minus a fitted linear phase) is reported too. Because a
minimum-phase microphone's calibration cancels in the excess phase, it is computed from the
uncalibrated segment.

## 8. Waterfall / CSD (`analysis/csd.py`)

Slices start at `t_k` after the direct peak (12 slices over 80 % of the gate); each slice has a
1 ms rise to tame start-edge leakage and a taper at the end of the gate. Decay is only observable
inside the reflection-free window. For the score, the measured decay is compared with the CSD of
a *reference minimum-phase system with the same 1/3-octave magnitude*; the difference at `t_ref`
is the "excess ringing" (levels are floored 80 dB below the t = 0 slice).

## 9. Low-frequency extension: near-field splice (`analysis/splice.py`)

Gating cannot measure bass. A near-field sweep (mic ≈ 5 cm from the woofer, 120 ms window) is
level-matched to the gated response in `[1.15·f_min, ~2·f_min]` and cross-faded (±1/3 octave).
Limitations: ports/passive radiators are not summed and the baffle step is ignored. Without a
near-field sweep the bass comes from a long-window in-room response with confidence 0.4.

## 10. Directivity (`analysis/directivity.py`)

From gated responses at several horizontal angles: relative response, a horizontal directivity
index `DI = L_on − 10·log10(mean_angles 10^{L/10})`, its residual from a line vs log f, and the
off-axis irregularity (RMS of each off-axis curve minus its 1-octave moving average). This is
**not** CTA-2034 (70 positions).

## 11. Impedance and Thiele–Small (`analysis/impedance.py`, library API)

Voltage method with a shunt: `Z(f) = R_s · H_speaker(f) / H_shunt(f)`. `Fs` is the impedance peak;
`Re` the minimum above resonance; `Qms`, `Qes` by the √r₀ method (`f1`, `f2` where `|Z| = √(Re·Z_max)`);
`Qts = Qms·Qes/(Qms+Qes)`; `Le` from the high-frequency reactance (ideal-inductor assumption).
`divider_design()` computes the divider ratio and shunt power. **Never connect an amplifier output
directly to a sound card.** Not wired to the CLI in v0.1.
