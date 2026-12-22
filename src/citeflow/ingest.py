"""Extract PDF text with enough provenance to trace later citations to a page."""

import hashlib
import json
import re
from importlib.metadata import version
from pathlib import Path
from typing import Any, BinaryIO

from pypdf import PdfReader


class IngestionError(ValueError):
    """The source cannot be ingested as a document."""


class PaperLimit(IngestionError):
    """A web upload crossed a page or text limit during parsing."""


def ingest_pdf(source: Path) -> dict[str, Any]:
    """Read a local PDF, preserving physical pages and any extraction failures."""
    source = Path(source)
    try:
        with source.open("rb") as stream:
            return ingest_stream(stream, source.name)
    except OSError as exc:
        raise IngestionError(f"Cannot read {source.name}: {exc}") from exc


def ingest_stream(
    stream: BinaryIO, filename: str, *, max_pages: int | None = None, max_text: int | None = None
) -> dict[str, Any]:
    """Hash and parse one seekable stream without a second file-sized buffer."""
    stream.seek(0)
    digest = hashlib.sha256()
    size = 0
    while block := stream.read(256 * 1024):
        digest.update(block)
        size += len(block)
    if not size:
        raise IngestionError("The input file is empty.")
    stream.seek(0)
    try:
        reader = PdfReader(stream, strict=False)
    except Exception as exc:
        raise IngestionError(f"Cannot parse the PDF ({type(exc).__name__}).") from exc
    try:
        if reader.is_encrypted:
            raise IngestionError("Use an unlocked, unencrypted PDF.")
        if max_pages is not None and len(reader.pages) > max_pages:
            raise PaperLimit(f"Choose a PDF with up to {max_pages} pages.")
        return _extract(reader, filename, digest.hexdigest(), size, max_text)
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError(f"Cannot parse the PDF ({type(exc).__name__}).") from exc
    finally:
        reader.close()


def paper_metadata(reader, first_page):
    """Prefer the embedded title. Avoid treating export paths as publication data."""
    try:
        title = " ".join((reader.metadata.title or "").split())
    except Exception:
        title = ""
    return text_metadata(title, first_page)


def text_metadata(title, first_page):
    metadata = {}
    title = " ".join(title.split())
    if (
        2 <= len(title.split()) <= 44
        and len(title) <= 260
        and not re.search(
            r"(?i)https?://|\\|^(?:arxiv:|microsoft|untitled)|\.(?:pdf|docx?)$", title
        )
    ):
        metadata["title"] = title
    header = first_page[:900]
    doi = re.search(r"(?i)(?:doi\.org/|doi:\s*)(10\.\d{4,9}/[-\w./()]+)", header)
    if doi:
        metadata["doi"] = doi[1].rstrip(".,")
    category = re.search(
        r"(?im)^(editorial|commentary|review article|original research|research article|"
        r"perspective|case report|research letter|systematic review)[ \t]*$",
        header,
    )
    if category:
        metadata["category"] = category[1].capitalize()
    return metadata


def _extract(reader, filename, document_id, size, max_text):
    pdf_pages = reader.pages
    characters = 0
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

        characters += len(text)
        if max_text is not None and characters > max_text:
            raise PaperLimit(f"Choose a PDF with up to {max_text:,} extracted characters.")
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
        "metadata": paper_metadata(reader, pages[0]["text"]),
        "document_id": document_id,
        "source_filename": filename,
        "source_bytes": size,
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
