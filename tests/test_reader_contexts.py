from citeflow.reader_contexts import reader_contexts


def test_adjacent_sentences_retain_original_offsets_and_whitespace():
    sentences = [
        "A model learns a representation.",
        "It uses a simple\nencoder.",
        "Several other architectures were considered.",
    ]
    text = "  ".join(sentences)
    assert list(reader_contexts(text)) == sentences
    regions = list(reader_contexts(text, neighbors=True))
    assert regions == ["  ".join(sentences[:2]), text, "  ".join(sentences[1:])]
    assert all(region in text for region in regions)


def test_never_expands_past_section_or_repeats_same_window():
    body = "A small study reported an association. The comparison used two separate estimators."
    refs = "The authors cite their prior publications."
    text = body + "\nReferences\n" + refs
    assert list(reader_contexts(text, neighbors=True)) == [body, refs]
