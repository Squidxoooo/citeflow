# CiteFlow

> Navigate the flow of research.

CiteFlow is an AI-powered research workspace designed to help students and researchers discover, understand, connect, and explore research papers.

## Vision

CiteFlow aims to turn the research process into a connected workflow:

Paper Discovery → Understanding → Semantic Search → Recommendation → Literature Exploration

## Feature Roadmap

- [x] Page-preserving PDF text ingestion through a local command-line tool
- [x] Fixed character chunks retaining document, page, and text-offset references
- [ ] Paper metadata extraction
- [ ] Paper summarization
- [ ] Semantic search
- [ ] Similar paper recommendations
- [ ] Retrieval-Augmented Generation (RAG)
- [ ] Multi-paper comparison
- [ ] Citation graph exploration
- [ ] Research trend analysis
- [ ] Personalized research roadmaps

## Planned Application Stack

- Python
- NLP
- Machine Learning
- FastAPI
- Sentence Transformers
- FAISS
- PostgreSQL

## Status

Milestones 1 and 2 implement local PDF-to-JSON ingestion and traceable text
chunks. Search, model inference, summaries, and the web application are future work.

This project is being built incrementally as a long-term AI/ML and software engineering project.

## Run the First Milestone

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run
these commands from the repository root:

```bash
uv sync --locked
uv run python examples/make_demo_pdf.py
uv run citeflow ingest data/raw/citeflow-demo.pdf --output data/processed/citeflow-demo.json
uv run python -m json.tool data/processed/citeflow-demo.json
```

The demo contains two explicitly synthetic pages with known text. It is a
functional demonstration, not a research dataset or an ML benchmark. The
generator and ingestion command both refuse to overwrite existing files.

To ingest your own PDF:

```bash
uv run citeflow ingest /path/to/paper.pdf --output data/processed/paper.json
```

Each report records the original file's SHA-256, parser version, text from each
physical PDF page, and extraction warnings. Physical pages start at 1; they can
differ from printed page labels. Empty pages and extraction errors keep their
positions. No OCR or layout-correctness guarantee is included.

Exit codes: **0** = report saved with text on every page; **3** = report saved
and needs review; **1** = fatal input/output failure; **2** = invalid CLI usage.
An `ok` status does not certify reading order or scientific accuracy.

## Create Chunks for Future Retrieval

Use the ingestion report from the first milestone:

```bash
uv run citeflow chunk data/processed/citeflow-demo.json --output data/processed/citeflow-demo-chunks.json --chunk-size 200 --overlap 40
```

Each chunk is an exact substring of one extracted page and records its document
ID, physical page number, and character offsets. These small demo windows make
the boundaries visible. The defaults (1,000 characters, overlap 150) are initial
baseline settings; their retrieval quality has not been measured. Character
counts are not model token counts.

Empty/error pages are listed as skipped, and review warnings remain visible.
The chunk command uses the same exit codes and output-preservation policy as
ingestion. See the walkthrough before treating a reviewable report as index-ready.

## Development

The current runtime is Python 3.12 with pypdf. The CLI uses Python's standard
library. pytest, Ruff, and ReportLab are development dependencies; ReportLab
creates local test PDFs. Dependency versions are recorded in `uv.lock`.

```bash
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

Raw PDFs and extracted reports are excluded from Git through `.gitignore`.

## Understand the Design

- [Milestone 1 walkthrough](docs/milestone-1.md): commands, schema, limitations,
  source-inspection exercise, and questions to explain the implementation.
- [Milestone 2 walkthrough](docs/milestone-2.md): character windows, overlap,
  exact text offsets, limitations, and learning exercises.
- [Development and evaluation roadmap](docs/roadmap.md): proposed milestones
  connecting this ingestion foundation to measurable retrieval and cited answers.
