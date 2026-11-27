# Sample data

* `sample_mic_cal.txt` — microphone calibration file (UMIK-style header, `freq  dB`) of the *simulated*
  microphone. The `Sens Factor` header value is stored but never used implicitly.
* `sample_run_bookshelf/` — a small simulated measurement session (3 levels, on-axis, one near-field sweep,
  mic only, 3 s sweeps): `meta.json` and float32 WAV files.

```bash
acoustiscore report --input data/sample_run_bookshelf --output-dir /tmp/sample_report
```

Regenerate everything with `python scripts/make_examples.py` (fixed seeds).
