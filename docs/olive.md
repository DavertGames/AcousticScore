# Is Sean Olive's (Harman) preference model applicable?

**Short answer: not fully, and v0.1 does not output a preference estimate.**

## The model (what we know)

Olive's regression predicts a *listener preference rating* from objective terms of the
**anechoic spinorama** data set: narrow-band deviation of the on-axis response (`NBD_ON`) and of the
predicted in-room response (`NBD_PIR`), low-frequency extension (`LFX`), and smoothness of the
predicted in-room response (`SM_PIR`). References: S. Olive, AES 116th Convention, 2004
(preprints 6113 and 6190: *verify before citing*), and ANSI/CTA-2034-A for the measurement set.

This repository **does not embed the regression coefficients**. They were not available to be verified
when the tool was written, and quoting them from memory would break the rule against invented
standards. `scoring/olive.py::preference_from_terms()` evaluates `intercept + Σ cₖ·termₖ` with
coefficients *you* supply after checking them against the paper.

## What can be computed from AcoustiScore data

| Term | Needs | Status | Comment |
|---|---|---|---|
| `NBD_ON` | gated on-axis response, 100 Hz–12 kHz, 1/20-oct smoothing | **partial** | computed over `max(100 Hz, f_min)`–12 kHz (half-octave bands). The truncated band is **not comparable** to published values. |
| `NBD_PIR` | predicted in-room response: CTA-2034-A weighted average of listening window, early reflections and sound power (~70 measurements at 10° steps) | **not computable** | a horizontal-only set can approximate some of the curves, with unknown error |
| `LFX` | low-frequency extension of the predicted in-room response | **not computable** | our bass extension metric uses the near-field splice; it is *not* Olive's LFX |
| `SM_PIR` | smoothness of PIR | **not computable** | needs PIR |

Verdict printed in every report: *"Preference estimate: N/A (requires NBD_PIR, LFX and SM_PIR; only NBD_ON is available)."*

## What could be approximated, and with what error

* **PIR from horizontal angles only.** Approximate listening window from 0°, ±10°, ±20°, ±30° and the
  early reflections/sound power from the horizontal plane only. The error is **unknown**.
* **How to quantify it empirically** (do this before trusting any approximation):
  1. Take public full-spinorama datasets (hundreds of speakers are published by third parties).
  2. For each speaker compute PIR (and the model terms) from the full set and from the reduced
     horizontal-only set.
  3. Report the RMS difference in dB per curve and in predicted-preference points.
  4. Only if that error is small relative to the spread between speakers is the approximation useful.
* **LFX** needs near-field + gated data plus a room model; the error depends on the room and is not
  quantified here.

## Validity caveats

* Trained on anechoic data of mostly conventional hi-fi speakers; **no validity is claimed for small
  portable or Bluetooth speakers**.
* A preference model and an objective quality score answer different questions. They are never
  merged into one number in this project.
