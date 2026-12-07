from citeflow.summary import summarize


def test_summary_keeps_original_offsets_and_discards_redundant_material():
    original = [
        "Authors and licensing metadata.\nAbstract\nCoasts 🌊 absorb heat. "
        "Estuaries release stored heat more slowly. Estuaries release stored heat more slowly.",
        "Ocean sensors record change every hour.\nReferences\nA cited title about heat and oceans.",
        "This page continues the bibliography.",
    ]
    result = summarize(
        {
            "document_id": "sample",
            "source_filename": "oceans.pdf",
            "pages": [{"page_number": i, "text": s} for i, s in enumerate(original, 1)],
            "warnings": [],
        }
    )
    selected = result["excerpts"]
    assert 1 <= len(selected) <= 3
    assert len({e["text"] for e in selected}) == len(selected)
    for e in selected:
        assert original[e["page_number"] - 1][e["char_start"] : e["char_end"]] == e["text"]
        assert all(
            t not in e["text"] for t in ("metadata", "References", "bibliography", "cited title")
        )


def test_empty_or_image_page_has_no_extractive_summary():
    report = {
        "document_id": "empty",
        "source_filename": "scan.pdf",
        "warnings": ["Image only."],
        "pages": [{"page_number": 1, "text": ""}],
    }
    result = summarize(report)
    assert result["excerpts"] == []
    assert result["warnings"] == report["warnings"]
