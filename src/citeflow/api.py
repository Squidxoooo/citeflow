"""Same-origin HTTP interface to the evaluated pipeline and the paper library."""

import json
import os
import shutil
import tempfile
from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from citeflow.answer import answer
from citeflow.bundled import BundledLibrary
from citeflow.chunking import ChunkingError
from citeflow.ingest import IngestionError, ingest_pdf
from citeflow.models import FlanReader, MiniLM
from citeflow.retrieval import Index, Method
from citeflow.store import Library
from citeflow.summary import summarize


class Query(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    method: Method = "hybrid"
    k: int = Field(default=5, ge=1, le=10)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value):
        if not value.strip():
            raise ValueError("Enter a question.")
        return value.strip()


def create_app():
    evaluation = Path(os.getenv("CITEFLOW_EVALUATION", "evaluation"))
    lock = Lock()
    generation = Lock()
    signature = None
    cached = None
    encoder = None
    reader = None
    library = None
    mode = os.getenv("CITEFLOW_LIBRARY", "postgres")
    if mode not in {"postgres", "bundled"}:
        raise ValueError("CITEFLOW_LIBRARY must be postgres or bundled")
    uploads = mode == "postgres" and os.getenv("CITEFLOW_UPLOADS", "0") == "1"

    @asynccontextmanager
    async def lifespan(app):
        nonlocal library
        if mode == "bundled":
            library = BundledLibrary(evaluation)
        else:
            library = Library(os.environ["DATABASE_URL"])
            library.initialize()
            if os.getenv("CITEFLOW_SEED", "1") == "1":
                library.seed(evaluation)
        yield

    app = FastAPI(title="CiteFlow", version="1.0", lifespan=lifespan)

    def index():
        nonlocal cached, encoder, signature
        with lock:
            ids = tuple(d["document_id"] for d in library.documents())
            if ids != signature:
                if encoder is None and ids:
                    encoder = MiniLM()
                cached = Index(library.passages(ids), encoder)
                signature = ids
            return cached

    @app.get("/api/health")
    def health():
        if mode == "postgres":
            with library.connect() as db:
                db.execute("SELECT 1")
        return {"status": "ok"}

    @app.get("/api/library")
    def documents():
        return {"documents": library.documents(), "uploads_enabled": uploads}

    @contextmanager
    def uploaded_pdf(file: UploadFile):
        filename = Path((file.filename or "").replace("\\", "/")).name
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(422, "Choose a PDF file.")
        if file.size is None or file.size > 8 * 1024 * 1024:
            raise HTTPException(413, "PDF uploads are limited to 8 MiB.")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / filename
            with path.open("wb") as target:
                shutil.copyfileobj(file.file, target)
            try:
                yield path
            except (IngestionError, ChunkingError) as exc:
                raise HTTPException(422, str(exc)) from exc

    def upload(file: UploadFile):
        with uploaded_pdf(file) as path:
            return library.import_pdf(path)

    @app.post("/api/summarize")
    def temporary_summary(file: UploadFile):
        with uploaded_pdf(file) as path:
            return summarize(ingest_pdf(path))

    @app.get("/api/library/{doc}/summary")
    def saved_summary(doc: str):
        report = library.ingestion(doc)
        if report is None:
            raise HTTPException(404, "Paper unavailable.")
        return summarize(report)

    def read_only():
        raise HTTPException(403, "This public library is read-only.")

    app.post("/api/library")(upload if uploads else read_only)

    @app.get("/api/library/{doc}/pages/{number}")
    def page(doc: str, number: int):
        value = library.page(doc, number) if number > 0 else None
        if value is None:
            raise HTTPException(404, "Page unavailable.")
        return value

    @app.get("/api/library/{doc}/pdf")
    def original(doc: str):
        content = library.original(doc)
        if content is None:
            raise HTTPException(404, "Paper unavailable.")
        return Response(content, media_type="application/pdf")

    @app.post("/api/search")
    def search(query: Query):
        return {"hits": [asdict(h) for h in index().search(query.question, query.method, query.k)]}

    @app.post("/api/ask")
    def ask(query: Query):
        nonlocal reader
        with generation:
            idx = index()
            if reader is None and idx.passages:
                reader = FlanReader()
            claims = answer(idx, reader, query.question, query.method, query.k)
            return {"abstained": not claims, "claims": [asdict(c) for c in claims]}

    @app.get("/api/evaluation")
    def results():
        return json.loads((evaluation / "results.json").read_text())

    static = Path(os.getenv("CITEFLOW_STATIC", "frontend/dist"))
    if static.is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="frontend")
    return app


app = create_app()
