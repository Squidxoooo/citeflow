"""Create a small, explicitly synthetic PDF for the first ingestion run.

Run from the repository with: uv run python examples/make_demo_pdf.py
The script refuses to overwrite an existing demo file.
"""

from io import BytesIO
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas


def build_demo_pdf() -> bytes:
    """Return deterministic bytes so the demo's document ID is reproducible."""
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=A4, invariant=True, pageCompression=1)
    canvas.setTitle("CiteFlow synthetic ingestion demo")
    canvas.setAuthor("CiteFlow project")
    pages = [
        (
            "Traceable text ingestion",
            [
                "Purpose: keep extracted text attached to its source page.",
                "This document contains invented examples, not research results.",
                "",
                "Page-one marker: ORCHID.",
                "Question: Which marker belongs to the first physical PDF page?",
                "Expected source: this page.",
            ],
        ),
        (
            "Evidence boundaries",
            [
                "Page-two marker: MAPLE.",
                "Question: Which marker belongs to the second physical PDF page?",
                "Expected source: this page.",
                "",
                "Later retrieval stages must preserve page references when splitting text.",
                "This fixture does not train or evaluate a machine-learning model.",
            ],
        ),
    ]
    for page_number, (heading, lines) in enumerate(pages, start=1):
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(50, A4[1] - 50, "SYNTHETIC TEST DOCUMENT - NOT A RESEARCH PAPER")
        canvas.setFont("Helvetica-Bold", 18)
        canvas.drawString(50, A4[1] - 90, f"CiteFlow: {heading}")
        text = canvas.beginText(50, A4[1] - 130)
        text.setFont("Helvetica", 11)
        text.setLeading(20)
        for line in lines:
            text.textLine(line)
        canvas.drawText(text)
        canvas.setFont("Helvetica", 10)
        canvas.drawString(50, 40, f"Physical PDF page {page_number} of {len(pages)}")
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def main() -> int:
    destination = Path(__file__).resolve().parents[1] / "data" / "raw" / "citeflow-demo.pdf"
    try:
        pdf_bytes = build_demo_pdf()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as output:
            output.write(pdf_bytes)
    except FileExistsError:
        print(f"Demo already exists; leaving it unchanged: {destination}")
        return 1
    except OSError as error:
        print(f"Could not save the demo PDF: {error}")
        return 1
    print(f"Created synthetic two-page demo: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
