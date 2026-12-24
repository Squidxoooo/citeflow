"""A second, section-by-section reading path for longer papers."""

import re
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import replace

from citeflow.brief import reading_point, source_line, units
from citeflow.paper_text import AIM, APPENDIX, MARKER, NUMBERED, REFERENCES, SCOPE, STOP
from citeflow.retrieval import tokens

MIN_PAGES = 12
FRAGMENT = re.compile(
    r"^(?:[A-Z][a-z]+ (?:The|Our) |This (?!report |study |paper |work )|These "
    r"|Those |They |It |Here,|For example|"
    r"In particular|As a result|"
    r"Of course|However,|The legend |Specifically, |Together, |Therefore, |For details|"
    r"In contrast|By comparison|Please |You |Your |I |"
    r"As (?:shown|seen|described)|See |Details of |Note that|For instance|"
    r"(?:Table|Fig(?:ure)?|Appendix|Equation|Sec(?:tion)?)\b)|"
    r"\b(?:[Ff]ig(?:ure)?s?|[Tt]ables?|[Ss]ec(?:tion)?s?|[Ee]q)\.? ?\d|"
    r"(?: with,|\b(?:designed|implemented), (?:implemented|tuned)|[=<>|{}\[\]•]|"
    r"\bet al\.|\s\d+(?:\.\d+)?\s+\d+(?:\.\d+)?\b|\bhttps?\b)"
)
SIGNAL = re.compile(
    r"(?i)\b(?:we (?:show|find|observed?|measur|demonstrate|use|train|evaluat|compare)|"
    r"the authors|outperform|achieve|improve|results|limited|limitation|"
    r"conclude|consist|designed|built|dataset|trained|evaluated)\w*\b"
)


def complete(text):
    """Conservative filter for standalone prose, excluding broken columns and captions."""
    return (
        text[:1].isupper()
        and text.endswith(".")
        and 7 <= len(text.split()) <= 64
        and not FRAGMENT.search(text)
        and not re.match(
            r"(?i)^(?:only (?:includes?|shows?|counts?)|source[s]?:|notes?:|"
            r"[a-z-]+(?: [a-z-]+){0,4}: |see also )",
            text,
        )
        and not re.search(
            r"\b[a-z]{3,}\d{1,3}\s+[a-z]|\b[a-z]{3,} (?:In the |Within the |As with |"
            r"For the first |By contrast, )",
            text,
        )
        and not re.match(
            r"^(?:Our |The )?(?:privacy|retention) polic|^We continue to manage data|"
            r"^(?:First|Second|Third),",
            text,
        )
        and not re.search(r"\b[a-z]+ (?:We |Our |The authors )", text)
        and not re.match(r"^(?:[A-Z][a-z]+ [a-z]+ ){2}[A-Z][a-z]+ ", text)
        and not re.search(r"\b(?:with|that|an?|to|the|e\.g|i\.e|vs)\.$", text)
    )


def _structure(pages):
    """Keep real page numbers even when there is a long gap for the bibliography."""
    headings = {}
    numbered = {}
    chapters = {}
    back_matter = None
    appendix = None
    for page in pages:
        n, text = page["page_number"], page["text"]
        if not back_matter and (stop := REFERENCES.search(text)):
            back_matter = (n, stop.start())
        if n > 1 and not appendix and (start := APPENDIX.search(text)):
            if (back_matter and n > back_matter[0]) or start[0].strip().lower() in {
                "appendix",
                "appendices",
            }:
                appendix = (n, start.start())
        # Books and reports often put the real chapter title above a
        # repeated "Overview" subheading, sometimes over several lines.
        if not back_matter:
            for match in re.finditer(
                r"(?im)^[ \t]*(?:chapter|part)\s+(?:[0-9]+|[ivx]+)\b[:. –—-]*", text
            ):
                lines = text[match.end() :].strip().splitlines()
                title = []
                for line in lines[:3]:
                    if (
                        not line.strip()
                        or MARKER.fullmatch(line)
                        or line.endswith((".", "?", "!"))
                        or len(line) > 70
                    ):
                        break
                    title.append(line.strip())
                if title and len(" ".join(title)) <= 105:
                    chapters[n, match.start()] = " ".join(title)
        for m in [*MARKER.finditer(text), *NUMBERED.finditer(text)]:
            pos = (n, m.start())
            if back_matter and pos >= back_matter:
                continue
            if m.re == NUMBERED:
                if not m["number"].isdigit() or int(m["number"]) > 40:
                    continue
                numbered[pos] = m["title"]
            elif m[1][0].isupper() and m[1].lower() not in {"abstract", "summary"}:
                headings[pos] = m[1].capitalize() if m[1].isupper() else m[1]
    if len(chapters) >= 2:
        for pos, title in headings.items():
            if (pos < min(chapters) and title.lower() in {"introduction", "background"}) or (
                pos > max(chapters) and re.match("conclu|limitations|discussion", title, re.I)
            ):
                chapters[pos] = title
        headings = chapters
    elif len(numbered) >= 3:
        headings = numbered
    repeated = Counter(t.lower() for t in headings.values())
    for pos, t in headings.items():
        if repeated[t.lower()] > 1:
            headings[pos] = f"{t} · page {pos[0]}"
    return headings, back_matter, appendix


def _pick(items, title, count, used):
    """Rank topical, complete evidence with a novelty penalty across the whole guide."""
    terms = [set(tokens(u.text)) - STOP for u in items]
    freq = Counter(word for words in terms for word in words)
    topic = set(tokens(title)) - STOP
    ranked = []
    for i, (item, words) in enumerate(zip(items, terms, strict=True)):
        score = (
            sum(freq[w] for w in words) / (len(items) * max(1, len(words)) ** 0.5)
            + min(2, len(words & topic)) * 0.6
            + 1.4 * bool(SIGNAL.search(item.text))
            + 1.2
            * bool(
                re.search(
                    r"(?i)\b(?:state[ -]of[ -]the[ -]art|benchmarks?|outperform)\b", item.text
                )
            )
            + 0.8 * bool(re.search(r"\d+%|\d+ of \d+", item.text))
            + 1.6
            * bool(
                re.search(
                    r"(?i)\b(?:versus|higher|lower|correlat\w*|more likely|than|increased|"
                    r"fell|rose)\b",
                    item.text,
                )
            )
            + 1.6 / (1 + i)
            - 0.03 * abs(len(words) - 18)
            - 1.3 * bool(re.search(r"\b(?:this|these|those)\b", item.text))
        )
        score -= 0.08 * max(0, len(item.text.split()) - 32)
        if title.casefold() in {"introduction", "background", "motivation"}:
            # Establish the question and setting before going into findings.
            score = (
                7 / (1 + i)
                + 5 * bool(SCOPE.search(item.text) or AIM.search(item.text))
                + (1 if i < 4 else 0)
            )
        ranked.append((score, i))
    chosen = []
    for _, i in sorted(ranked, reverse=True):
        if any(len(terms[i] & prev) > 0.5 * len(terms[i] | prev) for prev in used):
            continue
        chosen.append(i)
        used.append(terms[i])
        if len(chosen) == count:
            break
    return [source_line(items[i]) for i in sorted(chosen)]


def long_guide(pages):
    headings, end, appendix = _structure(pages)
    starts = sorted(headings)
    last = end[0] if end else len(pages)
    if not 3 <= len(starts) <= 18:
        # Scans of headings and unconventional papers may have no usable outline.
        width = max(4, (last + 9) // 10)
        headings = {
            (p, 0): f"Pages {p}–{min(last, p + width - 1)}" for p in range(1, last + 1, width)
        }
        starts = sorted(headings)
    main = []
    groups = defaultdict(list)
    for u in units(pages, include_appendix=True):
        if not complete(u.text):
            continue
        pos = (u.source.page_number, u.source.char_start)
        if appendix and pos >= appendix:
            # Avoid example prompts, model responses, and lists of contributors.
            if re.match(
                r"^(?:We |The authors |Our |The (?:model|results|data|study|experiment))", u.text
            ) and SIGNAL.search(u.text):
                groups[appendix].append(u)
            continue
        if end and pos >= end:
            continue
        index = bisect_right(starts, pos) - 1
        chapter = headings[starts[index]] if index >= 0 else ""
        if (
            u.section == "discussion"
            and not re.search(r"(?i)conclu|discussion|implication|interpretation", chapter)
            and not re.search(r"(?i)\b(?:conclude|in conclusion)\b", u.text)
        ):
            u = replace(u, section="other", explicit=False)
        if re.search(
            r"(?i)^(?:by (?:analy[sz]ing|measuring|comparing)|we (?:use|"
            r"analy[sz]e[d]?|collect|sample|measure|compare|train|survey|classif[y]|"
            r"estimate)\b|to (?:measure|estimate|account for|understand|assess) "
            r".{1,100}, we )",
            u.text,
        ) and u.section not in {"limits", "discussion"}:
            u = replace(u, section="method", explicit=False)
        elif re.search(
            r"(?i)\b(?:we find|more likely|less likely|correlates? with|compared with|versus|"
            r"(?:(?:rose|grew|surged|fell|jumped|dropped) from)|(?:higher|lower) than|"
            r"results? show|benchmarks? shows?|experiments? on|"
            r"outperforms?|achieves?|accuracy|performance gains|state[ -]of[ -]the[ -]art)\b",
            u.text,
        ) and u.section not in {"limits", "discussion"}:
            u = replace(u, section="results")
        elif re.search(
            r"(?i)\b(?:struggle with|still struggle|may fail|cannot reliably)\b", u.text
        ):
            u = replace(u, section="limits", explicit=False)
        elif u.section == "purpose" and re.search(
            r"\b(?:are trained|trained|the authors train)\b", u.text, re.I
        ):
            u = replace(u, section="method")
        main.append(u)
        if index >= 0:
            groups[starts[index]].append(u)
    if appendix:
        headings[appendix] = "Appendix"
    outline = []
    used = []
    for pos, items in sorted(groups.items()):
        if headings[pos].casefold() in {"introduction", "background", "motivation"}:
            opening = [u for u in items if u.source.page_number == items[0].source.page_number]
            if len(opening) >= 2:
                items = opening
        span = items[-1].source.page_number - pos[0]
        lines = _pick(
            items,
            headings[pos],
            min(4, (3 if headings[pos].casefold() == "introduction" else 2) + span // 5),
            used,
        )
        if lines:
            for line in lines:
                line["text"] = reading_point(line["text"])
            outline.append({"heading": headings[pos], "page": pos[0], "lines": lines})
    return main, outline
