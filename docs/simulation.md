# Simulation mode

`acoustiscore simulate` runs the whole pipeline with a virtual loudspeaker whose response is known
exactly. It exists so that (1) anyone can try the tool in minutes, and (2) tests can verify the algorithms
against ground truth.

## Signal path (`simulation/`)

```
sweep → G (1st-order low-pass, "excursion" pre-filter)
      → polynomial  y = x + a2 x² + a3 x³ + a4 x⁴ + a5 x⁵
      → H' = H/G            (so the *linear* response is exactly H)
      → off-axis gain → room (reflections + diffuse tail) → delay (distance + interface latency)
      → microphone response M(f) → ambient + self noise → 24-bit ADC (clip + quantise)
```

* Linear blocks are RBJ biquads evaluated analytically, so the true response `H(f)` is known.
* The nonlinear stage runs at 4× the sample rate (FFT interpolation) to avoid aliasing.
* Distortion is highest at low frequency and falls with frequency (the pre-filter `G` models excursion).
* Closed-form harmonics: `SpeakerModel.expected_harmonic_ratio()` is the test oracle.
* The room has discrete reflections (floor bounce from image-source geometry, side wall, ceiling, back wall) and a
  seeded diffuse tail. The microphone has a non-flat response; `MicModel.calibration_text()` produces the matching
  calibration file (UMIK-style header).
* An optional loopback channel is the stimulus delayed by the interface latency (11.3 ms by default).
* Near-field mode removes the room and places the microphone at 5 cm.

## Profiles (`acoustiscore profiles`)

| Profile | What it models |
|---|---|
| `ideal` | Flat, distortion-free, anechoic, omnidirectional (upper bound of the score) |
| `bookshelf` | Good ported 2-way: B4 roll-off at 52 Hz, mild cabinet resonance, small crossover dip |
| `fullrange` | Small sealed full-range driver: bass limited to ~95 Hz, cone break-up peaks at 4.8 and 8.6 kHz |
| `budget` | Weak bass, broad resonances, a 7 dB crossover hole at 3.2 kHz, misaligned crossover, high distortion |

The parameters are **plausible but invented**; they do not model any commercial product. A good score
for `bookshelf` demonstrates that the pipeline recovers a known response, not that the thresholds are
calibrated.
