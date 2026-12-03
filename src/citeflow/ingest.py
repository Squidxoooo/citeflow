"""Extract PDF text with enough provenance to trace later citations to a page."""

import hashlib
import json
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from typing import Any

from pypdf import PdfReader


class IngestionError(ValueError):
    """The source cannot be ingested as a document."""


def ingest_pdf(source: Path) -> dict[str, Any]:
    """Read one PDF, preserving every physical page and any extraction failures.

    The ID hashes the exact bytes parsed. It identifies this file, not a paper
    across revisions. Empty pages and page-local errors produce a reviewable
    report; an unreadable document or page tree raises IngestionError.
    """
    source = Path(source)
    try:
        pdf_bytes = source.read_bytes()
    except OSError as exc:
        raise IngestionError(f"Cannot read {source.name}: {exc}") from exc

    if not pdf_bytes:
        raise IngestionError("The input file is empty.")

    # Parsing the same byte buffer that we hash avoids inconsistent provenance
    # if someone changes the file on disk while this operation is running.
    try:
        reader = PdfReader(BytesIO(pdf_bytes), strict=False)
        if reader.is_encrypted:
            raise IngestionError(
                "Encrypted PDFs are not supported in milestone 1. Provide an unencrypted copy."
            )
        pdf_pages = list(reader.pages)
    except IngestionError:
        raise
    except Exception as exc:
        # PDF libraries can raise several exception types for malformed objects.
        raise IngestionError(f"Cannot parse the PDF ({type(exc).__name__}): {exc}") from exc

    if not pdf_pages:
        raise IngestionError("The PDF contains no pages.")

    pages: list[dict[str, Any]] = []
    warnings: list[str] = []
    for page_number, page in enumerate(pdf_pages, start=1):
        try:
            text = page.extract_text(extraction_mode="plain") or ""
        except Exception as exc:
            # Keep the page's position even when its extraction fails. Dropping
            # it would shift later page references and create incorrect citations.
            error = f"{type(exc).__name__}: {exc}"[:300]
            pages.append(
                {"page_number": page_number, "text": "", "status": "error", "error": error}
            )
            warnings.append(f"Page {page_number}: text extraction failed; inspect the source.")
            continue

        status = "ok" if text.strip() else "empty"
        pages.append({"page_number": page_number, "text": text, "status": status, "error": None})
        if status == "empty":
            warnings.append(
                f"Page {page_number}: no extractable text. The page may be blank, "
                "image-only, or unsupported by this extractor."
            )

    pages_with_text = sum(page["status"] == "ok" for page in pages)
    if pages_with_text == 0:
        warnings.append("No page yielded text. Inspect this PDF before indexing it.")

    return {
        "schema_version": 1,
        "document_id": hashlib.sha256(pdf_bytes).hexdigest(),
        "source_filename": source.name,
        "source_bytes": len(pdf_bytes),
        "parser": {
            "name": "pypdf",
            "version": version("pypdf"),
            "text_extraction_mode": "plain",
        },
        "status": "needs_review" if warnings else "ok",
        "page_count": len(pages),
        "pages_with_text": pages_with_text,
        "empty_pages": sum(page["status"] == "empty" for page in pages),
        "failed_pages": sum(page["status"] == "error" for page in pages),
        "warnings": warnings,
        "pages": pages,
    }


def write_report(report: dict[str, Any], output: Path) -> None:
    """Write human-readable JSON, refusing to replace an existing destination.

    Serialize before opening the destination so serialization errors cannot
    leave an empty output. This local CLI is not a crash-safe storage service.
    """
    output = Path(output)
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as handle:
        handle.write(serialized)
