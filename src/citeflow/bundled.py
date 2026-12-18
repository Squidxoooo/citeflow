"""Read-only library backed by the small, pinned demonstration corpus."""

import hashlib
import json
from pathlib import Path

from citeflow.chunking import chunk_document
from citeflow.ingest import IngestionError, ingest_pdf
from citeflow.retrieval import Passage


class BundledLibrary:
    """Build a snapshot once at startup, with the same page offsets as PostgreSQL."""

    def __init__(self, root: Path):
        self._reports = {}
        self._pdfs = {}
        self._passages = {}
        self._documents = []
        entries = json.loads((root / "papers.json").read_text(encoding="utf-8"))
        if not entries:
            raise IngestionError("The bundled paper manifest is empty.")
        for entry in entries:
            path = root / "papers" / (entry["paper"] + ".pdf")
            doc = entry["sha256"]
            original = path.read_bytes()
            if hashlib.sha256(original).hexdigest() != doc or doc in self._reports:
                raise IngestionError(f"Unexpected or duplicate bundled paper: {path.name}")
            report = ingest_pdf(path)
            if report["document_id"] != doc:
                raise IngestionError(f"Paper changed during ingestion: {path.name}")
            chunks = chunk_document(report)
            self._reports[doc] = report
            self._pdfs[doc] = original
            self._passages[doc] = Passage.from_report(chunks)
            self._documents.append(
                {
                    "document_id": doc,
                    "filename": path.name,
                    "metadata": entry,
                    "pages": report["page_count"],
                    "passages": chunks["chunk_count"],
                    "warnings": chunks["warnings"],
                }
            )
        self._documents.sort(key=lambda item: item["filename"])

    def documents(self):
        return self._documents

    def passages(self, ids):
        return [passage for doc in ids for passage in self._passages.get(doc, ())]

    def ingestion(self, doc):
        return self._reports.get(doc)

    def page(self, doc, number):
        report = self.ingestion(doc)
        if report and 1 <= number <= report["page_count"]:
            return report["pages"][number - 1]
        return None

    def original(self, doc):
        return self._pdfs.get(doc)
