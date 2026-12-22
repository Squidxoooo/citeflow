# CiteFlow roadmap

## Current implementation

Milestones 1–7 below are implemented on the research-workspace branch. The [README](../README.md) covers the runnable app, sample results and local setup. The [experiment log](system-guide.md) explains what retrieval and reader evaluation showed. The public Docker demo loads its five bundled papers in memory. The writable Compose workspace uses PostgreSQL. Library topic search, related-paper suggestions and side-by-side comparison are available. External literature discovery and verified citation graphs remain future work.

## Original milestone plan

The repository's original README describes a research workspace for discovery,
understanding, semantic search, recommendations, and literature exploration. It
also names comparison, citation graphs, trends, and research roadmaps as planned
features. Those are the product vision, not a list of completed capabilities.

Milestone 1 establishes local PDF ingestion: one file becomes inspectable JSON
with physical page numbers, extracted text, provenance, and extraction flags.
Milestone 2 adds fixed character windows with exact source offsets and explicit
skipped-page reporting. These stages do not yet provide semantic search,
summarization, recommendations, or RAG.

The table records the original proposed sequence and evidence goals.

## Proposed milestones

| Milestone | Deliverable | Evidence needed before moving on |
| --- | --- | --- |
| 1. Inspectable ingestion | Local PDF-to-JSON CLI with page records and failure reporting. | Inspect real papers; verify page mapping and known extraction limitations. |
| 2. Page-aware chunks | Deterministic chunks retaining document IDs, physical pages, and text offsets. | Inspect boundaries; verify that every returned passage can be traced back to its source. |
| 3. Lexical baseline | A simple keyword retrieval method, such as BM25, with a repeatable evaluation command. | Establish retrieval quality and latency on labelled questions. |
| 4. Dense retrieval | Sentence Transformers embeddings and a FAISS index over the same corpus. | Compare against the lexical baseline under the same evaluation conditions. |
| 5. Controlled improvements | Compare lexical, dense, and a documented hybrid method; optionally evaluate reranking. | Change one meaningful component at a time and report gains, regressions, and cost. |
| 6. Evidence-citing RAG | Answers with inspectable supporting passages and an abstention path when evidence is insufficient. | Evaluate retrieval, answer grounding, and citations separately. |
| 7. Application | FastAPI endpoints and a small interface for importing, searching, and inspecting evidence. | Preserve the evaluated pipeline's behavior; measure failures and end-to-end latency. |
| 8. Optional exploration | Multi-paper comparison, recommendations, citation graphs, or trends. | Identify a specific user question and reliable data source before selecting an extension. |

A citation graph needs actual citation relationships. Similarity between paper
embeddings alone is not evidence that one paper cites another. Likewise, trend
analysis needs a sufficiently representative corpus and trustworthy dates; a
small convenience sample cannot establish field-wide trends.

## Evaluation design

Create a fixed, versioned set of questions with evidence labels before tuning
retrieval. Record the source document, physical page, relevant passage, and any
acceptable alternatives. Include answerable questions and questions whose answer
is absent from the corpus. Inspect labels manually and record ambiguity.

Separate development and test questions. Tune chunk sizes, embedding choices,
retrieval settings, prompts, and abstention rules on development data. Reserve
the test set for final comparison; do not repeatedly adapt the system to its
results. If models are trained or fine-tuned, keep evaluation examples and their
answers out of training data.

Decide the split unit explicitly. Questions about the same paper, paper versions,
and near-duplicate papers can make an apparently held-out split too easy. Group
related material where appropriate and report the intended generalization task.
Keep the retrieval corpus and its version explicit: indexing a document needed
to answer a test question is part of retrieval, while tuning on that question's
labels compromises the test.

Useful measurements, once their labels and definitions are established:

- **Recall@k:** fraction of labelled relevant evidence retrieved in the first
  `k` results. Define whether relevance is measured at passage or document level.
- **MRR:** average reciprocal rank of the first relevant result, when finding an
  early relevant result fits the task.
- **Grounded answer quality:** whether the answer is supported and addresses the
  question; assess unsupported claims and appropriate abstention.
- **Citation correctness and completeness:** whether each citation supports its
  associated claim, and whether evidence-requiring claims receive citations.
- **Latency:** ingestion, retrieval, generation, and end-to-end timing, with
  hardware and measurement conditions recorded.

Publish actual observations, including unsuccessful changes. Record corpus
version, configuration, dependency lockfile, command, and commit for each run.
No numeric quality results exist merely because an implementation or demo works.

## Learning checkpoint

Before adding a component, explain the problem it solves, the simpler alternative,
the measurement that could justify it, and a failure case it introduces. Maintain
a short decision log as the answers change.

## Technical references

- [Sentence Transformers: semantic search](https://sbert.net/examples/sentence_transformer/applications/semantic-search/README.html)
- [FAISS: metrics and vector normalization](https://github.com/facebookresearch/faiss/wiki/MetricType-and-distances)
- [Lewis et al.: Retrieval-Augmented Generation](https://arxiv.org/abs/2005.11401)
