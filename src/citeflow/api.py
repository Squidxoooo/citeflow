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
from citeflow.chat import MORE, OVERVIEW, answer_document, normalize, overview_reply, score_table
from citeflow.chunking import ChunkingError, page_windows
from citeflow.conversation import (
    SIMPLER,
    SOURCE_REQUEST,
    cited_context,
    compose,
    direct_reply,
    simpler_reply,
)
from citeflow.evidence import find_evidence
from citeflow.ingest import IngestionError, PaperLimit, ingest_stream, text_metadata
from citeflow.models import FlanReader, MiniLM, PassageReranker, low_memory
from citeflow.passages import explain_selection, selection_reply
from citeflow.retrieval import Index, Method, Passage, shortlist
from citeflow.store import Library
from citeflow.summary import summarize

MAX_MIB = 50
MAX_PAGES = 500
MAX_TEXT = 1_000_000


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=3000)
    question: str | None = Field(default=None, min_length=1, max_length=500)


class TemporaryPaper(BaseModel):
    """Only the current tab holds the extracted pages between requests."""

    filename: str = Field(min_length=1, max_length=255)
    pages: list[str] = Field(min_length=1, max_length=MAX_PAGES)

    @field_validator("pages")
    @classmethod
    def limit_text(cls, pages):
        if sum(map(len, pages)) > MAX_TEXT or not any(p.strip() for p in pages):
            raise ValueError("Provide up to 1,000,000 characters of selectable text.")
        return pages

    def passages(self):
        return [
            Passage(source_filename=self.filename, **window)
            for number, text in enumerate(self.pages, start=1)
            for window in page_windows("temporary", number, text)
        ]


class ExtractedPaper(TemporaryPaper):
    """Client-provided identity is for duplicate detection only, never a library lookup."""

    model_config = ConfigDict(extra="forbid")
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    title: str = Field(default="", max_length=260)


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


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_number: int = Field(ge=1)
    char_start: int = Field(ge=0)
    char_end: int = Field(gt=0)


class Chat(Question):
    anchors: list[SourceRef] = Field(default_factory=list, max_length=3)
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
    reranker = None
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
                if isinstance(query, Query) and query.method == "bm25":
                    return Index(passages)
                if isinstance(query, Chat):
                    passages = shortlist(passages, f"{query.question} {query.previous}", chat=True)
                elif isinstance(query, Query) and query.method == "hybrid":
                    passages = shortlist(passages, query.question)
                if encoder is None:
                    encoder = MiniLM()
                # Ask uses BM25 windows as context and embeds only the shortlisted
                # sentences. Avoid recomputing dense vectors for the whole upload.
                return Index(passages, encoder, embed_passages=not isinstance(query, Chat))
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

    def validate_file(file: UploadFile):
        filename = Path((file.filename or "").replace("\\", "/")).name
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(422, "Choose a PDF file.")
        if file.size is None or file.size > MAX_MIB * 1024 * 1024:
            raise HTTPException(413, f"PDF uploads are limited to {MAX_MIB} MiB.")
        return filename

    @contextmanager
    def uploaded_pdf(file: UploadFile):
        filename = validate_file(file)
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
        filename = validate_file(file)
        with heavy_work:
            try:
                report = ingest_stream(file.file, filename, max_pages=MAX_PAGES, max_text=MAX_TEXT)
            except PaperLimit as exc:
                raise HTTPException(413, str(exc)) from exc
            except IngestionError as exc:
                raise HTTPException(422, str(exc)) from exc
            result = summarize(report)
            if include_pages:
                result["pages"] = [page["text"] for page in report["pages"]]
            return result

    @app.post("/api/summarize-text")
    def text_summary(paper: ExtractedPaper, response: Response):
        response.headers["Cache-Control"] = "no-store"
        with heavy_work:
            pages = [{"page_number": i, "text": text} for i, text in enumerate(paper.pages, 1)]
            return summarize(
                {
                    "source_filename": paper.filename,
                    "document_id": paper.fingerprint,
                    "metadata": text_metadata(paper.title, paper.pages[0]),
                    "pages": pages,
                    "warnings": [
                        f"Page {i} has no selectable text."
                        for i, text in enumerate(paper.pages, 1)
                        if not text.strip()
                    ],
                }
            )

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

    @app.post("/api/related")
    def related(query: Question, response: Response):
        """Rank other papers by the best matching passage for a short topic or abstract."""
        response.headers["Cache-Control"] = "no-store"
        if query.temporary is not None:
            raise HTTPException(422, "Provide a short topic and an optional ID to exclude.")
        with heavy_work:
            corpus = index(Question(question=query.question))
            hits = corpus.search(query.question, "dense", min(60, len(corpus.passages) or 1))
            seen = {query.document_id}
            matches = []
            # Short discovery queries otherwise pick up weak semantic matches
            # from the five-paper demo. Keep the wider comparison threshold.
            threshold = (
                0.38 if query.document_id is None and len(query.question.split()) <= 8 else 0.30
            )
            for hit in hits:
                doc = hit.passage.document_id
                if doc in seen or hit.score < threshold:
                    continue
                seen.add(doc)
                matches.append(asdict(hit))
                if len(matches) == 5:
                    break
        return {"hits": matches}

    @app.post("/api/passage")
    def passage(selection: Selection, response: Response):
        response.headers["Cache-Control"] = "no-store"
        if selection.question is None:
            return explain_selection(selection.text)
        lines = selection_reply(selection.text, selection.question)
        if lines is None:
            scoped = Chat(
                temporary=TemporaryPaper(filename="selection.pdf", pages=[selection.text]),
                question=selection.question,
            )
            lines = chat(scoped, response)["lines"]
        # The viewer owns the original page and quote. Synthetic offsets for this
        # one excerpt would incorrectly point to page one of the full PDF.
        return {
            "lines": [
                {"text": line["text"], "glossary": bool(line.get("glossary"))} for line in lines
            ]
        }

    def paper_for(query: Question):
        if query.temporary is None and query.document_id is None:
            raise HTTPException(422, "Choose a document first.")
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
        return report

    @app.post("/api/evidence")
    def evidence(query: Question, response: Response):
        nonlocal reranker
        response.headers["Cache-Control"] = "no-store"
        with generation:
            pages = paper_for(query)["pages"]
            if reranker is None:
                reranker = PassageReranker()
            return {"lines": find_evidence(pages, query.question, reranker)}

    @app.post("/api/chat")
    def chat(query: Chat, response: Response):
        nonlocal reader
        response.headers["Cache-Control"] = "no-store"
        with generation:
            report = paper_for(query)
            prompt = normalize(query.question)
            source = SOURCE_REQUEST.fullmatch(prompt)
            more = prompt in MORE and not OVERVIEW.fullmatch(normalize(query.previous))
            if source or more:
                lines = cited_context(report["pages"], query.anchors, next_sentence=not source)
                return {
                    "lines": lines if source else compose(lines, prompt),
                    "abstained": not lines,
                    "context": "source" if source else "next",
                }
            table = score_table(report["pages"], query.question)
            if table:
                return {"abstained": True, "lines": [], "tablePage": table}
            lines = direct_reply(report["pages"], prompt, query.anchors)
            if lines is None:
                question = (
                    query.previous
                    if SIMPLER.fullmatch(prompt) and query.previous
                    else query.question
                )
                lines = overview_reply(report, question, query.previous)
            if lines is None:
                idx = index(query)
                if reader is None and idx.passages:
                    reader = FlanReader()
                lines = answer_document(idx, reader, report["pages"], question, query.previous)
            lines = compose(lines, prompt)
            result = {"lines": lines, "abstained": not lines}
            if lines and not SIMPLER.fullmatch(prompt):
                result["simpler"] = simpler_reply(lines)
            return result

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
