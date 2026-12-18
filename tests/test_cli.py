"""Exercise the actual command-line interface and its exit-code contract."""

import json
import subprocess
import sys


def run_ingest(source, destination):
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "citeflow",
            "ingest",
            str(source),
            "--output",
            str(destination),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )


def test_cli_writes_json_into_a_new_output_directory(make_pdf, tmp_path):
    source = make_pdf(["First source page.", "Second source page."])
    destination = tmp_path / "new" / "nested" / "report.json"

    result = run_ingest(source, destination)

    assert result.returncode == 0, result.stderr
    report = json.loads(destination.read_text(encoding="utf-8"))
    assert report["page_count"] == 2
    assert report["status"] == "ok"
    assert destination.name in result.stdout
    assert not result.stdout.lstrip().startswith("{")
    assert result.stderr == ""


def test_cli_saves_reviewable_result_and_returns_three(make_pdf, tmp_path):
    source = make_pdf(["A page with evidence.", None])
    destination = tmp_path / "review.json"

    result = run_ingest(source, destination)

    assert result.returncode == 3
    report = json.loads(destination.read_text(encoding="utf-8"))
    assert report["status"] == "needs_review"
    assert report["empty_pages"] == 1
    assert destination.name in result.stdout
    assert result.stderr.strip()


def test_cli_fatal_input_error_does_not_publish_a_report(tmp_path):
    source = tmp_path / "missing.pdf"
    destination = tmp_path / "must-not-exist.json"

    result = run_ingest(source, destination)

    assert result.returncode == 1
    assert result.stderr.strip()
    assert not destination.exists()
    assert "Traceback" not in result.stderr


def test_cli_existing_output_is_preserved(make_pdf, tmp_path):
    source = make_pdf(["Valid input."])
    destination = tmp_path / "existing.json"
    original_bytes = b'{"valuable": "existing output"}\n'
    destination.write_bytes(original_bytes)

    result = run_ingest(source, destination)

    assert result.returncode == 1
    assert result.stderr.strip()
    assert destination.read_bytes() == original_bytes
    assert "Traceback" not in result.stderr
