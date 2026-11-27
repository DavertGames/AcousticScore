# Desktop application (v0.2)

A native-looking window with a **real-time spectrum analyzer** and the full **measure & score** workflow.
*Made by David García (DavertBlaze) · Medellín, Colombia · 2026* is shown in the footer, the About tab and
the window title.

```bash
pip install -e ".[gui]"        # pywebview (native window), sounddevice (PortAudio), reportlab (PDF)
acoustiscore gui               # or: acoustiscore-gui
acoustiscore gui --no-window   # use your web browser instead of a native window
```

Without a microphone you can still try everything: the input list always offers four **simulated
microphones** (the virtual loudspeakers driven by pink noise).

## Live analyzer

* **Input:** choose the microphone/interface, the channel and the sample rate, then *Start analyzer*
  (or press `Space`). Devices come from PortAudio (CoreAudio on macOS, WASAPI/MME/ASIO builds on Windows
  depending on your install); *Refresh* rescans.
* **Display:** resolution (Fine, 1/12, 1/6, 1/3 octave), bars or line, averaging (Fast 125 ms, Slow 1 s,
  Infinite), A/C/Z weighting, tilt, FFT size (2048–32768), level range, peak hold, freeze (`F`), reset peaks (`P`).
  Hover the spectrum for frequency, musical note and level. The spectrogram scrolls with the newest data on top.
* **Meters:** peak and RMS in dBFS, a clip LED, and dB(A) SPL when you enter the **SPL offset** from a calibrator
  (see `validation.md`).
* **Level definition:** dBFS where a full-scale sine reads 0 dB. Band modes integrate the power inside each
  band (a tone reads its true level; noise reads lower in narrower bands). *Fine* is the per-bin amplitude
  spectrum (peak preserving), the usual view for tones and distortion; it reads a tone within 1.4 dB (Hann
  scalloping).
* **Resolution warning:** a band narrower than four FFT bins cannot resolve a tone and under-reads it. The
  analyzer shades the region below `resolved_from_hz` and tells you to raise the FFT size.

## Measure & score

*Source = Simulation* runs the whole pipeline with a virtual loudspeaker (no hardware).
*Source = Real hardware* needs an input device (the measurement microphone), an output device (to the
amplifier), optionally a loopback channel, the microphone calibration file and the SPL offset.

Safety rules enforced by the engine, not just the page: hardware sweeps are limited to **−6 dBFS or lower**,
the safety checklist must be ticked, the live analyzer is stopped on the same device, and the program asks you
to confirm before moving the microphone (angles, near-field). **Never connect an amplifier output to a sound
card.** Each run is saved in `~/AcoustiScore/runs/run_YYYYMMDD_HHMMSS/` (session WAVs, `report.html`,
`report.pdf`), and the result card shows the score, the six categories with their threshold provenance, and the
prioritised fixes with their computed/assumed gains.

## How it works

`acoustiscore.gui.server` is a small HTTP server (standard library) bound to `127.0.0.1`. The page is plain
HTML/CSS/JavaScript with **no external resources**, so it works offline inside the packaged app. Spectrum frames
(30 per second) travel as server-sent events. Every state-changing request needs a random per-run token and a
loopback `Host` header, so another web page cannot start a measurement or change the audio device. The audio
engine, analysis and scoring are the same Python code as the command line.

## Building the Windows `.exe` and the macOS `.app`

PyInstaller cannot cross-compile: build each binary on its own operating system.

| Route | How |
|---|---|
| **GitHub Actions (no Windows/Mac needed)** | Push the repo, open *Actions → Build desktop apps → Run workflow* (or push a tag `v0.2.0` to also create a Release). Download the artifacts: `AcoustiScore-windows.zip` (+ `AcoustiScore-Setup.exe` if Inno Setup is present), `AcoustiScore-macos.dmg`, `AcoustiScore-macos-app.zip`. |
| **Windows, locally** | `powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1` → `dist\AcoustiScore\AcoustiScore.exe` |
| **macOS, locally** | `bash packaging/build_macos.sh` → `dist/AcoustiScore.app` and `dist/AcoustiScore-macos.dmg` |

* **Unsigned builds** trigger warnings: Windows SmartScreen ("More info → Run anyway") and macOS Gatekeeper
  (right-click → *Open*; if macOS says the app is damaged: `xattr -cr /Applications/AcoustiScore.app`).
  Removing them needs a code-signing certificate (Windows) or an Apple Developer ID plus notarization (macOS;
  `build_macos.sh` shows the `codesign`/`notarytool` steps and `packaging/entitlements.plist`).
* The `.app` declares `NSMicrophoneUsageDescription`; without it macOS would silently give the app no microphone.
* The native window uses WebView2 on Windows (preinstalled on Windows 10/11) and WKWebView on macOS. If the
  window cannot start, the app falls back to your default browser.
* Apple Silicon vs Intel: `macos-latest` runners are Apple Silicon. For an Intel build run the script on an Intel
  Mac or add an Intel runner to the workflow.

## What was and was not verified

| Verified here | Not verified here (needs your machine / CI) |
|---|---|
| Analyzer levels against known signals (tones, noise, weighting, ballistics) | Rendering of the page in a real browser or pywebview window (no browser in the build sandbox) |
| Local server: API, token/Host protection, SSE stream, full measurement through the API, cancel | Real audio devices (no PortAudio/hardware in the sandbox) |
| Page logic run against a fake DOM (start/stop, frames, drawing calls, meters, measurement and result rendering) | The `.exe`/`.app` builds themselves (PyInstaller, Inno Setup, hdiutil) and the workflows |
| Pure view helpers (axis maths, palettes, formatting) with node | Signing, notarization, SmartScreen/Gatekeeper behaviour |

Expect to adjust small visual details after the first real launch (spacing, fonts, canvas sizing).

## Troubleshooting

* *No audio devices listed:* PortAudio is missing (Linux: `sudo apt install libportaudio2`) or the OS denied
  microphone access (macOS: System Settings → Privacy & Security → Microphone).
* *All meters stay at −inf:* wrong channel, muted input, or (in the JUCE standalone plug-in) *Mute audio input* is on.
* *Port in use:* the app prefers port 47651 so the page keeps its settings; if busy it picks a free one.
