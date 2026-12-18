"""Evaluate each retriever on identical questions and score the deployed hybrid reader."""

import argparse
import hashlib
import json
import platform
import time
from collections import Counter
from pathlib import Path
from statistics import mean

import numpy as np

from citeflow.answer import answer
from citeflow.chunking import chunk_document
from citeflow.ingest import ingest_pdf
from citeflow.models import FlanReader, MiniLM
from citeflow.retrieval import Index, Passage, tokens

ROOT = Path(__file__).resolve().parent


def token_f1(prediction, gold):
    a, b = Counter(tokens(prediction)), Counter(tokens(gold))
    overlap = sum((a & b).values())
    return 2 * overlap / (a.total() + b.total()) if overlap else 0.0


def corpus():
    pages = {}
    passages = []
    for item in json.loads((ROOT / "papers.json").read_text()):
        report = ingest_pdf(ROOT / "papers" / (item["paper"] + ".pdf"))
        if report["document_id"] != item["sha256"]:
            raise ValueError(f"Corpus fingerprint changed for {item['paper']}")
        for page in report["pages"]:
            pages[item["paper"], page["page_number"]] = page["text"]
        passages.extend(Passage.from_report(chunk_document(report)))
    return passages, pages


def labels(row, pages):
    result = []
    for e in row["evidence"]:
        page = pages[e["paper"], e["page"]]
        if page.count(e["quote"]) != 1:
            raise ValueError(f"Expected one exact evidence anchor in {row['id']}")
        start = page.index(e["quote"])
        result.append((e["paper"] + ".pdf", e["page"], start, start + len(e["quote"])))
    return result


def contains(p, label):
    name, page, start, end = label
    return (
        (p.source_filename, p.page_number) == (name, page)
        and p.char_start <= start
        and p.char_end >= end
    )


def evaluate(split, *, neighbors=False):
    passages, pages = corpus()
    questions = [
        q for q in json.loads((ROOT / "questions.json").read_text()) if q["split"] == split
    ]
    begin = time.perf_counter()
    index = Index(passages, MiniLM())
    build_ms = (time.perf_counter() - begin) * 1000
    reader = FlanReader()
    # Warm both inference paths before measured calls. Gold labels never reach either model.
    index.search("warm up", "hybrid")
    reader.generate("Which color?", "The flower was blue.")
    records = []
    for q in questions:
        gold = labels(q, pages)
        retrieval = {}
        for method in ("bm25", "dense", "hybrid"):
            start = time.perf_counter()
            hits = index.search(q["question"], method=method, k=5)
            ms = (time.perf_counter() - start) * 1000
            ranks = [
                next((i for i, h in enumerate(hits, 1) if contains(h.passage, e)), 0) for e in gold
            ]
            retrieval[method] = {
                "ranks": ranks,
                "chunk_ids": [h.passage.chunk_id for h in hits],
                "ms": ms,
            }
        start = time.perf_counter()
        claims = answer(index, reader, q["question"], neighbors=neighbors)
        duration = (time.perf_counter() - start) * 1000
        supported = []
        for c in claims:
            for name, page, left, right in gold:
                if (
                    (c.passage.source_filename, c.passage.page_number) == (name, page)
                    and c.char_start < right
                    and c.char_end > left
                ):
                    supported.append(True)
                    break
            else:
                supported.append(False)
        f1s = [
            max(
                (
                    token_f1(c.text, e["answer"])
                    for c in claims
                    if c.passage.source_filename == e["paper"] + ".pdf"
                ),
                default=0,
            )
            for e in q["evidence"]
        ]
        records.append(
            {
                "id": q["id"],
                "question": q["question"],
                "retrieval": retrieval,
                "f1": f1s,
                "claims": [
                    {
                        "text": c.text,
                        "chunk_id": c.passage.chunk_id,
                        "paper": c.passage.source_filename,
                        "page": c.passage.page_number,
                        "start": c.char_start,
                        "end": c.char_end,
                    }
                    for c in claims
                ],
                "citation_overlap": supported,
                "answer_ms": duration,
                "answerable": bool(gold),
            }
        )
    positives = [r for r in records if r["answerable"]]
    negatives = [r for r in records if not r["answerable"]]
    metrics = {}
    for method in ("bm25", "dense", "hybrid"):
        ranks = [r["retrieval"][method]["ranks"] for r in positives]
        ms = [r["retrieval"][method]["ms"] for r in records]
        metrics[method] = {
            "recall_at_5": mean(mean(int(rank > 0) for rank in row) for row in ranks),
            "mrr_at_5": mean(max(1 / rank if rank else 0 for rank in row) for row in ranks),
            "median_ms": float(np.median(ms)),
        }
    citations = [v for r in records for v in r["citation_overlap"]]
    return {
        "split": split,
        "questions": len(records),
        "answerable": len(positives),
        "unanswerable": len(negatives),
        "papers": len({p.document_id for p in passages}),
        "passages": len(passages),
        "host": platform.machine(),
        "python": platform.python_version(),
        "build_ms": build_ms,
        "labels_sha256": hashlib.sha256((ROOT / "questions.json").read_bytes()).hexdigest(),
        "retrieval": metrics,
        "answer": {
            "token_f1": mean(mean(r["f1"]) for r in positives),
            "citation_overlap_precision": mean(citations) if citations else None,
            "correct_abstentions": sum(not r["claims"] for r in negatives),
            "answered_positives": sum(bool(r["claims"]) for r in positives),
            "median_ms": float(np.median([r["answer_ms"] for r in records])),
        },
        "records": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--neighbors", action="store_true", help="Try adjacent sentences on dev")
    args = parser.parse_args()
    if args.neighbors and args.split != "dev":
        parser.error("Use development questions for this experiment")
    if args.neighbors and args.output and args.output.exists():
        parser.error("Choose a new output path to preserve the baseline")
    report = evaluate(args.split, neighbors=args.neighbors)
    if args.neighbors:
        report["reader_context"] = "adjacent_sentences"
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "records"}, indent=2))
