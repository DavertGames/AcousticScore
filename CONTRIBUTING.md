# Contributing to AcoustiScore

Thanks for your interest! The project is a measurement tool, so **methodological validity beats
features**. Please read the rules below before opening a pull request.

## Ground rules
1. **No invented standards.** A new threshold, weight or reference value needs one of three
   provenance labels in the YAML: `sourced` (cite it), `derived` (state the dataset and method) or
   `placeholder` (say so). When unsure, propose how to derive it empirically.
2. **Objective vs perceived.** Measured quantities and perceived-quality estimates are never merged
   into one number.
3. **State the limitation.** Every new metric documents what it cannot tell you
   (`docs/limitations.md`).
4. **Test against known truth.** Prefer tests that recover the response/distortion of a *simulated*
   speaker (`tests/helpers.py`) over "it runs" tests.
5. **Everything in English** (code, comments, docstrings, docs, CLI messages, commits).
6. Every Python file starts with the header
   `# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024`.

## Development setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check src tests
pytest                 # the whole suite takes about a minute
mypy src               # advisory for now
```

## Style
* PEP 8, type hints on public functions, one function per processing stage, docstrings that state
  units and assumptions.
* Line length is **110** characters (PEP 8 allows a team-agreed limit); configured in `pyproject.toml`.
* Prefer small pure functions on NumPy arrays; keep audio hardware access inside
  `capture/hardware.py`.

## Commits
[Conventional Commits](https://www.conventionalcommits.org): `feat(scope): ...`, `fix: ...`,
`docs: ...`, `test: ...`, `refactor: ...`, `ci: ...`, `chore: ...`. See `docs/commit_plan.md`.

## Pull requests
Fill in the template. Include a before/after score or plot when you change analysis or scoring.
Regenerate the example data with `python scripts/make_examples.py` only when it changes on purpose.
