"""Small real PDFs with known contents, created locally for each test."""

from pathlib import Path

import pytest
from reportlab.pdfgen.canvas import Canvas


@pytest.fixture
def make_pdf(tmp_path):
    """Return a factory where ``None`` represents a physical blank page."""

    def create(pages: list[str | None], filename: str = "paper.pdf") -> Path:
        destination = tmp_path / filename
        canvas = Canvas(str(destination), invariant=True)
        for text in pages:
            if text is not None:
                canvas.drawString(60, 760, text)
            canvas.showPage()
        canvas.save()
        return destination

    return create
