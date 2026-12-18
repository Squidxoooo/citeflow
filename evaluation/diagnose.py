"""Inspect saved benchmark failures without loading the models.

Run python evaluation/diagnose.py for development cases. Pass --split test only
for final reporting. Never select model parameters on the held-out cases.
"""

import argparse
import json
from collections import Counter
from pathlib import Path


def classify(row):
    """Report the first failing stage, using the hybrid reader's retrieved passages."""
    if not row["answerable"]:
        return "unexpected answer" if row["claims"] else "correct abstention"
    ranks = row["retrieval"]["hybrid"]["ranks"]
    if not ranks or any(rank is None or not 1 <= rank <= 5 for rank in ranks):
        return "retrieval miss"
    if not row["claims"]:
        return "reader abstention"
    if len(row["citation_overlap"]) != len(row["claims"]):
        raise ValueError(f"{row['id']} has inconsistent citation counts")
    if not all(row["citation_overlap"]):
        return "citation miss"
    if len(row["claims"]) < len(row["f1"]):
        return "incomplete answer"
    if not row["f1"] or min(row["f1"]) < 1:
        return "partial token match"
    return "full token match"


def report(data):
    rows = data["records"]
    if len(rows) != data["questions"]:
        raise ValueError("Question count differs from the saved records")
    groups = Counter()
    details = []
    for row in rows:
        label = classify(row)
        groups[label] += 1
        if label in {"correct abstention", "full token match"}:
            continue
        details.append(f"{row['id']} [{label}] {row['question']}")
        for claim in row["claims"]:
            details.append(
                f"  {claim['paper']} p.{claim['page']} "
                f"[{claim['start']}, {claim['end']}) {claim['text']!r}"
            )
    counts = [f"{label}: {count}" for label, count in sorted(groups.items())]
    return "\n".join([f"{data['split']} · {len(rows)} questions", *counts, "", *details])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    args = parser.parse_args()
    filename = "dev-results.json" if args.split == "dev" else "results.json"
    print(report(json.loads(Path(__file__).with_name(filename).read_text(encoding="utf-8"))))
