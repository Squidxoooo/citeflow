"""Check that chunk boundaries preserve the exact page text they reference."""

import copy
import hashlib
import re

import pytest

from citeflow.chunking import ChunkingError, chunk_document, load_ingestion_report


def report_for(*texts):
    """Build a valid ingestion-shaped input for precise string-boundary tests."""
    pages = [
        {
            "page_number": number,
            "text": text,
            "status": "ok" if text.strip() else "empty",
            "error": None,
        }
        for number, text in enumerate(texts, start=1)
    ]
    empty_pages = sum(page["status"] == "empty" for page in pages)
    return {
        "schema_version": 1,
        "document_id": hashlib.sha256(b"chunk boundary test source").hexdigest(),
        "source_filename": "fixture.pdf",
        "source_bytes": 123,
        "parser": {"name": "pypdf", "version": "fixture", "text_extraction_mode": "plain"},
        "status": "needs_review" if empty_pages else "ok",
        "page_count": len(pages),
        "pages_with_text": len(pages) - empty_pages,
        "empty_pages": empty_pages,
        "failed_pages": 0,
        "warnings": ["Inspect empty source pages."] if empty_pages else [],
        "pages": pages,
    }


def test_exact_windows_cover_text_and_preserve_overlap():
    source = report_for("abcdefghijklmnopqrst")

    result = chunk_document(source, chunk_size=8, overlap=2)

    assert result["artifact_type"] == "chunks"
    assert result["schema_version"] == 1
    assert result["document_id"] == source["document_id"]
    assert result["source_parser"] == source["parser"]
    assert result["chunker"] == {
        "name": "fixed_character_windows",
        "version": 1,
        "chunk_size": 8,
        "overlap": 2,
        "offset_unit": "unicode_code_points",
    }
    assert result["status"] == "ok"
    assert result["page_count"] == result["pages_chunked"] == 1
    assert result["chunk_count"] == 3
    assert result["skipped_pages"] == []
    assert [(chunk["char_start"], chunk["char_end"]) for chunk in result["chunks"]] == [
        (0, 8),
        (6, 14),
        (12, 20),
    ]
    covered = set()
    for chunk in result["chunks"]:
        start, end = chunk["char_start"], chunk["char_end"]
        assert chunk["page_number"] == 1
        assert chunk["document_id"] == source["document_id"]
        assert chunk["text"] == source["pages"][0]["text"][start:end]
        assert re.fullmatch(r"[0-9a-f]{64}", chunk["chunk_id"])
        covered.update(range(start, end))
    assert covered == set(range(20))
    assert result["chunks"][0]["text"][-2:] == result["chunks"][1]["text"][:2]


@pytest.mark.parametrize("text, expected_count", [("abcdefgh", 1), ("abcdefghijklmn", 2)])
def test_final_window_does_not_create_an_extra_overlap_only_chunk(text, expected_count):
    result = chunk_document(report_for(text), chunk_size=8, overlap=2)

    assert result["chunk_count"] == expected_count
    assert result["chunks"][-1]["char_end"] == len(text)


def test_chunks_stay_on_their_pages_and_skipped_pages_remain_visible():
    source = report_for("FIRST", "", "", "FOURTH")
    source["pages"][2].update(status="error", error="fixture extraction failure")
    source["empty_pages"] = 1
    source["failed_pages"] = 1
    source["warnings"].append("Source page 3 failed extraction.")
    before = copy.deepcopy(source)

    result = chunk_document(source, chunk_size=20, overlap=0)

    assert source == before
    assert [(chunk["page_number"], chunk["text"]) for chunk in result["chunks"]] == [
        (1, "FIRST"),
        (4, "FOURTH"),
    ]
    assert result["pages_chunked"] == 2
    assert result["page_count"] == 4
    assert result["skipped_pages"] == [
        {"page_number": 2, "status": "empty"},
        {"page_number": 3, "status": "error"},
    ]
    assert result["status"] == "needs_review"
    assert all(warning in result["warnings"] for warning in source["warnings"])


def test_unicode_offsets_are_python_character_offsets_not_encoded_bytes():
    source = report_for("Aé🙂βकZ")

    result = chunk_document(source, chunk_size=3, overlap=1)

    assert [chunk["text"] for chunk in result["chunks"]] == ["Aé🙂", "🙂βक", "कZ"]
    for chunk in result["chunks"]:
        assert chunk["text"] == source["pages"][0]["text"][chunk["char_start"] : chunk["char_end"]]


def test_ids_are_repeatable_filename_independent_and_content_specific():
    source = report_for("SAME TEXT", "SAME TEXT")
    first = chunk_document(source, chunk_size=20, overlap=0)
    renamed = copy.deepcopy(source)
    renamed["source_filename"] = "renamed.pdf"
    changed = copy.deepcopy(source)
    changed["pages"][0]["text"] = "NEW  TEXT"
    other_document = copy.deepcopy(source)
    other_document["document_id"] = hashlib.sha256(b"a different PDF").hexdigest()

    repeated = chunk_document(source, chunk_size=20, overlap=0)
    renamed_result = chunk_document(renamed, chunk_size=20, overlap=0)
    changed_result = chunk_document(changed, chunk_size=20, overlap=0)
    other_result = chunk_document(other_document, chunk_size=20, overlap=0)
    repeated_passage = chunk_document(report_for("aaaaaaaaaaaaaaaa"), chunk_size=8, overlap=0)

    assert repeated == first
    assert [item["chunk_id"] for item in renamed_result["chunks"]] == [
        item["chunk_id"] for item in first["chunks"]
    ]
    assert first["chunks"][0]["chunk_id"] != first["chunks"][1]["chunk_id"]
    assert first["chunks"][0]["chunk_id"] != changed_result["chunks"][0]["chunk_id"]
    assert first["chunks"][0]["chunk_id"] != other_result["chunks"][0]["chunk_id"]
    assert repeated_passage["chunks"][0]["chunk_id"] != repeated_passage["chunks"][1]["chunk_id"]


def test_whitespace_only_windows_are_omitted_without_rewriting_text():
    source = report_for("                evidence")

    result = chunk_document(source, chunk_size=8, overlap=0)

    assert result["chunk_count"] == 1
    assert result["chunks"][0]["char_start"] == 16
    assert result["chunks"][0]["text"] == "evidence"


@pytest.mark.parametrize("chunk_size, overlap", [(0, 0), (8, -1), (8, 8), (True, 0), (8, False)])
def test_invalid_window_settings_fail_clearly(chunk_size, overlap):
    with pytest.raises(ChunkingError) as caught:
        chunk_document(report_for("Some text."), chunk_size=chunk_size, overlap=overlap)

    assert str(caught.value).strip()


@pytest.mark.parametrize("defect", ["schema", "document_id", "page_number", "text"])
def test_invalid_source_references_are_rejected(defect):
    source = report_for("A source passage.")
    if defect == "schema":
        source["schema_version"] = 999
    elif defect == "document_id":
        source["document_id"] = "not-a-source-hash"
    elif defect == "page_number":
        source["pages"][0]["page_number"] = 2
    else:
        source["pages"][0]["text"] = 123

    with pytest.raises(ChunkingError) as caught:
        chunk_document(source)

    assert str(caught.value).strip()


def test_malformed_json_reports_a_load_error(tmp_path):
    source = tmp_path / "invalid.json"
    source.write_text('{"pages": [', encoding="utf-8")

    with pytest.raises(ChunkingError) as caught:
        load_ingestion_report(source)

    assert str(caught.value).strip()


def test_a_document_without_usable_text_cannot_produce_chunks():
    source = report_for("", "   ")

    with pytest.raises(ChunkingError) as caught:
        chunk_document(source)

    assert str(caught.value).strip()
