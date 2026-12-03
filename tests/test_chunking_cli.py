"""Exercise the chunk command using reports extracted from real test PDFs."""

import json
import subprocess
import sys

import pytest

from citeflow.ingest import ingest_pdf, write_report


def run_chunk(source, destination, *extra_args):
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "citeflow",
            "chunk",
            str(source),
            "--output",
            str(destination),
            *extra_args,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )


def test_cli_chunks_ingested_pdf_text_with_traceable_offsets(make_pdf, tmp_path):
    ingestion = ingest_pdf(make_pdf(["The ORCHID marker is here.", "The MAPLE marker is here."]))
    source = tmp_path / "ingested.json"
    output = tmp_path / "new" / "chunks.json"
    write_report(ingestion, source)

    result = run_chunk(source, output, "--chunk-size", "12", "--overlap", "3")

    assert result.returncode == 0, result.stderr
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["status"] == "ok"
    assert saved["pages_chunked"] == 2
    assert saved["chunk_count"] > 2
    for chunk in saved["chunks"]:
        page = ingestion["pages"][chunk["page_number"] - 1]
        assert chunk["text"] == page["text"][chunk["char_start"] : chunk["char_end"]]
    assert output.name in result.stdout
    assert result.stderr == ""


def test_cli_partial_source_saves_a_reviewable_report(make_pdf, tmp_path):
    source = tmp_path / "partial.json"
    output = tmp_path / "chunks.json"
    write_report(ingest_pdf(make_pdf(["Some evidence.", None])), source)

    result = run_chunk(source, output)

    assert result.returncode == 3
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["status"] == "needs_review"
    assert saved["skipped_pages"] == [{"page_number": 2, "status": "empty"}]
    assert result.stderr.strip()


def test_cli_refuses_to_replace_an_existing_chunk_report(make_pdf, tmp_path):
    source = tmp_path / "ingested.json"
    output = tmp_path / "existing.json"
    write_report(ingest_pdf(make_pdf(["Known evidence."])), source)
    original = b'{"keep": "the existing report"}\n'
    output.write_bytes(original)

    result = run_chunk(source, output)

    assert result.returncode == 1
    assert output.read_bytes() == original
    assert result.stderr.strip()
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("defect", ["json", "settings"])
def test_cli_invalid_input_or_settings_do_not_publish_output(make_pdf, tmp_path, defect):
    source = tmp_path / "ingested.json"
    output = tmp_path / "must-not-exist.json"
    extra_args = []
    if defect == "json":
        source.write_text("This is not JSON.", encoding="utf-8")
    else:
        write_report(ingest_pdf(make_pdf(["Known evidence."])), source)
        extra_args = ["--chunk-size", "0"]

    result = run_chunk(source, output, *extra_args)

    assert result.returncode == 1
    assert not output.exists()
    assert result.stderr.strip()
    assert "Traceback" not in result.stderr
