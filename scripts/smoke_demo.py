"""Run python scripts/smoke_demo.py after starting the seeded CiteFlow server."""

import json
import sys
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

QUESTION = "Which outlier detector does the hdbscan library support?"


def check_demo(request):
    if request("/api/health").get("status") != "ok":
        raise ValueError("Database health check failed")
    response = request("/api/ask", {"question": QUESTION, "method": "hybrid"})
    if response["abstained"] or not response["claims"]:
        raise ValueError("No answer returned for the seeded demo")
    claim = response["claims"][0]
    passage = claim["passage"]
    if passage["source_filename"] != "hdbscan.pdf" or passage["page_number"] != 1:
        raise ValueError("Expected a citation to hdbscan.pdf page 1")
    doc = quote(passage["document_id"], safe="")
    page = request(f"/api/library/{doc}/pages/1")
    start, end = claim["char_start"], claim["char_end"]
    if not 0 <= start < end <= len(page["text"]):
        raise ValueError("Invalid citation bounds")
    if page["page_number"] != 1 or page["text"][start:end] != claim["text"]:
        raise ValueError("The page highlight does not match the claim")
    if claim["text"].casefold() != "glosh":
        raise ValueError("Unexpected demo answer")
    return f"Verified GLOSH on hdbscan.pdf page 1 at [{start}, {end})"


def main():
    origin = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:7860"

    def request(path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        req = Request(origin + path, data=body, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=120) as response:
            return json.load(response)

    try:
        print(check_demo(request))
    except (URLError, TimeoutError, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"Demo check failed: {exc}")


if __name__ == "__main__":
    main()
