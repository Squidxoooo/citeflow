"""Split paper text while keeping exact physical page offsets."""

import re
from collections import Counter
from dataclasses import asdict, dataclass

SECTIONS = {
    "purpose": r"abstract|summary|overview|introduction|background|objective[s]?|motivation",
    "method": (
        r"(?:materials and )?methods?|methodology|approach|experimental setup|study "
        r"design|implementation|data collection"
    ),
    "results": r"results?(?: and discussion)?|findings|evaluation|experiments|outcomes?",
    "use": r"applications?|use cases?|key features|capabilities|features",
    "limits": r"(?:study )?limitations?(?: and future work)?|threats to validity|future work",
    "discussion": (
        r"discussion(?: and conclusions?)?|conclusions?|concluding remarks|"
        r"implications|interpretation"
    ),
}
MARKER = re.compile(
    r"(?im)^[ \t]*(?:\d+(?:\.\d+)*[. ]+)?("
    + "|".join(SECTIONS.values())
    + r")[ \t]*(?:[:.][ \t]*|\r?$)"
)

# A numbered heading is also a sentence boundary, even if its topic isn't
# one of the conventional IMRaD sections. Ignore TOC rows with trailing pages.
NUMBERED = re.compile(
    r"(?m)^[ \t]*(?P<number>\d{1,2}(?:\.\d{1,2})*)\.?[ \t]+"
    r"(?P<title>[A-Z][\w &/,’()–:-]{1,75}[a-zA-Z)])[ \t]*$"
)
APPENDIX = re.compile(
    r"(?im)^[ \t]*(?:\d+\.?[ \t]+)?(?:appendi(?:x|ces)|supplementary (?:material|information))"
    r"(?:[ :.-][^\n]{0,75})?$|(?-i:^[A-H]\.? [A-Z][A-Za-z -]{5,65}$)"
)
STOP = set(
    "a an and are as at be been by can for from has have in into is it its of on or "
    "our that the their these this to was we were which will with".split()
)
BODY = re.compile(r"(?im)^\s*(?:\d+[.\s]+)?(?:abstract|summary|introduction)\s*[:.]?\s*$")
REFERENCES = re.compile(
    r"(?im)^\s*(?:\d+[.\s]+)?(?:references|bibliography|acknowledg[e]?ments|"
    r"funding|declarations|conflicts? of interest|author contributions)\s*$"
)
BOUNDARY = re.compile(
    r'(?<!\b[A-Z]\.)(?<!i\.e\.)(?<!e\.g\.)(?<=[.!?])\s+(?=[A-Za-z“"(])|\n[ \t]*\n|•\s*|\n-\s*\n?'
    r"|(?<=[a-z]\.)(?=[A-Z][a-z]+\b)|(?<=[a-z)][.!?])(?:[¹²³⁴⁵⁶⁷⁸⁹⁰]+|\d{1,2})(?=\s+[A-Z])"
    r"|(?:^|(?<=\n)|(?<=[.?!])\s+|(?<=[A-Z]{2})[ \t]+)\d{1,2}[.)]\s+(?=[A-Z])"
)
ROMAN_HEADING = re.compile(r"(?m)^[IVXL]+\. [A-Z][A-Z &-]{3,64}$")
FOOTER = re.compile(r"(?im)^.{0,100}\(\d{4}\)\. [^\n]*Journal of Open Source Software")


@dataclass(frozen=True)
class Excerpt:
    page_number: int
    char_start: int
    char_end: int
    text: str


# Clean display text separately. The source text and offsets always refer to the PDF.
CITATION = re.compile(
    r"\s*\[\d[\d ,–-]*\](?=\s|[.,]|$)|"
    r"\s*\([A-Z][^()\d]{1,70}\b(?:19|20)\d{2}[a-z]?\)"
)
HEADING = re.compile(
    r"(?i)^(?:abstract|summary|introduction|executive summary|overview|"
    r"key (?:findings|features)|background|conclusion[s]?)\s*[:.\n]\s*"
)
PAGE_HEADER = re.compile(r"(?i)\A[^.!?\n]{0,110}?\bpage\s+\d+(?:\s+of\s+\d+)?\b[ \t]*")
NOISE = re.compile(
    r"(?i)^(?:fig(?:ure)?\.?|table|section|chapter)\s+\d+|"
    r"\b(?:conflicts? of interest|ethics approval|doi:|https?://|copyright|"
    r"all rights reserved|creative commons|"
    r"submitted:|journal of open source software|arxiv:)"
)
TABLE_ROW = re.compile(
    r"^([A-Z][\w&+/-]*(?: (?:[A-Z][\w&+/-]*|&)){0,5}) "
    r"(Matches|Shows|Summari[sz]es|Lets|Uses|Provides|Allows|Helps|Tracks|Keeps|"
    r"Displays|Enables|Finds|Records|Sends|Supports|Creates|Checks|Stores)\b"
)


# Prefer a question the authors actually set out to answer over general background.
SCOPE = re.compile(
    r"(?i)^(?:to (?:study|examine|explore|investigate|understand|assess|"
    r"measure) [^,]{4,110}, (?:we|the authors)\b|"
    r"(?:this|the) (?:report|article|paper|study|review|work) (?:aims|"
    r"investigates|examines|presents|studies|analy[sz]es|explores|compares|"
    r"addresses)\b|"
    r"in this (?:report|work|analysis|review),? we (?:study|analy[sz]e|"
    r"examine|investigate|present|explore)\b)"
)
AIM = re.compile(
    r"(?i)^(?:we (?:aim(?:ed)?|sought|set out) to (?:test|assess|examine|determine)|"
    r"we (?:study|investigate[d]?|examine[d]?|propose[d]?|present|introduce)|"
    r"(?:the authors|this (?:paper|study|work)) (?:examine|explore|investigate|assess|"
    r"test|introduce|present|propose|evaluate|study)\w*)\b"
)
DEPENDENT = re.compile(
    r"(?i)^(?:the (?:first|second|third|latter|former|result) (?:is|was)|"
    r"(?:nevertheless|however|moreover|additionally|thus|therefore),? (?:it|they|this|these)|"
    r"(?:it|they|their|its|these|those|such|this) (?:is|can|could|has|are|would|may|will)|"
    r"for example,|i (?:am|can|have)|[0-9]+\s+[0-9]+\s+)"
)


def concise(text):
    """Conservative edits for recurring academic constructions, before ranking."""
    text = re.sub(
        r"(?i)^we (?:were |are )?(?:therefore )?(?:intrigued|interested) to "
        r"(?:see|know|find out) (how|whether) ",
        r"The authors examine \1 ",
        text,
    )
    if text.startswith("The authors examine "):
        text = re.sub(r", (?:in order )?to (?:assess|test) whether .+$", ".", text)
    text = re.sub(
        r"^(?:To (?:simulate|evaluate|test|measure) [^,]{5,80}, )?the (first |lead )?author(s?) "
        r"(?:\(and [^)]{1,50}\) )?provided ([\w.-]+) with (\d+ .+?) "
        r"which (?:are|were) (?:openly |publicly )?available .+$",
        r"The \1author\2 gave \3 \4.",
        text,
        flags=re.I,
    )
    # Retain both the numerator and denominator. Never calculate or infer a missing value.
    match = re.fullmatch(
        r"(?:.{0,120} (?:showed|revealed|found) that )?([\w.-]+) was correct (?:only )?"
        r"(\d+(?:\.\d+)?%) of the time \((\d+)/(\d+)\)\.",
        text,
    )
    if match:
        subject, rate, count, total = match.groups()
        return f"{subject} was correct in {count} of {total} cases ({rate})."
    text = re.sub(
        r"^In summary, (although [^,]{10,100}), including [^,]+, (our .+)$",
        r"\1, \2",
        text,
    )
    text = re.sub(r"^Here we show that ", "The authors show that ", text)
    text = re.sub(r"^Specifically, we train ", "The authors train ", text)
    text = re.sub(r"^We would (?:therefore )?urge caution", "The authors urge caution", text)
    text = re.sub(r"^The [^:]{5,75} cannot be overemphasi[sz]ed: ", "", text)
    text = re.sub(
        r"^We (present|introduce|investigate|propose|study|evaluate|examine) ",
        r"The authors \1 ",
        text,
    )
    if text.startswith("although "):
        text = "Although " + text[9:]
    if text.startswith("what "):
        text = "What " + text[5:]
    text = re.sub(
        r"\bour preliminary analysis suggests that", "the authors’ early results suggest", text
    )
    text = re.sub(r"\bin the setting of (an? [^,.]{0,50}exam)\b", r"on \1", text)
    text = text.replace("is presently capable of providing", "can produce")
    text = text.replace("is currently far from demonstrating", "falls well short of showing")
    return text


def readable(text: str) -> str:
    """Rejoin wrapped words and remove common inline reference markers."""
    text = re.sub(
        r"(?i)\b(privacy|high|low|well|real|large|fine|multi|self|task)-[ \t]*\n[ "
        r"\t]*(?=(?:preserving|quality|level|time|scale|tuning|specific|world|"
        r"attention|known|cost|based)\b)",
        r"\1-",
        text,
    )
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=[a-z]+-[A-Z])", "-", text)
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=[a-z])", "", text)
    text = " ".join(text.split())
    text = CITATION.sub("", text)
    # Repeated inline footnote numbers attached to a word at sentence end.
    text = re.sub(r"(?<=[a-z]{4})\d{1,2}(?:,\d{1,2}){2,}(?=\.$)", "", text)
    text = re.sub(r"\s*\(https?://[^)]{1,240}\)", "", text)
    text = re.sub(r"(?<=[a-z])- (?=[A-Z]{2,}\b)", "", text)
    text = re.sub(r",\s*(?=[,.])", "", text)
    text = re.sub(r"^(?:For these reasons|In this (?:paper|study)),? we ", "We ", text)
    text = re.sub(r"^Finally,? (\w)", lambda m: m[1].upper(), text)
    text = re.sub(r"^This allows ([A-Z][\w-]+) to ", r"\1 can ", text)

    def as_sentence(row):
        label, verb = row.groups()
        # Extracted two-column tables often concatenate a label with its description.
        # Preserve the full label in the linked evidence, even for redundant headings.
        if label.endswith("ing") and verb.lower().startswith(label.split()[-1][:-3].lower()):
            return f"It {verb.lower()}"
        if label.endswith(("s", "ing")) or " & " in label:
            label += " feature"
        return f"The {label} {verb.lower()}"

    if re.match(r"^(?:Performs|Provides|Proposes|Describes|Uses|Shows) ", text):
        text = "It " + text[0].lower() + text[1:]
    return concise(TABLE_ROW.sub(as_sentence, text))


def sentences(pages, *, include_appendix=False):
    # A running header may end in the page number with no space. Strip it
    # only if the same prefix recurs with different physical page numbers.
    def margin(page):
        first = page["text"].partition("\n")[0].strip()
        return first.removesuffix(str(page["page_number"])).rstrip()

    margins = Counter(
        line
        for p in pages
        if 3 < len(line := margin(p)) < 110
        and not line.endswith((".", "!", "?"))
        and not MARKER.fullmatch(line)
    )

    in_references = False
    for page in pages:
        text = page["text"]
        start = 0
        if page["page_number"] == 1:
            heading = BODY.search(text)
            if heading:
                start = heading.end()
        if not start:
            header = PAGE_HEADER.match(text)
            if header:
                start = header.end()
            elif margins[margin(page)] > 1:
                start = len(text.partition("\n")[0])
        if in_references:
            appendix = APPENDIX.search(text, start)
            if not appendix:
                continue
            start = appendix.start()
            in_references = False
        references = REFERENCES.search(text, start)
        end = references.start() if references else len(text)
        footer = FOOTER.search(text, start, end)
        if footer:
            end = footer.start()
        # Line-wrapped URL components can contain spaces after every period.
        # Mask them for boundary detection without shifting any source offset.
        masked = re.sub(r"\(https?://[^)]{1,240}\)", lambda m: "x" * len(m[0]), text)
        separators = sorted(
            (m.start(), m.end())
            for pattern in (MARKER, BOUNDARY, NUMBERED, ROMAN_HEADING)
            for m in pattern.finditer(masked, start, end)
        )
        for stop, resume in [*separators, (end, end)]:
            if stop < start:
                start = max(start, resume)
                continue
            raw = text[start:stop]
            sentence = HEADING.sub("", raw.strip()).strip()
            left = start + len(raw.rstrip()) - len(sentence)
            # Ignore a parenthesized link when judging the sentence. Keep it in the quote.
            content = masked[left : left + len(sentence)]
            if 3 <= len(sentence.split()) and len(sentence) <= 1200 and not NOISE.search(content):
                yield Excerpt(page["page_number"], left, left + len(sentence), sentence)
            start = resume
        if references:
            if not include_appendix:
                break
            in_references = True


def line(excerpt):
    return {"text": readable(excerpt.text), "source": asdict(excerpt)}
