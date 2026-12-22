"""Inspect citation coverage in the single-paper reader on known examples.

Run with `uv run python evaluation/check_reader.py`. This is a development
diagnostic. It uses the labeled paper as the scope and checks full-sentence
evidence. Neither the task nor the metric equals the library benchmark.
"""

import json
from pathlib import Path

from citeflow.bundled import BundledLibrary
from citeflow.chat import answer_document
from citeflow.models import FlanReader, MiniLM
from citeflow.retrieval import Index

ROOT = Path(__file__).resolve().parent


def main():
    library = BundledLibrary(ROOT)
    encoder, reader = MiniLM(), FlanReader()
    scopes = {}
    for document in library.documents():
        doc = document["document_id"]
        scopes[document["metadata"]["paper"]] = (
            Index(library.passages([doc]), encoder),
            library.ingestion(doc)["pages"],
        )
    total = hits = negatives = abstentions = 0
    for row in json.loads((ROOT / "questions.json").read_text()):
        evidence = row["evidence"]
        if not evidence:
            # No one target document. Test the same question on every paper.
            for name, (index, pages) in scopes.items():
                negatives += 1
                if answer_document(index, reader, pages, row["question"]):
                    print(f"{row['id']} unexpected response on {name}")
                else:
                    abstentions += 1
        elif len(evidence) == 1:
            expected = evidence[0]
            index, pages = scopes[expected["paper"]]
            result = answer_document(index, reader, pages, row["question"])
            source = result[0]["source"] if result else None
            matched = bool(
                source
                and source["page_number"] == expected["page"]
                and expected["quote"] in source["text"]
            )
            total += 1
            hits += matched
            status = "hit" if matched else "miss"
            print(row["id"], status, result[0]["text"] if result else "abstained")
    print(f"Single-paper responses containing the labeled quote {hits}/{total}")
    print(f"Abstentions across absent question and paper pairs {abstentions}/{negatives}")


if __name__ == "__main__":
    main()
