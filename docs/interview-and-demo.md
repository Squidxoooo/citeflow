# Learn it, demonstrate it, explain your work

## A first session at the keyboard

1. Start the app with the README quickstart. Open **Library**, select **Passages**, expand **Advanced**, choose **BM25 · words only** and search for `GLOSH`. Predict the most useful hit before inspecting its PDF. Say what information came from the file and what the search algorithm computed.
2. Switch to **Ask** and ask “Which outlier detector does the hdbscan library support?” Open the citation. Find GLOSH on physical page 1 and verify the highlighted substring. Explain why the paper name alone would be inadequate evidence.
3. Ask “What do UMAP and hdbscan offer for dimensionality reduction and grouping data?” Identify the separate claim from each paper. Explain how the algorithm chooses evidence from different documents.
4. Ask “Which optimizer trained GPT-4 and at what learning rate?” Explain the abstention using the contents of the library.
5. Use the Benchmark link in the footer. Find q12 in the individual predictions. Run the same question through search and ask. Distinguish a retrieval error from a reader error using the gold anchor and the returned quote.

## Interview practice

| Question to answer aloud | What a good answer includes |
| --- | --- |
| What makes the project an ML system? | A pretrained transformer maps queries and chunks into a shared vector space. A separate encoder–decoder predicts answer tokens. Deterministic search, citation checks and labeled evaluation make their behavior inspectable. |
| What happens to BM25 when a term occurs 20 times? | Term-frequency saturation limits the gain. IDF discounts terms that occur in many passages. Passage length affects the normalization. Work out the two-passage example in the guide. |
| Why mask padding before pooling? | Padding depends on the other members of a batch. Including it biases the representation of shorter sequences. |
| Why normalize both sides of a FAISS inner product? | Cosine measures direction. Unnormalized inner products reward the length of a vector as well as alignment. |
| Why use rank fusion? | Rank lists avoid a shared score calibration. Consensus can help, and specialized hits appearing in only one list can lose rank. The test comparison tied BM25. |
| How did you avoid rewarding duplicate chunks? | Each gold fact has an exact page span. Multiple hits covering it satisfy that fact once. Cross-paper questions require both facts for full recall. |
| If the two gold facts occur at ranks 2 and 8, what are Recall@5 and reciprocal rank@5? | One of two facts found gives 0.5 recall. The first relevant item at rank 2 gives 0.5 reciprocal rank. |
| Why did retrieval succeed while the answer failed? | Retrieval evaluated five relatively long chunks. The sentence selector and reader face a more precise task. A phrase can be copied correctly while answering the wrong question. Show q12. |
| What did you train? | The project uses pretrained MiniLM and FLAN-T5 in CPU inference. Development labels inform pipeline settings. Describe the code, experiments and interpretation you personally worked through. |
| How does persistence behave across restarts and duplicate imports? | PostgreSQL atomically stores a PDF and its derived JSON by hash. The app reconstructs its in-memory indexes from committed rows. Concurrent insertions of the same bytes hit a unique constraint. |
| What breaks first at 100,000 papers? | Re-encoding the collection, exact vector scans, JSON materialization and full-document retrieval into memory. Measure each before introducing a persistent vector index or background indexing. |
| Can a strong F1 prove factual correctness? | F1 compares words. Synonyms can score poorly and a wrong answer sharing words can score positively. Read the answer, check the quote, and inspect missing claims. |

[Watch the 25-second captioned demonstration](citeflow-demo.mp4)

## A three-minute demonstration

**0:00–0:25.** Open the library and introduce the problem. “I want a reader to be able to check which page supports a cross-paper answer.” Show the five-paper source library and its open-access attribution.

**0:25–1:05.** Run the outlier-detector example. Open its citation, highlight the exact phrase and open the original PDF. Briefly explain document hash, physical page and Unicode offsets. This is a development example chosen to demonstrate the data flow.

**1:05–1:40.** Run the UMAP/hdbscan comparison, then switch to Search for the same question. Point out where the retriever stops and generation begins.

**1:40–2:25.** Show the held-out table. Explain the tie on retrieval, the smaller answer F1, and one incorrect generated quote. Mention that 3/3 unanswerable questions is a small sample.

**2:25–3:00.** In the code, open `Index._bm25`, `MiniLM.encode` and `answer`. Close with a falsifiable next experiment, such as measuring whether an extractive reader improves citation overlap on fresh questions while preserving abstention.

## Establish your own contribution

Before describing this as your work in an interview, run it yourself, re-derive BM25 on two short passages and trace an answer without the guide. Choose an experiment you own. For example, pre-label ten new questions against two additional papers, write down your prediction, change one variable on development and report the result on the new labels. Record your commands, commit and one unexpected outcome. The code in this continuation was developed with Codex assistance. Attribute your own decisions, validation and changes specifically. The following drafts are for use after you can reproduce and explain their claims.

## Resume bullets

- Built and evaluated an AI-assisted multi-paper research workspace with page-level PDF provenance, BM25, MiniLM/FAISS retrieval and reciprocal rank fusion.
- Compared three retrievers on a five-paper benchmark with 20 labeled questions. Measured a held-out Recall@5 of 1.00 across 10 answerable questions and diagnosed a gap between retrieval and reader quality (answer token F1 0.333).
- Integrated CPU-based cited question answering with FastAPI, PostgreSQL, React/TypeScript and Docker, including exact quote inspection, duplicate-safe importing and an abstention path.

## LinkedIn draft

I’ve been building CiteFlow to understand an applied AI question: when a system answers from research papers, how can I check whether the answer is supported?

The part I found most instructive was the gap between finding evidence and answering correctly. In a small held-out evaluation, BM25, dense search and hybrid search each retrieved every labeled passage within the top five. The answer model still produced a token F1 of 0.333. In one case the right passage ranked first, but the model quoted an MCMC move when the question asked for a scientific domain.

CiteFlow lets me inspect that failure directly. Each answer links to the physical PDF page and highlights the source words. I used Codex during development and included the labeled questions, model choices and individual errors so the experiment can be reproduced. My next learning goal is to compare the reader against a span-extraction baseline on fresh papers.

[Project on GitHub](https://github.com/Squidxoooo/citeflow/tree/feat/research-workspace)

## Check yourself without the code

Draw the pipeline from a PDF byte to a highlighted phrase. Circle the two places that run pretrained models. Explain one false positive and one abstention. Name a metric that would change if the correct evidence moved from rank 1 to rank 4 and another metric that would stay constant. The first is reciprocal rank. Recall@5 stays constant when the same required evidence remains in the top five.
