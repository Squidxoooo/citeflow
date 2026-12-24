"""Summarize manual verdicts. Never transfer grades to unreviewed answers."""

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).parent


def digest(row):
    fields = [row[k] for k in ("id", "answers", "sources", "table")]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, help="JSONL output from run.py")
    parser.add_argument("--stage", choices=("before", "first", "retest"), default="retest")
    args = parser.parse_args()
    cases = json.loads((HERE / "cases.json").read_text())
    expected = {
        f"{key}-{i}": (doc["split"], q["reference"] is not None)
        for key, doc in cases.items()
        for i, q in enumerate(doc["questions"], 1)
    }
    reviews = {}
    with (HERE / "reviews.jsonl").open() as stream:
        for row in map(json.loads, stream):
            key = row["stage"], row["id"]
            if key in reviews or row["id"] not in expected:
                raise ValueError(f"Unexpected review {key}")
            reviews[key] = row

    if args.verify:
        with args.verify.open() as stream:
            rows = list(map(json.loads, stream))
        seen = {row["id"] for row in rows}
        if not rows or len(seen) != len(rows):
            raise ValueError("Empty run or repeated question.")
        splits = {expected[item][0] for item in seen}
        if seen != {k for k, (s, _) in expected.items() if s in splits}:
            raise ValueError("Provide complete splits for verification.")
        changed = [r["id"] for r in rows if digest(r) != reviews[args.stage, r["id"]]["sha256"]]
        if changed:
            raise SystemExit(f"Review these outputs again before scoring: {changed}")
        print(f"{len(rows)} outputs match the archived {args.stage} verdicts.")
        return

    for split in ("dev", "test", "final", "release"):
        for stage in ("before", "first", "retest"):
            if split == "dev" and stage == "first":
                continue
            answered = declined = positives = negatives = 0
            for item, (group, present) in expected.items():
                if group != split:
                    continue
                record = reviews[stage, item]
                if present:
                    positives += 1
                    answered += record["verdict"] == "supported"
                else:
                    negatives += 1
                    declined += record["verdict"] == "declined"
            print(
                f"{split:8} {stage:8}  supported {answered}/{positives}  "
                f"correctly declined {declined}/{negatives}"
            )


if __name__ == "__main__":
    main()
