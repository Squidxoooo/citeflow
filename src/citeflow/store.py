"""PostgreSQL is the source of truth. Each insert commits one entire paper."""

import hashlib
import json
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from citeflow.chunking import chunk_document
from citeflow.ingest import IngestionError, ingest_pdf
from citeflow.retrieval import Passage


class Library:
    def __init__(self, url: str):
        self.url = url

    def connect(self):
        return psycopg.connect(self.url, row_factory=dict_row, connect_timeout=10)

    def initialize(self):
        with self.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS citeflow_documents (
                    document_id text PRIMARY KEY, filename text NOT NULL,
                    metadata jsonb NOT NULL, ingestion jsonb NOT NULL,
                    chunks jsonb NOT NULL, original bytea NOT NULL
                )
            """)

    def import_pdf(self, path: Path, metadata: dict | None = None):
        report = ingest_pdf(path)
        original = path.read_bytes()
        if hashlib.sha256(original).hexdigest() != report["document_id"]:
            raise IngestionError("The PDF changed during import. Retry with a stable copy.")
        if metadata and metadata.get("sha256", report["document_id"]) != report["document_id"]:
            raise IngestionError("The PDF differs from its pinned corpus fingerprint.")
        if any("\x00" in page["text"] for page in report["pages"]):
            raise IngestionError(
                "The extracted text contains a null character unsupported by PostgreSQL."
            )
        chunks = chunk_document(report)
        with self.connect() as db:
            result = db.execute(
                """
                INSERT INTO citeflow_documents VALUES (%s,%s,%s,%s,%s,%s)
                ON CONFLICT (document_id) DO NOTHING RETURNING document_id
            """,
                (
                    report["document_id"],
                    path.name,
                    Jsonb(metadata or report.get("metadata", {})),
                    Jsonb(report),
                    Jsonb(chunks),
                    original,
                ),
            )
        return {
            "document_id": report["document_id"],
            "inserted": result.rowcount == 1,
            "warnings": chunks["warnings"],
            "status": chunks["status"],
        }

    def documents(self):
        with self.connect() as db:
            return db.execute("""
                SELECT document_id, filename, metadata, (ingestion->>'page_count')::int AS pages,
                       (chunks->>'chunk_count')::int AS passages, chunks->'warnings' AS warnings
                FROM citeflow_documents ORDER BY filename, document_id
            """).fetchall()

    def passages(self, ids):
        with self.connect() as db:
            rows = db.execute(
                "SELECT chunks FROM citeflow_documents WHERE document_id = ANY(%s)", (list(ids),)
            )
            return [p for row in rows for p in Passage.from_report(row["chunks"])]

    def ingestion(self, doc):
        with self.connect() as db:
            row = db.execute(
                "SELECT ingestion FROM citeflow_documents WHERE document_id=%s", (doc,)
            ).fetchone()
            return row["ingestion"] if row else None

    def page(self, doc, number):
        with self.connect() as db:
            row = db.execute(
                "SELECT ingestion->'pages'->%s AS page "
                "FROM citeflow_documents WHERE document_id=%s",
                (number - 1, doc),
            ).fetchone()
            return row["page"] if row else None

    def original(self, doc):
        with self.connect() as db:
            row = db.execute(
                "SELECT original FROM citeflow_documents WHERE document_id=%s", (doc,)
            ).fetchone()
            return bytes(row["original"]) if row else None

    def seed(self, root: Path):
        known = {d["document_id"] for d in self.documents()}
        for entry in json.loads((root / "papers.json").read_text()):
            if entry["sha256"] not in known:
                self.import_pdf(root / "papers" / (entry["paper"] + ".pdf"), entry)
