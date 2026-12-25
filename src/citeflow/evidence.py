"""Find additional passages for the reader. Relevance is not proof of an answer."""

import re

from citeflow.retrieval import Index, Passage, tokens

# Avoid cutting sentences between an author's name and the citation year.
_SENTENCE = re.compile(r"(?<!\bet al)(?<!\bFig)(?<!\b[A-Z])[.?!](?=\s+[A-Z])")


def paragraphs(pages):
    """Preserve offsets even when a PDF uses single line breaks for every line."""
    for page in pages:
        text = page["text"]
        start = 0
        number = page["page_number"]
        for boundary in re.finditer(r"\n[ \t]*\n+|\Z", text):
            stop = boundary.start()
            while start < stop:
                while start < stop and text[start].isspace():
                    start += 1
                if start >= stop:
                    break
                end = min(start + 900, stop)
                if end < stop:
                    # Prefer a full sentence. Keep overlap for mid-sentence splits.
                    boundaries = list(_SENTENCE.finditer(text, start + 390, end))
                    if boundaries:
                        end = boundaries[-1].end()
                raw = text[start:end].rstrip()
                if len(tokens(raw)) >= 8:
                    yield Passage(
                        f"{number:04}-{start:08}",
                        "temporary",
                        "",
                        number,
                        start,
                        start + len(raw),
                        raw,
                    )
                if end < stop and not raw.endswith((".", "!", "?")):
                    start = end - 100
                    while start < end and not text[start].isspace():
                        start += 1
                else:
                    start = end
            start = boundary.end()


_FILLER = set(
    "the and for with did was does are how what which where when why from "
    "this that they their authors study paper".split()
)


def preview(question, raw):
    """Show a useful sentence even if the window starts partway down a column."""
    text = re.sub(r"([^\W\d_])-\s*\n\s*(?=[a-z])", r"\1", raw)
    text = " ".join(text.split())
    focus = {t for t in tokens(question) if len(t) > 2} - _FILLER
    parts = [
        t
        for t in re.split(r"(?<!et al\.)(?<=[.?!])\s+(?=[A-Z-])", text)
        if t[:1].isupper() and t.endswith((".", "?", "!")) and len(tokens(t)) >= 6
    ]
    return max(parts, key=lambda t: len(focus.intersection(tokens(t))), default=text)


def find_evidence(pages, question, model):
    """Score a bounded candidate set, and return original spans, never model-written facts."""
    candidates = Index(list(paragraphs(pages))).search(question, "bm25", 12)
    if not candidates:
        return []
    excerpts = [hit.passage for hit in candidates]
    display = [" ".join(p.text.split()) for p in excerpts]
    scores = model.scores(question, display)
    selected = []
    seen = set()
    for i in sorted(range(len(excerpts)), key=lambda i: -scores[i]):
        if scores[i] < -3 or display[i] in seen:
            continue
        p = excerpts[i]
        selected.append(
            {
                "text": preview(question, p.text),
                "source": {
                    "text": p.text,
                    "page_number": p.page_number,
                    "char_start": p.char_start,
                    "char_end": p.char_end,
                },
            }
        )
        seen.add(display[i])
        if len(selected) == 3:
            break
    return selected
