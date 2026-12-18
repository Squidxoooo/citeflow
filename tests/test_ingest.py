"""Acceptance tests for the document-to-page provenance contract."""

import hashlib
from importlib.metadata import version

import pytest
from pypdf import PageObject, PdfWriter

from citeflow.ingest import IngestionError, ingest_pdf, write_report


def test_text_stays_with_its_page_and_parser_provenance(make_pdf):
    source = make_pdf(["  First page evidence.  ", "Second page evidence."])

    report = ingest_pdf(source)

    assert report["schema_version"] == 1
    assert report["source_filename"] == source.name
    assert report["source_bytes"] == source.stat().st_size
    assert report["parser"] == {
        "name": "pypdf",
        "version": version("pypdf"),
        "text_extraction_mode": "plain",
    }
    assert report["page_count"] == 2
    assert report["pages_with_text"] == 2
    assert report["empty_pages"] == 0
    assert report["failed_pages"] == 0
    assert report["status"] == "ok"
    assert report["warnings"] == []
    assert [page["page_number"] for page in report["pages"]] == [1, 2]
    assert report["pages"][0]["text"] == "  First page evidence.  "
    assert "Second page evidence." in report["pages"][1]["text"]
    assert all(page["status"] == "ok" for page in report["pages"])
    assert all(page["error"] is None for page in report["pages"])


def test_blank_middle_page_does_not_shift_later_citations(make_pdf):
    source = make_pdf(["Evidence on page one.", None, "Evidence on page three."])

    report = ingest_pdf(source)

    assert report["page_count"] == 3
    assert report["pages_with_text"] == 2
    assert report["empty_pages"] == 1
    assert report["failed_pages"] == 0
    assert report["status"] == "needs_review"
    assert report["warnings"]
    assert report["pages"][1] == {
        "page_number": 2,
        "text": "",
        "status": "empty",
        "error": None,
    }
    assert report["pages"][2]["page_number"] == 3
    assert "Evidence on page three." in report["pages"][2]["text"]


def test_all_empty_document_is_explicitly_flagged(tmp_path):
    source = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=400, height=600)
    writer.add_blank_page(width=400, height=600)
    writer.write(source)

    report = ingest_pdf(source)

    assert report["page_count"] == 2
    assert report["pages_with_text"] == 0
    assert report["empty_pages"] == 2
    assert report["failed_pages"] == 0
    assert report["status"] == "needs_review"
    assert report["warnings"]
    assert [page["page_number"] for page in report["pages"]] == [1, 2]
    assert all(page["status"] == "empty" for page in report["pages"])


def test_document_identity_depends_on_original_bytes_not_filename(make_pdf, tmp_path):
    source = make_pdf(["Original evidence."], "original.pdf")
    renamed = tmp_path / "renamed.pdf"
    renamed.write_bytes(source.read_bytes())
    changed = make_pdf(["Changed evidence."], "changed.pdf")

    original_report = ingest_pdf(source)
    renamed_report = ingest_pdf(renamed)
    changed_report = ingest_pdf(changed)

    assert original_report["document_id"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert original_report["document_id"] == renamed_report["document_id"]
    assert original_report["source_filename"] != renamed_report["source_filename"]
    assert original_report["document_id"] != changed_report["document_id"]


@pytest.mark.parametrize("kind", ["missing", "corrupt", "zero_pages", "encrypted"])
def test_invalid_or_unsupported_documents_raise_actionable_errors(tmp_path, kind):
    source = tmp_path / f"{kind}.pdf"
    if kind == "corrupt":
        source.write_bytes(b"This is not a PDF file.\n")
    elif kind in {"zero_pages", "encrypted"}:
        writer = PdfWriter()
        if kind == "encrypted":
            writer.add_blank_page(width=400, height=600)
            writer.encrypt("fixture-password")
        writer.write(source)

    with pytest.raises(IngestionError) as caught:
        ingest_pdf(source)

    assert str(caught.value).strip()


def test_one_extraction_failure_preserves_other_page_records(make_pdf, monkeypatch):
    source = make_pdf(["First page survives.", "BROKEN_PAGE", "Third page survives."])
    original_extract_text = PageObject.extract_text

    def fail_on_marked_page(page, *args, **kwargs):
        text = original_extract_text(page, *args, **kwargs)
        if "BROKEN_PAGE" in (text or ""):
            raise ValueError("simulated extraction failure")
        return text

    monkeypatch.setattr(PageObject, "extract_text", fail_on_marked_page)

    report = ingest_pdf(source)

    assert report["page_count"] == 3
    assert report["pages_with_text"] == 2
    assert report["empty_pages"] == 0
    assert report["failed_pages"] == 1
    assert report["status"] == "needs_review"
    assert report["warnings"]
    assert [page["page_number"] for page in report["pages"]] == [1, 2, 3]
    assert report["pages"][1]["status"] == "error"
    assert report["pages"][1]["text"] == ""
    assert "simulated extraction failure" in report["pages"][1]["error"]
    assert "First page survives." in report["pages"][0]["text"]
    assert "Third page survives." in report["pages"][2]["text"]


def test_write_report_refuses_to_destroy_an_existing_file(make_pdf, tmp_path):
    report = ingest_pdf(make_pdf(["A small input."]))
    destination = tmp_path / "existing.json"
    original_bytes = b'{"keep": "this existing result"}\n'
    destination.write_bytes(original_bytes)

    with pytest.raises(FileExistsError):
        write_report(report, destination)

    assert destination.read_bytes() == original_bytes
