"""Build exact source slices for the sentence reader and its development experiment."""

import re

BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Z])|\n-\n|\nSummary\n|\nReferences\n|\n• ")


def reader_contexts(text: str, *, neighbors: bool = False):
    """Preserve whitespace and never cross a section delimiter or passage boundary."""
    if not neighbors:
        # Reproduce the release reader exactly, including its separator ordering.
        for sentence in BOUNDARY.split(text):
            size = len(sentence.split())
            if size >= 5 and (sentence[-1:] in ".!?)" or size > 12):
                yield sentence
        return
    start = 0
    spans = []
    # Match entire section headings before the more general whitespace separator.
    separators = re.compile(r"\n-\n|\nSummary\n|\nReferences\n|\n• |(?<=[.!?])\s+(?=[A-Z])")
    for match in separators.finditer(text):
        spans.append((start, match.start(), match.group().isspace()))
        start = match.end()
    spans.append((start, len(text), False))
    emitted = set()
    for i, (left, right, connects_next) in enumerate(spans):
        sentence = text[left:right]
        size = len(sentence.split())
        if size < 5 or (sentence[-1:] not in ".!?)" and size <= 12):
            continue
        if i and spans[i - 1][2]:
            left = spans[i - 1][0]
        if connects_next:
            right = spans[i + 1][1]
        if (left, right) not in emitted:
            yield text[left:right]
            emitted.add((left, right))
