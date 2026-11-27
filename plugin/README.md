# AcoustiScore RTA (plug-in)

A real-time spectrum analyzer as **VST3** (Windows/macOS/Linux), **AU** (macOS) and **Standalone**
application, built with [JUCE](https://juce.com). It shows the same analysis as the *Live analyzer* tab of
the desktop app: 1/3, 1/6 and 1/12-octave bands, averaging, peak hold, level meters, and the line
*Made by David García (DavertBlaze) · Medellín, Colombia · 2026*.

> **Scope of this version.** The plug-in is an **analyzer only**. Loudspeaker *measurement and scoring*
> (sweeps, gating, distortion, the 0-100 score) stays in the Python application: a plug-in cannot own the
> synchronized play/record loop that a sweep measurement needs.

## What has and has not been verified

| Part | Status |
|---|---|
| `core/SpectrumCore.h` (FFT, bands, averaging, peak hold) | **Compiled with `-Wall -Wextra -pedantic` and tested.** `tests/test_plugin_core.py` feeds the same signal to the C++ core and to the Python analyzer: levels agree within 0.06 dB for 1/3, 1/6, 1/12 octave and FFT sizes 8192/16384. |
| `Source/*` (JUCE processor and editor) | **Written but NOT compiled** (no JUCE and no network where it was written). Expect to fix small compile errors on the first build. |
| `CMakeLists.txt`, CI workflow | **Not run.** The JUCE tag `8.0.4` is an assumption: use the version you have. |

## Build

```bash
# only the verified DSP core (no network needed)
cmake -S plugin -B build/core -DACOUSTISCORE_BUILD_PLUGIN=OFF && cmake --build build/core && ctest --test-dir build/core

# the plug-in (downloads JUCE; needs a C++17 toolchain, Xcode on macOS, Visual Studio on Windows)
cmake -S plugin -B build/plugin -DCMAKE_BUILD_TYPE=Release
cmake --build build/plugin --config Release
```
Artefacts appear under `build/plugin/AcoustiScoreRTA_artefacts/`. GitHub Actions
(`.github/workflows/build-plugin.yml`) builds them on Windows and macOS runners.

## Selecting the microphone

* **Standalone:** open *Options* (top-left) in the standalone window and choose the audio input device and
  channels. JUCE's standalone wrapper **mutes the input by default** to prevent feedback: untick
  *Mute audio input* in the same dialog. The standalone build never sends the input to the output.
* **Inside a DAW:** put the plug-in on a track or bus; the DAW's track input selects the microphone, and the
  audio is passed through untouched.

## License note

JUCE is dual-licensed (AGPLv3 or a commercial license). The plug-in sources in this folder are MIT, but a
**binary** that links JUCE must comply with JUCE's license: release it under AGPLv3 or buy a JUCE license.
