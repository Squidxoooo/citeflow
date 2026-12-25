"""Measure paragraph retrieval separately from answer quality on new QASPER papers."""

import argparse
import hashlib
import json
import os
from collections import Counter
from pathlib import Path

from external import sample

from citeflow.evidence import find_evidence, paragraphs
from citeflow.models import PassageReranker
from citeflow.retrieval import Index, tokens


def normalize(text):
    return " ".join(tokens(text))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dev", type=Path)
    args = parser.parse_args()
    os.environ["CITEFLOW_LOW_MEMORY"] = "1"
    excluded = {name for name, _, _ in sample(args.dev)}
    papers = json.loads(args.dev.read_text())
    # One new question per paper. Need text evidence for this retrieval metric.
    seen = set()
    metrics = Counter()
    model = PassageReranker()
    pairs = [(name, q) for name, doc in papers.items() if name not in excluded for q in doc["qas"]]
    pairs.sort(key=lambda x: hashlib.sha256(x[1]["question_id"].encode()).digest())
    for name, row in pairs:
        if name in seen or any(a["answer"]["unanswerable"] for a in row["answers"]):
            continue
        gold = {
            normalize(e)
            for a in row["answers"]
            for e in a["answer"]["evidence"]
            if len(tokens(e)) >= 8
        }
        if not gold:
            continue
        seen.add(name)
        doc = papers[name]
        blocks = [doc["title"] + "\n" + doc["abstract"]] + [
            "\n\n".join([part["section_name"] or "", *part["paragraphs"]])
            for part in doc["full_text"]
        ]
        pages = [dict(page_number=i, text=t) for i, t in enumerate(blocks, 1)]
        query = row["question"]
        hits = Index(list(paragraphs(pages))).search(query, "bm25", 3)
        lines = find_evidence(pages, query, model)
        for result in lines:
            ref = result["source"]
            actual = blocks[ref["page_number"] - 1][ref["char_start"] : ref["char_end"]]
            if actual != ref["text"]:
                raise ValueError(row["question_id"])
        for label, texts in [
            ("bm25", [x.passage.text for x in hits]),
            ("reranked", [x["source"]["text"] for x in lines]),
        ]:
            for k in (1, 3):
                found = any(
                    normalize(t) in ref or ref in normalize(t) for t in texts[:k] for ref in gold
                )
                metrics[f"{label}@{k}"] += int(found)
        if len(seen) == 60:
            break
    print(json.dumps({"papers": len(seen), **metrics}, sort_keys=True))


if __name__ == "__main__":
    main()
