"""Build a section-aware reading guide and a short glossary."""

import re
from dataclasses import asdict, dataclass

from citeflow.paper_text import (
    DEPENDENT,
    MARKER,
    NUMBERED,
    SECTIONS,
    STOP,
    Excerpt,
    readable,
    sentences,
)
from citeflow.retrieval import tokens

HEADINGS = {
    "purpose": "What the paper explores",
    "method": "How it works",
    "results": "What the authors found",
    "use": "What you can do with it",
    "discussion": "What the authors conclude",
    "limits": "Limits and open questions",
    "other": "Further details",
}
CUES = {
    "limits": (
        r"\b(?:limitations?|limited (?:by|to)|could be invalidated|did not (?:assess|test|measure)|"
        r"remains? unclear|future work|small sample|caution)\b"
    ),
    "results": (
        r"\b(?:we (?:found|observed)|results? (?:show|suggest)|outperformed|improved|"
        r"reduced|increased|decreased|achieved|faster than|higher than|lower than|"
        r"was correct in|correctly (?:identified|predicted)|accuracy)\b"
    ),
    "method": (
        r"\b(?:we performed|performs|collected|surveyed|assigned|recruited|measured|"
        r"randomized|compared|evaluated|we used|we applied|was plotted|is "
        r"plotted|by storing|implements|gave .{1,60} \d+\w*|we trained|we implemented)\b"
    ),
    "use": (
        r"\b(?:allows|offers|includes?|supports?|enables?|users can|can be used|"
        r"features?|applied to|provides|lets|displays)\b"
    ),
    "discussion": (
        r"\b(?:implications?|suggests? that|conclude|highlights? the need|may help|"
        r"benefit)\b"
    ),
    "purpose": (
        r"\b(?:aims?|presents?|introduce|introduces|propose|investigate|study "
        r"examines|purpose|objective|designed to|helps)\b"
    ),
}
SKIP = re.compile(
    r"(?i)\b(?:github|archived|contributors?|license|corresponding author|for "
    r"details|et al\.\s*$|we thank)\b|\b(?:see|at|of|in|to|by)\.$"
)
PROMPTS = {
    "purpose": "What is the main idea?",
    "method": "How does it work?",
    "results": "What were the main findings?",
    "use": "What could I use this for?",
    "limits": "What are the limitations?",
    "discussion": "Why do these findings matter?",
}


@dataclass(frozen=True)
class Unit:
    source: Excerpt
    text: str
    section: str
    explicit: bool


def units(pages, *, include_appendix=False):
    # Keep offsets in the original page. A section can continue across a page break.
    section = ""
    current = None
    markers = []
    cursor = 0
    for source in sentences(pages, include_appendix=include_appendix):
        if current != source.page_number:
            current = source.page_number
            page = pages[current - 1]["text"]
            markers = sorted(
                [*NUMBERED.finditer(page), *MARKER.finditer(page)], key=lambda m: m.start()
            )
            cursor = 0
        while cursor < len(markers) and markers[cursor].start() <= source.char_start:
            match = markers[cursor]
            if match.re == MARKER:
                section = next(k for k, v in SECTIONS.items() if re.fullmatch(v, match[1], re.I))
            elif "." not in match["number"]:
                section = ""
            cursor += 1
        text = readable(source.text)
        if not 3 <= len(text.split()) <= 110 or text.isupper() or SKIP.search(text):
            continue
        if section in {"", "purpose"} and DEPENDENT.search(text):
            continue
        if re.search(
            r"[“”]|(?:^|\s)[·©]|(?:European |American )?Journal of |"
            r"conflicts? of interest|ethics approval|we thank",
            text,
            re.I,
        ):
            continue
        if text.count("(") != text.count(")") or text.endswith((",", ":")):
            continue
        cue = next((key for key, pattern in CUES.items() if re.search(pattern, text, re.I)), "")
        kind = section if section and section != "purpose" else cue or section or "other"
        if not section and not cue and not text.endswith((".", "!", "?", "”")):
            continue
        if re.match(r"^(In summary,|In conclusion,|Although .+the authors’ early results)", text):
            kind = "discussion"
        if cue == "limits":
            kind = cue
        yield Unit(source, text, kind, section == kind)


def source_line(unit):
    return {"text": unit.text, "source": asdict(unit.source)}


def _research_score(item, kind, score):
    """Favor broad findings in the abstract and explicitly labeled caveats in longer works."""
    if kind == "use" and not re.search(
        r"(?i)\b(?:users can|can be used to|suitable for|designed to support|"
        r"enables? (?:users|people))\b",
        item.text,
    ):
        return None
    if (
        kind == "discussion"
        and not item.explicit
        and not re.search(r"(?i)\b(?:conclude|in conclusion)\b", item.text)
    ):
        return None
    if (
        kind == "limits"
        and not item.explicit
        and not re.search(
            r"(?i)\b(?:limitations? (?:to|of|is)|struggle|may fail|cannot reliably|future work|"
            r"remains? unclear|did not (?:assess|test)|small sample)\b",
            item.text,
        )
    ):
        return None
    score += 3 * (item.source.page_number == 1 and kind in {"results", "method", "use"})
    score += 3 * bool(
        re.search(
            r"(?i)\b(?:\d+ of \d+|struggle with|is limited by|reaches?|"
            r"state[ -]of[ -]the[ -]art)\b",
            item.text,
        )
    )
    score += 1.5 * (item.source.page_number <= 2 and kind == "results")
    score -= 2 * (
        kind == "method"
        and not re.search(r"(?i)\b(?:we|our|the authors|the model|were trained)\b", item.text)
    )
    score -= 2 * (
        kind == "results"
        and not re.search(
            r"(?i)\b(?:find|found|achieve|achieves|outperforms?|shows?|results|accuracy|performance)\b",
            item.text,
        )
    )
    score += 4 * (item.explicit and kind in {"limits", "discussion"})
    score += 2 * bool(
        re.search(
            r"(?i)^(?:we (?:trained|find|evaluate|found)|"
            r"the authors (?:train|evaluate)|"
            r"our (?:results|experiments)|experiments on|evaluation on)",
            item.text,
        )
    )
    score += 1.5 * bool(
        re.search(r"(?i)\b(?:outperforms?|state of the art|achieves?)\b", item.text)
    )
    score -= 2 * bool(re.search(r"(?i)\b(?:this|these|those)\b", item.text))
    return score


def guide(report, overview, *, candidates=None):
    """Prefer explicit research sections. Never invent missing results or limitations."""
    choices = {}
    seen = set()
    lead = overview["text"] if overview else ""
    if lead:
        seen.add(tuple(tokens(lead)))
    for item in candidates if candidates is not None else units(report["pages"]):
        words = tuple(tokens(item.text))
        if words in seen or not 3 <= len(words) <= 65:
            continue
        seen.add(words)
        if not item.text.endswith((".", "!", "?", "”")) and len(words) < 10:
            continue
        if re.match(r"^[A-Z0-9]+: [A-Z]", item.text):
            continue
        kind = item.section
        if kind == "purpose" and lead:
            kind = "other"
        score = (
            int(item.explicit)
            + int(bool(re.search(r"\d[%., ]", item.text)))
            + 1.7 * int(bool(re.search(r"\d(?:\.\d+)?%|\d+ of \d+", item.text)))
            + int(bool(re.search(CUES.get(kind, r"(?!)"), item.text, re.I)))
            - 0.02 * abs(len(words) - 20)
            - 0.5 * int(bool(re.match(r"^(?:These|They|This|It) ", item.text)))
            - 0.4 * int(bool(re.search(r"\b(?:19|20)\d{2}\b", item.text)))
        )
        if candidates is not None:
            adjusted = _research_score(item, kind, score)
            if adjusted is None:
                continue
            score = adjusted
        choices.setdefault(kind, []).append((score, item))
    sections = []
    if overview:
        sections.append({"heading": "In brief", "kind": "purpose", "lines": [overview]})
    for kind, title in HEADINGS.items():
        if kind == "other" and len(sections) >= 3:
            continue
        items = sorted(choices.get(kind, []), key=lambda pair: -pair[0])
        picked = []
        for _, item in items:
            terms = set(tokens(item.text)) - STOP
            if any(len(terms & prev) / max(1, len(terms | prev)) > 0.55 for _, prev in picked):
                continue
            picked.append((item, terms))
            if len(picked) == (1 if kind in {"discussion", "limits"} else 2):
                break
        picked.sort(key=lambda p: (p[0].source.page_number, p[0].source.char_start))
        if picked:
            if candidates is not None and kind == "discussion":
                title = "Discussion and conclusions"
            elif candidates is not None and kind == "method":
                title = "Research approach"
            elif kind == "method" and "results" in choices:
                title = "How the authors tested it"
            sections.append(
                {"heading": title, "kind": kind, "lines": [source_line(u) for u, _ in picked]}
            )
    return sections


# These are editorial definitions, separate from the paper's claims.
GLOSSARY = {
    "LLM": "A large language model learns patterns in text and uses them to generate language.",
    "clustering": "Grouping similar data points without first giving each point a label.",
    "epsilon": "In density clustering, the distance used to decide which points are neighbors.",
    "outlier": "A data point that stands apart from the surrounding pattern.",
    "soft clustering": "Allowing a point to belong to several groups with different strengths.",
    "dimension reduction": "Representing data with fewer variables while keeping useful patterns.",
    "embedding": "A set of numbers that represents an item so it can be compared with others.",
    "semi-supervised": "Learning from a mix of labeled and unlabeled examples.",
    "covariance": "A measure of how two quantities tend to vary together.",
    "scatterplot matrix": "A grid of plots showing how pairs of variables relate.",
    "MCMC": "A way to explore a probability distribution by taking a sequence of linked samples.",
    "Bayesian": "Updating prior beliefs about uncertain quantities using observed data.",
    "sample size": "The number of observations included in a study.",
    "confidence interval": (
        "A range from a method designed to cover the true value at a given rate over many studies."
    ),
    "randomized": "Assigned by chance to help make the groups comparable.",
    "control group": "A reference group used to compare the effect of a treatment.",
    "correlation": "How strongly two quantities vary together. This alone does not show cause.",
    "precision": "In classification, the fraction of positive predictions that are correct.",
    "recall": "In classification, the fraction of actual positives that the model finds.",
    "baseline": "A reference measurement or method used for comparison.",
    "training data": "Examples used to fit a model.",
}


def glossary(sections, title=""):
    content = title + " " + " ".join(item["text"] for s in sections for item in s["lines"])
    result = []
    for term, definition in GLOSSARY.items():
        if term == "epsilon" and not re.search(r"cluster|dbscan", content, re.I):
            continue
        if term in {"precision", "recall"} and not re.search(
            r"classif|positives?|precision.{0,50}recall|recall.{0,50}precision", content, re.I
        ):
            continue
        if re.search(r"\b" + re.escape(term) + r"(?:s|es)?\b", content, re.I):
            result.append({"term": term, "definition": definition})
    return result[:5]
