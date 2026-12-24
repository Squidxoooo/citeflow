# CiteFlow

[Open CiteFlow](https://citeflow-reader.onrender.com) to discover papers in a small research library, understand their methods and results, compare the evidence behind two papers, and keep cited passages in a personal notebook. Bring your own PDFs or start with five open-access papers. The models run on CPU without an inference API key.

![CiteFlow PDF reader, topic search and published papers](docs/images/research-desk.png)

[See the reader](docs/images/reader.png) · [Read the interview and demo guide](docs/interview-and-demo.md)

## Host the public beta

[Deploy the Docker app to Render](https://render.com/deploy?repo=https://github.com/Squidxoooo/citeflow) using the included free web service configuration. Confirm the plan and workspace usage limits before approving. The service sleeps after inactivity. The first request can take longer while it wakes up. [Hosting and verification](docs/deployment.md)

## Try it locally

From this checkout, start Docker Compose. The first build downloads the pinned dependencies and about 138 MiB of model files.

```sh
docker compose up --build -d
```

Open [CiteFlow](http://localhost:7860) and choose **Hierarchical density based clustering**. Open **Ask** and select **Which outlier detector does the hdbscan library support?** Choose **p. 1** to inspect the source sentence. Select **Full page** to check the original layout and figures. [Interactive API docs](http://localhost:7860/docs)

## Read your own paper

Search for a topic such as “Bayesian statistics” or open a text-based PDF up to 50 MiB. Temporary papers can have up to 500 pages and 1,000,000 extracted characters.

- **Summary** groups evidence by the research question, methods, findings, applications and limitations when the paper supports them. Open a page link for the passage and the original page. For papers with at least 12 pages, **Detailed guide** opens a second reading path when enough passages are available. Expand one section or all of them, switch between serif and sans serif, or enter an original page number to inspect figures, tables and appendices before citing. Text extraction can miss details. Key terms come from a small editorial glossary.
- **Ask** about a finding, measurement or term. Try “Give me the key takeaways in bullet points” or “How did they test their idea?” On a specific answer, try “Tell me more” for nearby context or “Where does it say that?” for the source text. Check page links before quoting. Ask can miss facts and return a related sentence that does not answer the question.
- **Find related passages** checks up to twelve more candidate passages and shows up to three matches with page links. The model runs on the CiteFlow server only when you ask for this search. Running the app locally with Docker keeps this processing on your machine. **Open Google Scholar Labs** opens a separate tab without passing along your question or paper.
- **Read & highlight** opens a selectable PDF page. Drag across a sentence and choose **Explain simply**, **Define terms**, **Ask**, **Save** or **Copy citation**. The same tools are available on a cited passage. Text view reflows the page. CiteFlow looks for explicit definitions and matching acronym expansions in the open page and the extracted pages of the current upload. It distinguishes source material from the general glossary. Phrase rules and simple percentage comparisons have limited coverage. With Local AI enabled in Ask, an open reader can also try an on-device rewrite. If a selection is hard to interpret, try a complete sentence. Ask here is restricted to the selected text.
- **Notes** opens a writing area alongside the summary or PDF. Insert a selection and its citation, give the note a title or color, and pin it. **Notebook → My notes** lets you write independently of a paper, search your writing, copy it or download a Markdown file for Obsidian or Notion. There is no third-party sync.
- **Notebook → Saved passages** saves the original quote, source title, page, available citation metadata and any answer you bookmarked. Add a note and comma-separated tags, search across papers, or export the visible results as Markdown. Reopen the source from the library or choose the original upload again. The browser verifies a reselected file by its SHA-256 fingerprint before opening it.
- **Search** shows matching passages. Open **Advanced** to compare keyword, semantic and hybrid retrieval.
- **Compare** aligns two papers by section. Pick a suggested library paper or upload a second PDF for temporary comparison. Each column opens its own evidence. Similarity alone cannot establish agreement or a citation relationship.
- **Library** finds papers by topic. Its Ask tab uses the original short-answer model. The saved benchmark describes that workflow.

**Notebook privacy.** Writing autosaves. Bookmarks require an explicit save. Notes are stored in this browser profile on this site. They are visible to others with profile access and are lost when site data is cleared. Export a copy first. The notebook does not store the PDF or sync entries to the server. Explain, Define and passage questions send the selected text to CiteFlow. Copy and Save run locally. Highlights in reopened PDFs depend on a unique text match.

**Local AI** is optional in a paper’s Ask tab. It uses an installed browser model if available. Otherwise you can choose a download of about 407 MB including Qwen3 0.6B from Hugging Face. Rewriting runs on the device without an API key. When the first part of an answer is long, CiteFlow can offer a simpler version alongside the original wording. The model can make mistakes. Check the cited page, especially for numbers and qualifications. To clear the cached weights, choose **Turn off** and **Remove download**.

Local Docker Compose saves imported papers in PostgreSQL across restarts. The standalone public image has a read-only library of five papers. For temporary PDFs from 1 MiB, compatible browsers extract text locally and send the complete page text, filename, title and file fingerprint to CiteFlow. Small PDFs and fallback uploads are read on the server and the temporary file is deleted. The original stays available in the tab. The tab keeps the text and sends it with each question or search, so temporary papers never join the shared collection. Refreshing the tab clears them. Use non-sensitive papers. [Deployment and limits](docs/deployment.md)

[Download Inside CiteFlow, the applied AI field guide (PDF)](frontend/public/citeflow-field-guide.pdf) · [Editable print source](docs/field-guide.html)

## What happens to a question

| Stage | Implementation | What you can inspect |
| --- | --- | --- |
| Ingest | pypdf, SHA-256, physical pages, fixed 1,000-character windows with 150-character overlap | Original file, review warnings, page-local offsets |
| Retrieve | BM25 inverted index, masked-mean MiniLM embeddings, normalized FAISS inner-product search, reciprocal rank fusion | Top passages under each method |
| Read | Sentence scoring and quantized FLAN-T5-small with greedy decoding | Short answers per paper or an abstention |
| Verify | Match generated text to a source substring and recover its exact offsets | Cited passage and original PDF page with a best-effort highlight |
| Serve | FastAPI, PostgreSQL, React and TypeScript in a single app plus a database | Library, research desk, evaluation panel and API |

The semantic encoder, passage reranker and generative reader use pretrained weights. The code implements scoring, rank fusion, pooling, decoding, evidence checks and evaluation locally. [Code and mathematics walkthrough](docs/system-guide.md)

## Measured results

### Ask about one paper

**Use Ask to find evidence and check the page before citing it.** On a sample of 60 externally authored QASPER questions across 55 papers, the first pass gave complete supported answers on 3 of 56 answerable questions. After reviewing failures and making changes, the same set yielded 5 of 56. Many questions require lists, multiple passages or tables. The retest is a regression check.

In a separate passage search test on 60 other QASPER papers, a reference passage appeared in the top three for 29 questions after reranking and 24 with BM25 alone. First place went from 14 matches to 13. We kept the extra search optional. These counts measure evidence retrieval only.

A separate audit used 112 project-written questions on 16 real PDFs. On the last four new PDFs, the first pass answered 14/20 factual questions and correctly declined 7/8 unsupported questions. [See the audit, per-question verdicts and reproduction steps](evaluation/reader/README.md).

### Search and answer across the library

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

![CiteFlow original PDF view with the cited passage highlighted](docs/images/citation.png)
