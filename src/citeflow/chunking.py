"""A transparent chunking baseline with exact references into extracted pages."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any


class ChunkingError(ValueError):
    """The input report or chunk settings cannot produce usable passages."""


def _validate_report(report: Any) -> None:
    """Check the fields needed for source mapping; this does not authenticate a PDF."""
    if not isinstance(report, dict):
        raise ChunkingError("Expected an ingestion report as a JSON object.")
    if type(report.get("schema_version")) is not int or report["schema_version"] != 1:
        raise ChunkingError("Expected ingestion schema_version 1.")
    document_id = report.get("document_id")
    if not isinstance(document_id, str) or not re.fullmatch(r"[0-9a-f]{64}", document_id):
        raise ChunkingError("document_id must be a lowercase SHA-256 hexadecimal string.")
    if not isinstance(report.get("source_filename"), str):
        raise ChunkingError("source_filename must be a string.")
    parser = report.get("parser")
    if not isinstance(parser, dict) or any(
        not isinstance(parser.get(key), str) or not parser[key]
        for key in ("name", "version", "text_extraction_mode")
    ):
        raise ChunkingError("The report must identify its parser, version, and extraction mode.")
    if report.get("status") not in ("ok", "needs_review"):
        raise ChunkingError("The ingestion status must be ok or needs_review.")
    warnings = report.get("warnings")
    if not isinstance(warnings, list) or not all(isinstance(item, str) for item in warnings):
        raise ChunkingError("warnings must be a list of strings.")
    pages = report.get("pages")
    count = report.get("page_count")
    if type(count) is not int or count < 1 or not isinstance(pages, list) or len(pages) != count:
        raise ChunkingError("page_count must match a non-empty list of physical pages.")
    for number, page in enumerate(pages, start=1):
        if not isinstance(page, dict):
            raise ChunkingError(f"Page {number} must be an object.")
        if type(page.get("page_number")) is not int or page["page_number"] != number:
            raise ChunkingError("Page numbers must be consecutive physical pages starting at 1.")
        if not isinstance(page.get("text"), str):
            raise ChunkingError(f"Page {number}: text must be a string.")
        if page.get("status") not in ("ok", "empty", "error"):
            raise ChunkingError(f"Page {number}: status must be ok, empty, or error.")
        if page["status"] == "ok" and not page["text"].strip():
            raise ChunkingError(f"Page {number} is marked ok but contains no usable text.")


def load_ingestion_report(source: Path) -> dict[str, Any]:
    """Read and validate a milestone-1 JSON report without touching its source PDF."""
    source = Path(source)
    try:
        report = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ChunkingError(f"Cannot read the ingestion JSON: {exc}") from exc
    _validate_report(report)
    return report


def page_windows(document_id: str, number: int, text: str, chunk_size=1000, overlap=150):
    """Yield the same page-local windows for stored reports and transient text."""
    if chunk_size < 1 or not 0 <= overlap < chunk_size:
        raise ChunkingError("Invalid page window size or overlap.")
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        passage = text[start:end]
        if passage.strip():
            # A JSON list makes the ID fields unambiguous. Including content
            # prevents an edited passage from reusing an old chunk identity.
            identity = json.dumps(
                ["fixed_character_windows_v1", document_id, number, start, end, passage],
                ensure_ascii=False,
                separators=(",", ":"),
            )
            yield {
                "chunk_id": hashlib.sha256(identity.encode("utf-8")).hexdigest(),
                "document_id": document_id,
                "page_number": number,
                "char_start": start,
                "char_end": end,
                "text": passage,
            }
        # Stop at the page end instead of emitting a redundant final window.
        if end == len(text):
            break
        start = end - overlap


def chunk_document(
    report: dict[str, Any], *, chunk_size: int = 1000, overlap: int = 150
) -> dict[str, Any]:
    """Split each usable page into exact character windows with source offsets.

    Offsets index Python strings (Unicode code points), not bytes or model tokens.
    These initial settings are a baseline, not an optimized retrieval strategy.
    """
    if type(chunk_size) is not int or chunk_size < 1:
        raise ChunkingError("chunk_size must be a positive integer number of characters.")
    if type(overlap) is not int or not 0 <= overlap < chunk_size:
        raise ChunkingError("overlap must be an integer from 0 to chunk_size - 1.")
    _validate_report(report)

    chunks: list[dict[str, Any]] = []
    skipped_pages: list[dict[str, Any]] = []
    warnings = list(report["warnings"])
    document_id = report["document_id"]
    for page in report["pages"]:
        number = page["page_number"]
        if page["status"] != "ok":
            skipped_pages.append({"page_number": number, "status": page["status"]})
            continue
        text = page["text"]
        chunks.extend(page_windows(document_id, number, text, chunk_size, overlap))
    if not chunks:
        raise ChunkingError("No usable text is available to chunk. Review the ingestion report.")
    if skipped_pages:
        warnings.append(f"Skipped {len(skipped_pages)} page(s) marked empty or error.")
    needs_review = report["status"] == "needs_review" or bool(warnings) or bool(skipped_pages)
    return {
        "artifact_type": "chunks",
        "schema_version": 1,
        "document_id": document_id,
        "source_filename": report["source_filename"],
        "source_parser": dict(report["parser"]),
        "chunker": {
            "name": "fixed_character_windows",
            "version": 1,
            "chunk_size": chunk_size,
            "overlap": overlap,
            "offset_unit": "unicode_code_points",
        },
        "status": "needs_review" if needs_review else "ok",
        "page_count": report["page_count"],
        "pages_chunked": len({chunk["page_number"] for chunk in chunks}),
        "chunk_count": len(chunks),
        "skipped_pages": skipped_pages,
        "warnings": warnings,
        "chunks": chunks,
    }
