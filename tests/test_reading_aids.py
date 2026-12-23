from citeflow.paper_text import readable, sentences
from citeflow.passages import explain_selection, selection_terms
from citeflow.summary import summarize


def test_report_with_cover_sheet_and_repeated_overview_subtitles():
    pages = ["Regional rail use\nAnnual travel report"]
    pages += [
        "Introduction\nRidership rose most in places with few other transport options.1 "
        "We examine how rail access affects commuting in remote towns."
    ]
    pages += [
        "Only includes requests with at least 1% frequency for that country. "
        "We find a small improvement in regional sales of 18%."
    ]
    pages += [
        "Chapter 1:\nCommutes over time\nOverview\n"
        "We analyzed travel diaries across all participating towns over seven years."
    ]
    pages += [
        "the most remote places had fewer visitors in winter. "
        "The team counted passengers each morning and afternoon."
    ]
    pages += [
        "Chapter 2:\nJourneys across the\nregion\nOverview\n"
        "Travel time fell from 50 to 42 minutes in northern towns."
    ]
    pages += ["Model fit: Monthly travel is a very important model in the region."] * 5
    pages += ["Concluding remarks\nThe final results suggest that rail access matters for workers."]
    pages = [
        {"page_number": i, "text": f"Travel survey report{i}\n{p}"} for i, p in enumerate(pages, 1)
    ]
    s = summarize(
        {
            "source_filename": "survey.pdf",
            "document_id": "survey",
            "pages": pages,
            "metadata": {"title": "Regional rail use"},
            "warnings": [],
        }
    )
    assert "commuting" in s["overview"]["text"]
    assert [ch["heading"] for ch in s["outline"]] == [
        "Introduction",
        "Commutes over time",
        "Journeys across the region",
        "Concluding remarks",
    ]
    assert {line["source"]["page_number"] for line in s["outline"][0]["lines"]} == {2}
    assert (
        "travel diaries"
        in next(g for g in s["sections"] if g["kind"] == "method")["lines"][0]["text"]
    )
    for group in s["outline"] + s["sections"]:
        for item in group["lines"]:
            assert all(
                word not in item["text"] for word in ("Only includes", "Model fit", "report5")
            )
            cite = item["source"]
            text = pages[cite["page_number"] - 1]["text"]
            assert text[cite["char_start"] : cite["char_end"]] == cite["text"]


def test_footnotes_do_not_merge_paragraphs_or_shift_offsets():
    text = "The participants walked an average of four miles.12 Some participants cycled."
    first, second = sentences([{"page_number": 1, "text": text}])
    assert first.text.endswith("miles.")
    assert text[second.char_start : second.char_end] == second.text == "Some participants cycled."
    assert readable("A privacy-\npreserving survey.") == "A privacy-preserving survey."


def test_paragraph_preserves_values_uncertainty_and_contrast():
    text = (
        "In the US alone, 40% of employees report using AI at work, "
        "up from 20% in 2023 two years ago.1 "
        "This may not be associated with a reduction in hours."
    )
    aid = explain_selection(text)
    assert "40% of employees say they use AI" in aid["simple"]
    assert "20% in 2023" in aid["simple"]
    assert "may not" in aid["simple"]
    assert "AI" in {t["term"] for t in aid["terms"]}
    assert (
        "was linked to" in explain_selection("Sleep was associated with better recall.")["simple"]
    )
    assert (
        "2 of 4"
        in explain_selection(
            "We observed a decline in 8 of 12 groups, including 2 of 4 test groups."
        )["simple"]
    )


def test_glossary_prefers_specific_phrases_and_avoids_ambiguous_uses():
    assert selection_terms("deployment of frontier AI")[0]["term"] == "frontier AI"
    assert selection_terms("traditional inference in survey statistics") == []
    assert selection_terms("a family waiting for adoption") == []
    assert selection_terms("statistically significant")[0]["term"] == "statistically significant"
    assert selection_terms("What is precision in machining?") == []


def test_citation_and_qualifiers_survive_simplification():
    text = "We trained additional models on images (Brown et al., 2022), using 18 categories."
    simple = explain_selection(text)["simple"]
    assert "2022" in simple and "18 categories" in simple and "extra models" in simple
    conditional = (
        "If the two systems can outperform the baseline, the overall cost may fall, "
        "and the remaining customers could benefit from the faster processing."
    )
    simple = explain_selection(conditional)["simple"]
    assert simple.startswith("If ") and "may" in simple
    assert ", and the remaining customers could" in simple
