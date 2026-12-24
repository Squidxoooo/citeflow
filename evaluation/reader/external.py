"""Independent QASPER dev questions. Use section indices, not physical PDF page numbers."""

import argparse
import hashlib
import json
import os
from pathlib import Path

from fastapi.testclient import TestClient
from run import ask

DEV_HASH = "2ae7ee62a65b1c4225791c70de80c2aad4e8998cf1fd4f09a53103db4f21af93"


def sample(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != DEV_HASH:
        raise ValueError("Expected the pinned QASPER dev v0.3 JSON")
    papers = json.loads(data)
    pairs = [(name, row) for name, doc in papers.items() for row in doc["qas"]]
    pairs.sort(key=lambda pair: hashlib.sha256(pair[1]["question_id"].encode()).digest())
    for name, row in pairs[:60]:
        doc = papers[name]
        pages = [doc["title"] + "\n" + doc["abstract"]]
        pages += [
            "\n\n".join([section["section_name"] or "", *section["paragraphs"]])
            for section in doc["full_text"]
        ]
        yield name, pages, row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dev", type=Path)
    args = parser.parse_args()
    os.environ.update(CITEFLOW_LIBRARY="bundled", CITEFLOW_LOW_MEMORY="1")
    from citeflow.api import create_app

    with TestClient(create_app()) as client:
        for name, pages, row in sample(args.dev):
            result = ask(client, name, pages, row["question"])
            print(json.dumps({"id": row["question_id"], **result}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
