# AcoustiScore, David García (DavertBlaze), Medellín, Colombia, 2024
"""Reports and command line interface."""

import json

import pytest

from acoustiscore.cli import build_parser, main
from acoustiscore.report import build_html, write_reports
from acoustiscore.workflow import summary_text


def test_html_report_answers_why_and_what_is_missing(bookshelf_eval):
    ev = bookshelf_eval
    html = build_html(ev.analysis, ev.card, ev.diagnosis, ev.olive, ev.scoring_cfg, "T <b>")
    assert f"{ev.card.total:.0f}" in html and "Why this score?" in html
    assert "What is missing" in html and "placeholder" in html
    assert "data:image/png;base64," in html and "N/A" in html
    assert "T &lt;b&gt;" in html  # user-controlled text is escaped
    assert "OBJECTIVE" in html


def test_summary_text(bookshelf_eval):
    text = summary_text(bookshelf_eval)
    assert "AcoustiScore:" in text and "Preference estimate" in text


def test_pdf_report(bookshelf_eval, tmp_path):
    pytest.importorskip("reportlab")
    ev = bookshelf_eval
    paths = write_reports(
        tmp_path, ev.analysis, ev.card, ev.diagnosis, ev.olive, ev.scoring_cfg, ("html", "pdf")
    )
    assert {p.name for p in paths} == {"report.html", "report.pdf"}
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF")


def test_cli_simulate_report_and_helpers(tmp_path):
    out = tmp_path / "run"
    code = main(["simulate", "--profile", "budget", "--out", str(out), "--duration", "2",
                 "--levels", "-30", "-20", "-10", "--noise-seconds", "1"])
    assert code == 0
    assert (out / "meta.json").is_file() and (out / "report.html").is_file()
    assert json.loads((out / "meta.json").read_text())["meta"]["profile"] == "budget"
    assert main(["report", "--input", str(out), "--output-dir", str(tmp_path / "r2")]) == 0
    assert (tmp_path / "r2" / "report.html").is_file()
    assert main(["report", "--input", str(out), "--no-report", "--gate-ms", "6"]) == 0
    assert main(["baseline", "--input", str(out)]) == 0
    assert main(["profiles"]) == 0


def test_cli_errors_are_clean(tmp_path):
    assert main(["simulate", "--profile", "does-not-exist", "--out", str(tmp_path / "x")]) == 2
    assert main(["report", "--input", str(tmp_path / "missing")]) == 2


def test_cli_parser_has_all_commands():
    p = build_parser()
    for cmd in ("simulate", "measure", "report", "devices", "profiles", "repeatability", "baseline"):
        assert p.parse_args([cmd] + {"report": ["--input", "x"], "repeatability": ["--inputs", "a", "b"],
                                     "baseline": ["--input", "x"]}.get(cmd, [])).command == cmd
