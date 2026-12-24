"""Exercise the upload reader. No network, answer keys or conversation history in requests."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

HERE = Path(__file__).parent


def pages_for(folder, name, case):
    path = folder / f"{name}.pdf"
    if hashlib.sha256(path.read_bytes()).hexdigest() != case["sha256"]:
        raise ValueError(f"Wrong PDF revision for {name}. See the pinned hash in cases.json.")
    return json.loads(subprocess.check_output(["node", HERE / "pages.mjs", path]))


def ask(client, name, pages, question):
    request = {"temporary": {"filename": name + ".pdf", "pages": pages}, "question": question}
    start = perf_counter()
    reply = client.post("/api/chat", json=request).raise_for_status().json()
    ms = round((perf_counter() - start) * 1000)
    citations = []
    answers = []
    for item in reply["lines"]:
        s = item["source"]
        number, left, right = s["page_number"], s["char_start"], s["char_end"]
        if not (
            1 <= number <= len(pages)
            and 0 <= left < right <= len(pages[number - 1])
            and pages[number - 1][left:right] == s["text"]
        ):
            raise ValueError(f"Invalid citation for {name} {question}")
        answers.append(item["text"])
        citations.append([number, left, right])
    if reply["abstained"] != (not answers):
        raise ValueError(f"Inconsistent abstention for {name} {question}")
    return {"answers": answers, "sources": citations, "ms": ms, "table": reply.get("tablePage")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "test", "final", "release"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--only", nargs="+")
    args = parser.parse_args()
    os.environ.update(CITEFLOW_LIBRARY="bundled", CITEFLOW_LOW_MEMORY="1")
    from citeflow.api import create_app

    cases = json.loads((HERE / "cases.json").read_text())
    with TestClient(create_app()) as client:
        for name, spec in cases.items():
            if args.split != spec["split"] or (args.only and name not in args.only):
                continue
            pages = pages_for(args.folder, name, spec)
            for i, row in enumerate(spec["questions"], 1):
                result = ask(client, name, pages, row["question"])
                print(json.dumps({"id": f"{name}-{i}", **result}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
