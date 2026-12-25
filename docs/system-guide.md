# How CiteFlow works

Follow a single question through the code. Use **Which outlier detector does the hdbscan library support?** as a running example. The paper identifies GLOSH. The development set includes this example, so it is suitable for a walkthrough.

## 1. What the system learns

CiteFlow uses three pretrained neural networks for inference on a CPU. MiniLM maps text to 384-dimensional vectors. The [MS MARCO MiniLM cross-encoder](https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2) scores question and passage pairs. FLAN-T5-small predicts answer tokens from a question and evidence. BM25, FAISS and reciprocal rank fusion are retrieval algorithms. None of these steps updates model weights. The project's experiments concern indexing, evidence selection, retrieval, decoding and evaluation. This is an implementation of a retrieve-then-read RAG pipeline. The original probabilistic RAG training objective is outside its scope. [MiniLM model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) · [FLAN-T5 model](https://huggingface.co/google/flan-t5-small) · [RAG paper](https://arxiv.org/abs/2005.11401)

## 2. From a PDF to evidence

Follow `ingest_pdf` → `chunk_document` → `Library.import_pdf`. The parser records every physical page in order. A content hash identifies the PDF bytes. Each passage stores the page and an inclusive start and exclusive end in the extracted Python string. Size 1,000 and overlap 150 give a stride of 850 characters. A page of length 1,600 produces windows [0,1000) and [850,1600). Overlap keeps some evidence together across a boundary and increases duplicate candidates. Text extraction can reorder columns or omit an image-only page. A physical page number can differ from a printed label. [Ingestion walkthrough](milestone-1.md) · [Chunking walkthrough](milestone-2.md)

One PostgreSQL row stores the original PDF, metadata, ingestion JSON and chunk JSON. This small, append-only collection benefits from atomic writes and straightforward deduplication. PostgreSQL enforces uniqueness on the document hash, including simultaneous imports. A new process reads the same rows and rebuilds its search index. The in-memory index is a derived artifact. On the first search and after a library change, the API compares document IDs and rebuilds under a lock. Storage is roughly proportional to PDF size plus extracted and overlapped text. Larger collections would justify a separate chunk table and persisting embeddings per model revision. [Persistence](../src/citeflow/store.py) · [HTTP service](../src/citeflow/api.py)

## 3. BM25 by hand

Tokenization case-folds text and extracts Unicode letter and number runs. A posting lists a passage and the frequency of a term in it. For a query, sum one contribution per distinct term. With N passages, document frequency df, occurrence count f, passage length L and average length A, the implementation uses

```text
idf = ln(1 + (N − df + 0.5) / (df + 0.5))
term score = idf × f × (k1 + 1) / (f + k1 × (1 − b + b × L/A))
k1 = 1.2, b = 0.75
```

Suppose two equal-length passages both contain x. The IDF is ln(1.2), about 0.182. One occurrence contributes 0.182. Two occurrences contribute about 0.251. Repetition helps with diminishing returns, and a common word earns little. A rare term such as GLOSH has a high IDF. A paraphrase sharing no terms receives zero lexical score. Work per query depends mainly on the lengths of the matching posting lists and sorting the resulting candidates. [Implementation](../src/citeflow/retrieval.py) · [Numeric regression test](../tests/test_retrieval.py)

## 4. Semantic embeddings and FAISS

The tokenizer converts each query or chunk to subword IDs. MiniLM outputs a vector per token. The embedding of a passage is the sum of the non-padding token vectors divided by their count. The attention mask prevents short texts from changing their mean when batched with long texts. Retain the model's 256-token limit, even though chunk length is measured in characters. Truncation can hide a fact near the end of a chunk.

Normalize each vector to unit length. For unit vectors, the inner product equals cosine similarity. For example, normalized (3,4) and (0,2) have similarity 0.8. FAISS `IndexFlatIP` scans every vector and returns the highest inner products. It performs exact search over these embeddings. Computing all scores costs O(Nd) for N chunks of dimension d. The float32 vectors need roughly 4Nd bytes before library overhead. Exact search is a reasonable fit for 31 passages. Approximate indexes introduce a training or tuning decision and a recall trade-off. [Model inference](../src/citeflow/models.py) · [FAISS similarity metrics](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances)

## 5. Combining ranks

BM25 and cosine produce scores on different scales. For each candidate, sum 1/(60 + rank) over the lists that contain it. A passage at lexical rank 1 and dense rank 4 receives 1/61 + 1/64 ≈ 0.0320. A passage appearing only at rank 1 receives 0.0164. This explains how agreement can outweigh a single high rank. It can also suppress the only correct hit from one retriever. The implementation fuses the first 30 candidates per list or k if larger, bounded by corpus size. Equal final scores break by chunk ID. The code and evaluation share the same Index class. [Hybrid retrieval](../src/citeflow/retrieval.py)

## 6. Generating and checking answers

1. Retrieve five chunks by default. Keep physical page and offsets attached at every stage.
2. Split candidates into sentence-like spans. For a question naming a paper by its filename stem, restrict candidates to named documents. On short lists, this can exclude the needed paper if retrieval missed it.
3. Score spans using MiniLM cosine plus 0.8 times the fraction of query keyword weight covered. Weights depend on corpus document frequency. Ignore function words and paper names for this lexical feature. The development run selected this weight. Skip scores below 0.43.
4. Send one evidence span and the question to FLAN-T5. The encoder processes the context. At each decoder step, choose the token with maximum logit. Stop at the end token or 40 steps. Greedy decoding keeps inference reproducible and cheap. It can settle on a locally likely wrong word.
5. Map the generated phrase back to its candidate, tolerating letter case and whitespace differences. Return the original substring and exact page offsets. Reject empty phrases, unsupported text and trivial echoes of the question. Try at most k candidates. Comparison queries can return quotes from two different papers. An empty result triggers abstention.

The output is a collection of short cited claims. It supports inspecting evidence and comparing papers. Some comparisons yield partial evidence. The validator establishes that a phrase occurs at the cited location. Answer relevance requires a separate check. On held-out q12, the reader returned “affine-invariant ‘stretch move’” to a question about a research domain. The correct passage was retrieved at rank one. Improving first-stage retrieval alone would leave that failure intact. [Answer pipeline](../src/citeflow/answer.py) · [Individual predictions](../evaluation/results.json)

## 7. From the browser to a highlighted sentence

```mermaid
flowchart LR
    UI[React reader] --> API[FastAPI]
    PDF[PDF] --> Parse[Pages and chunks] --> DB[(PostgreSQL)]
    DB --> Index[BM25 and MiniLM / FAISS]
    API --> Index
    Index --> Evidence[Ranked evidence]
    Evidence --> Reader[FLAN-T5 and quote check] --> UI
    UI -->|Inspect citation| Page[Page and character offsets]
    Page --> DB
```

The React client submits a question, method and k to `/api/search` or `/api/ask`. A saved-paper citation opens the extracted physical page via `/api/library/{id}/pages/{number}`. JavaScript normally slices UTF-16 code units. Converting the page with `Array.from` preserves the Python code-point offset convention for characters outside the basic multilingual plane. The original PDF is accessible beside the highlight. Local Compose enables imports. The public configuration builds an in-memory read-only library from pinned PDFs at startup and processes questions on the host. It reuses the same ingestion, chunking and retrieval code as the PostgreSQL stack. [Web client](../frontend/src/main.tsx) · [API](../src/citeflow/api.py)

Queries without a scope search the library. A saved paper adds its `document_id`, which restricts indexing to one document. For temporary uploads parsed on the server, `POST /api/summarize?include_pages=true` returns the summary and full extracted page strings. The browser submits `temporary` with a filename and a list of pages. The API rejects mixed scopes. Transient text uses the same page windows as saved documents and a request-local index. Its page links use the tab’s own page text and PDF object URL. A temporary citation refers to the submitted text and does not authenticate a file in the shared collection.

## 8. Interpreting the experiment

Five JOSS papers make a small but inspectable collection. Twenty project-authored questions include paraphrases, exact identifiers, cross-paper comparisons and absent answers. The test positives use different papers from the development positives. Evidence anchors reference a physical page and an exact quote, so duplicate overlapping chunks count once per required fact. Pretrained models may have seen these public papers. This measures retrieval within a known collection, with no claim about an unseen scientific field. [Evaluation design and commands](../evaluation/README.md)

On development, the initial sentence-only reader produced F1 0.050 and correctly abstained on one of two negatives. Adding lexical evidence and revising the prompt and filters together raised F1 to 0.386. Raising lexical weight from 0.35 to 0.8 and splitting PDF footer separators yielded 0.586 with two correct abstentions. Several changes were grouped, so those comparisons do not isolate the causal effect of an individual setting. The final test run used the settings chosen on development. [Final development predictions](../evaluation/dev-results.json)

On the 10 held-out answerable questions, all three retrievers achieved Recall@5 of 1.00 and MRR@5 of 0.90. The informed conclusion here is a tie. Evidence appeared early, the corpus was small, and method differences did not separate at this cutoff. The reader returned an answer on 7/10 positives, correctly abstained on 3/3 negatives and obtained token F1 0.333. Four of seven emitted quotes overlapped a gold citation span. For q17 both storage anchors were retrieved, but the reader returned only the emcee fact. Future experiments should expand independent labels, try harder distractor papers, and compare a span-extraction reader on a fresh test set. [Measured results](../evaluation/results.json)

## 9. Summarize an uploaded paper

Large temporary PDFs (1 MiB and above) use the same PDF.js worker as the page viewer. In supported browsers, CiteFlow hashes the file, extracts every page in order, then sends `POST /api/summarize-text` with the title, filename, fingerprint and page strings. This avoids transferring high-resolution figures to the server. The fingerprint only identifies duplicates in Compare. It never authorizes a library lookup. A failed browser parser falls back to server extraction. The text and page limits cause an error instead of truncation. The full original PDF is available in the reader for verification.

Starting at 12 pages, the reader also ranks passages within numbered sections or conventional headings. When headings are unreliable it groups pages into ranges. The score favors central words, heading overlap and evidence cues, then filters near duplicates. The overview stays separate from appendices and the bibliography. A detected appendix after the references may contribute to the detailed guide. Both paths keep exact source offsets, even when the display removes a citation or rejoins a word. The guide is selective and may miss or misclassify a section. It does not interpret images. Check the original paper before quoting a result or citing a table.

The legacy excerpts field selects up to three original sentences using TF-IDF sentence vectors and a diversity penalty. This path is independent of question answering. The [applied AI field guide](../frontend/public/citeflow-field-guide.pdf) works through the scoring calculation, traces an actual page citation and includes a hands-on experiment for evaluating summaries. A temporary upload to a read-only collection is processed separately from the saved library.


## Reading one paper

The Summary tab ranks candidate sentences by similarity to the document centroid, favors concise introductory descriptions and penalizes repetition. The older points field retains its short budget for API compatibility. The interface reads a separate list of sections. Anchored headings and sentence cues identify methods, results, applications, interpretation and caveats. A distinctiveness check selects up to two passages per section. English editing rules shorten common constructions, so the display text can differ from the source. Glossary entries are separate editorial definitions. It removes common reference markers and line wraps for display. The original page text and code-point offsets stay intact, so selecting **p. 1** reveals the exact evidence. The heuristics are English-oriented and can struggle with tables, unusually long sentences and broken reading order.

The paper reader calls `POST /api/chat` with a question, a single document and optionally the previous question and up to three page and character ranges. The server reconstructs the previous evidence from complete sentences in this paper. It can identify a uniquely matching option from a list, expand common terms and shorten academic wording. Glossary citations show usage in the paper. Broad prompts use the overview and a result when available. Section questions route to corresponding passages. Questions about accuracy require evidence about performance and check a named subject. For other questions, BM25 supplies up to eight relevant windows as a ranking hint. The reader also scans sentences across the paper, including appendices. It filters candidates using requested names, scope, quantities and units. It scores rare terms, word pairs and clues about the question type, then reranks up to 24 sentences with MiniLM. This avoids embedding the entire temporary upload for every question. FLAN-T5 can emphasize a short phrase inside the suggested evidence. A matching phrase can still refer to the wrong comparison or measurement. These steps run on the CiteFlow server. The browser keeps the conversation in memory. The library still uses `/api/ask`.

For a source request, the reader matches the previous offsets to whole sentences in the open paper and returns the original text with whitespace normalized. A follow-up such as “Tell me more” after a specific question looks for a connected sentence immediately after the earlier evidence on that page. It must share a content word and cannot cross a paragraph break. A follow-up to a broad overview can instead expand the summary.

**Find related passages** calls `POST /api/evidence` for the same paper. BM25 selects up to twelve windows of at most 900 characters. The CPU cross-encoder scores each question and window together, truncating to 256 tokens and processing four pairs at a time. At most three distinct matches above a heuristic floor (logit ≥ −3) are shown with a sentence preview. Opening a match uses the original page and character range. The score measures relevance. It cannot verify a claim. The model loads on first use and shares the inference lock with Ask. The response uses `Cache-Control: no-store`. Extra results stay out of follow-up history.

**Explain more simply** uses a shorter formulation or a glossary explanation returned with the previous reply. This action needs no additional request. The separate **Local AI** setting can rephrase the first paragraph when it is long and has no highlighted short answer in the browser. It uses the [Prompt API](https://developer.chrome.com/docs/ai/prompt-api) with an installed model or, after explicit download, [Qwen3 0.6B Q4_K_M](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF) via wllama. The browser checks the pinned weights against a SHA-256 digest, optionally caches them and runs inference in WebAssembly. A slow device or limited memory can prevent rewriting. The original answer stays available. Checks for changed numbers, missing qualifiers and unsupported names reduce errors but cannot guarantee accuracy. The link to Google Scholar Labs has a fixed URL and sends no question, PDF or referrer. Clearing the chat or closing the paper discards the turns.

### Discovery and comparison

Topic search and comparison suggestions use the same MiniLM and FAISS index as semantic search. The client sends a topic or the opening summary to `/api/related`. CiteFlow ranks up to 60 library passages by cosine similarity and takes up to five distinct papers above a 0.30 similarity floor, excluding the open paper by its content hash. That threshold is a heuristic. The two columns align the independent summaries by section and retain separate source offsets. A missing passage indicates an extraction gap. The paper may still discuss that topic.

For temporary papers with over 80 passages, hybrid retrieval uses up to 32 BM25 matches and 16 evenly spaced passages for dense reranking. This bounds most embedding work on the small host but can miss paraphrases. When no words match, it searches the full document. The dedicated semantic search option always covers all passages. BM25 alone skips encoding for temporary inputs.

The passage view uses page offsets. Full page loads PDF.js on demand, renders a canvas from the original file and attempts to highlight a unique normalized text match. Rotation, columns and font encodings can prevent a highlight. The passage and original file remain available. These reader features are outside the library benchmark.

### Check the reading tools

- The long guide recognizes chapter titles above repeated Overview headings. For introductory sections it prefers the opening page and explicit purpose statements. It removes recurring running headers before ranking, while keeping the raw text and offsets for every citation. These are extractive heuristics. A wrong section boundary can still produce a plausible but irrelevant point.
- For a mouse drag on an unrotated left-to-right PDF page, the viewer measures the text spans once, then finds the closest line and character boundary on each animation frame. It commits the selection to React on release. Touch uses native handles. Text view is useful for unusual layouts, but still follows the PDF’s extraction order.
- The page viewer looks for named definitions and matching acronym expansions in available text. It labels examples and general glossary definitions separately. The server applies phrase rules and checks quantities and uncertainty markers. These checks cannot establish that a paraphrase is faithful. Compare it against **Selected text** before citing.
- Try dragging over two lines at each zoom in both directions. Turn on **Notes**, insert a selection, then reload and find it under **Notebook → My notes**. The editor saves each draft under a separate browser storage key. It stores a paper identifier and title for a paper note. Quoted passages enter the draft only when inserted. Download the Markdown before clearing site data.

### Reproduce a single-paper diagnostic

For new documents, start with the [Ask audit](../evaluation/reader/README.md). It separates paper-based regression tests from externally written questions and reports full answers separately from correct abstentions.

Run `uv run python evaluation/check_reader.py` after fetching the models. For each one-source question, the script opens the known paper and checks whether the selected sentence contains the full labeled quote on the right page. It also asks each absent question separately in each of the five papers. It skips multi-source questions. This diagnostic reuses development and benchmark examples during tuning. It measures evidence selection on known papers. The library benchmark evaluates retrieval across all papers and a generated answer, so its scores are separate.

Try asking the emcee paper which field it was originally published in. Inspect the sentence referring to astrophysics, then compare it with q12 in the saved library evaluation. Also inspect q15, where a related description of storing data can distract the model from the requested class name.
