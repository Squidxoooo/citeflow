# CiteFlow

CiteFlow is a research-paper workspace that answers questions with inspectable PDF evidence. Ask about one paper or compare two, then open a citation to see the words the model used on the original physical page. Five open-access papers ship with the app. The models run on CPU with no inference API key.

![CiteFlow research desk with question entry, retrieval controls and five indexed papers](docs/images/research-desk.png)

[Watch the 25-second captioned walkthrough](docs/citeflow-demo.mp4) · [Read the interview and demo guide](docs/interview-and-demo.md)

## Try it locally

From this checkout, start Docker Compose. The first build downloads the pinned dependencies and about 116 MiB of model files.

```sh
docker compose up --build -d
```

Open [the research desk](http://localhost:7860) or [interactive API documentation](http://localhost:7860/docs). Ask **Which outlier detector does the hdbscan library support?** Select the citation beside “GLOSH” to inspect physical page 1. Try **Search passages** with the same question and switch between BM25, dense and hybrid retrieval.

The local Paper library accepts PDFs up to 8 MiB. PostgreSQL retains the original bytes, page text, parser provenance and chunk reports in a named volume across restarts. `docker compose down` stops the app and preserves that volume. The standalone Docker image serves the five bundled papers without an external database. [Public deployment instructions](docs/deployment.md)

## Summarize a paper and learn the pipeline

Choose **Upload & summarize** on the research desk. The app selects up to three representative sentences from the PDF and links each one to its physical page. A writable workspace also saves the paper for search and QA. In a read-only collection, a temporary upload gets a summary without adding a document to the shared database. A saved paper can be summarized again from the library. The header includes a persistent dark-mode switch.

[Download Inside CiteFlow, the applied AI field guide (PDF)](frontend/public/citeflow-field-guide.pdf) · [Editable print source](docs/field-guide.html)

## What happens to a question

| Stage | Implementation | What you can inspect |
| --- | --- | --- |
| Ingest | pypdf, SHA-256, physical pages, fixed 1,000-character windows with 150-character overlap | Original file, review warnings, page-local offsets |
| Retrieve | BM25 inverted index, masked-mean MiniLM embeddings, normalized FAISS inner-product search, reciprocal rank fusion | Top passages under each method |
| Read | Sentence scoring and quantized FLAN-T5-small with greedy decoding | Short answers per paper or an abstention |
| Verify | Match generated text to a source substring and recover its exact offsets | Highlighted quote on the extracted page with a link to the original PDF |
| Serve | FastAPI, PostgreSQL, React and TypeScript in a single app plus a database | Library, research desk, evaluation panel and API |

The semantic encoder and generative reader use pretrained weights. The code implements scoring, rank fusion, pooling, decoding, evidence checks and evaluation locally. [Code and mathematics walkthrough](docs/system-guide.md)

## Measured results

The benchmark uses five JOSS papers, 31 passages and 20 labeled questions. Seven questions guided development. The held-out set contains ten answerable and three unanswerable questions. The answerable questions target papers held out from development labels. Both splits search the same collection.

| Retriever | Recall@5 | MRR@5 | Median warm search |
| --- | ---: | ---: | ---: |
| BM25 | 1.000 | 0.900 | 0.10 ms |
| MiniLM + FAISS | 1.000 | 0.900 | 4.86 ms |
| Reciprocal rank fusion | 1.000 | 0.900 | 4.49 ms |

All three retrievers tied on these quality measures. The hybrid reader achieved **0.333 answer token F1**, returned a quote on **7/10** answerable questions, and abstained on **3/3** absent-answer questions. **4/7** emitted quotes overlapped a gold evidence span. Median warm question-to-answer time in the evaluation process was **619 ms**. Timing is a single sequential x86-64 CPU run and excludes HTTP, database access and cold start.

One failure is particularly informative. For a question about the scientific domain where emcee was first published, the correct passage ranked first. The reader quoted an MCMC move. The quote is traceable, yet it answers a different question. The dataset is small, reference answers are short, and the PDFs contain extraction artifacts. [Questions and scoring](evaluation/README.md) · [Per-question predictions](evaluation/results.json) · [Development results](evaluation/dev-results.json)

## Run the pipeline or experiments

Use Python 3.12 and uv. The original ingestion and chunking CLIs continue to work without a database or model downloads.

```sh
uv sync --locked
uv run python examples/make_demo_pdf.py
uv run citeflow ingest data/raw/citeflow-demo.pdf -o data/processed/citeflow-demo.json
uv run citeflow chunk data/processed/citeflow-demo.json -o data/processed/citeflow-demo-chunks.json
```

Both CLI commands preserve existing output files. Exit code 0 means a report was saved with no review flags, 3 means review the saved report, 1 means a fatal error and 2 indicates invalid arguments. Empty or failed pages keep their original positions. Scanned pages need a separate OCR workflow. [Ingestion](docs/milestone-1.md) · [Chunking](docs/milestone-2.md)

```sh
uv run python scripts/fetch_models.py
uv run python evaluation/run.py --split dev
uv run python evaluation/run.py --split test
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
npm --prefix frontend ci
npm --prefix frontend run build
```

Set `CITEFLOW_TEST_DATABASE_URL` to a PostgreSQL database where the test user can create a temporary schema to include the full import/search/answer/restart integration test. It also requires the downloaded models. Set `CITEFLOW_MODELS` to override the `models/` directory. The model downloader verifies SHA-256 hashes against pinned upstream revisions. [Model manifest](scripts/fetch_models.py)

## Verify a release

Run `python evaluation/diagnose.py` to inspect the saved development failures offline. After starting the seeded server, run `python scripts/smoke_demo.py` to check the database or bundled library, ask a real question and verify the highlighted text on its physical page. Pass a deployed app origin as the first argument to check a remote instance.

## Explore the project

- [Architecture, math, experiments and limitations](docs/system-guide.md)
- [Three-minute demo, interview practice, resume bullets and LinkedIn draft](docs/interview-and-demo.md)
- [Benchmark corpus, licensing and metric definitions](evaluation/README.md)
- [Docker deployment and public hosting](docs/deployment.md)
- [Project roadmap and milestone history](docs/roadmap.md)

![CiteFlow citation inspector highlighting the answer on its extracted page](docs/images/citation.png)
