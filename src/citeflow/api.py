"""Same-origin HTTP interface to the evaluated pipeline and the paper library."""

import json
import os
import shutil
import tempfile
from contextlib import asynccontextmanager, contextmanager, nullcontext
from dataclasses import asdict
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from citeflow.answer import answer
from citeflow.bundled import BundledLibrary
from citeflow.chat import answer_document, overview_reply
from citeflow.chunking import ChunkingError, page_windows
from citeflow.ingest import IngestionError, ingest_pdf
from citeflow.models import FlanReader, MiniLM, low_memory
from citeflow.retrieval import Index, Method, Passage
from citeflow.store import Library
from citeflow.summary import summarize

MAX_PAGES = 500
MAX_TEXT = 500_000


class TemporaryPaper(BaseModel):
    """Only the current tab holds the extracted pages between requests."""

    filename: str = Field(min_length=1, max_length=255)
    pages: list[str] = Field(min_length=1, max_length=MAX_PAGES)

    @field_validator("pages")
    @classmethod
    def limit_text(cls, pages):
        if sum(map(len, pages)) > MAX_TEXT or not any(p.strip() for p in pages):
            raise ValueError("Provide up to 500,000 characters of selectable text.")
        return pages

    def passages(self):
        return [
            Passage(source_filename=self.filename, **window)
            for number, text in enumerate(self.pages, start=1)
            for window in page_windows("temporary", number, text)
        ]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    temporary: TemporaryPaper | None = None

    @model_validator(mode="after")
    def validate_scope(self):
        if self.document_id is not None and self.temporary is not None:
            raise ValueError("Choose a saved paper or a temporary upload.")
        return self

    question: str = Field(min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value):
        if not value.strip():
            raise ValueError("Enter a question.")
        return value.strip()


class Query(Question):
    method: Method = "hybrid"
    k: int = Field(default=5, ge=1, le=10)


class Chat(Question):
    previous: str = Field(default="", max_length=500)


def create_app():
    evaluation = Path(os.getenv("CITEFLOW_EVALUATION", "evaluation"))
    lock = Lock()
    generation = Lock()
    # Limit concurrent allocations without blocking the health endpoint.
    heavy_work = generation if low_memory() else nullcontext()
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

    def index(query: Question):
        nonlocal cached, encoder, signature
        with lock:
            if query.temporary is not None:
                # Never insert a visitor's text or embeddings into the shared cache.
                passages = query.temporary.passages()
                if encoder is None:
                    encoder = MiniLM()
                return Index(passages, encoder)
            if query.document_id is not None:
                ids = (query.document_id,)
            else:
                ids = tuple(d["document_id"] for d in library.documents())
            if ids != signature:
                passages = library.passages(ids)
                if query.document_id is not None and not passages:
                    raise HTTPException(404, "Paper unavailable.")
                if encoder is None and passages:
                    encoder = MiniLM()
                cached = Index(passages, encoder)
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
    def temporary_summary(file: UploadFile, response: Response, include_pages: bool = False):
        response.headers["Cache-Control"] = "no-store"
        with heavy_work, uploaded_pdf(file) as path:
            report = ingest_pdf(path)
            pages = [page["text"] for page in report["pages"]]
            if len(pages) > MAX_PAGES or sum(map(len, pages)) > MAX_TEXT:
                raise HTTPException(
                    413, "Use a shorter PDF (up to 500 pages and 500,000 characters)."
                )
            result = summarize(report)
            if include_pages:
                result["pages"] = pages
            return result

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
    def search(query: Query, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with heavy_work:
            hits = index(query).search(query.question, query.method, query.k)
        return {"hits": [asdict(h) for h in hits]}

    @app.post("/api/chat")
    def chat(query: Chat, response: Response):
        nonlocal reader
        response.headers["Cache-Control"] = "no-store"
        if query.temporary is None and query.document_id is None:
            raise HTTPException(422, "Choose a document first.")
        with generation:
            if query.temporary:
                report = {
                    "document_id": "temporary",
                    "source_filename": query.temporary.filename,
                    "warnings": [],
                    "pages": [
                        {"page_number": number, "text": text}
                        for number, text in enumerate(query.temporary.pages, 1)
                    ],
                }
            else:
                report = library.ingestion(query.document_id)
                if report is None:
                    raise HTTPException(404, "Paper unavailable.")
            lines = overview_reply(report, query.question, query.previous)
            if lines is None:
                idx = index(query)
                if reader is None and idx.passages:
                    reader = FlanReader()
                lines = answer_document(
                    idx, reader, report["pages"], query.question, query.previous
                )
            return {"lines": lines, "abstained": not lines}

    @app.post("/api/ask")
    def ask(query: Query, response: Response):
        nonlocal reader
        response.headers["Cache-Control"] = "no-store"
        with generation:
            idx = index(query)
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
