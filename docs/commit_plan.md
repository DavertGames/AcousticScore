# Suggested commits (Conventional Commits)

```text
chore: scaffold project (pyproject, license, gitignore, CI skeleton)
feat(signals): add synchronized log sweep and Farina inverse filter
feat(simulation): add virtual loudspeaker, room, microphone and profiles
feat(capture): add AudioBackend protocol, simulation/hardware backends and validation
feat(session): add on-disk measurement sessions (meta.json + float32 WAV)
feat(analysis): add deconvolution, time gating and microphone calibration
feat(analysis): add smoothed frequency response, phase and excess group delay
feat(analysis): add harmonic separation, THD/THD+N and CSD
feat(analysis): add near-field splice, directivity and impedance/Thiele-Small
feat(scoring): add metrics, composite score, uncertainty and Olive applicability
feat(scoring): add what-if engine and rule-based diagnosis
feat(report): add HTML and PDF reports with plots
feat(cli): add simulate, measure, report, devices, profiles, repeatability, baseline
test: add pytest suite verifying recovery of a known simulated speaker
docs: add methodology, scoring, limitations, validation and design decisions
docs: add README with screenshots, quick start and honest limitations
ci: add GitHub Actions workflow (ruff, mypy, pytest)
chore: add sample data and example reports
feat(gui): add real-time spectrum analyzer engine and audio input selection
feat(gui): add local engine server, measurement job and desktop launcher
feat(gui): add professional web interface (live analyzer, measure & score, about)
test(gui): add engine, server and fake-DOM interface tests
build: add PyInstaller spec, icons, Inno Setup script and desktop build workflow
feat(plugin): add JUCE real-time analyzer plug-in with a C++ DSP core tested against Python
docs: add desktop application and plug-in documentation
```

Initialise and push:

```bash
git init -b main
git add .
git commit -m "feat: initial public release of AcoustiScore v0.1.0"   # or the commits above, one by one
git remote add origin https://github.com/DavertGames/acoustiscore.git
git push -u origin main
```
