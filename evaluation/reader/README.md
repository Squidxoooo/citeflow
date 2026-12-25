# Ask release audit

**Use Ask as a starting point for checking a paper.** The hardest problem is answering the requested question, even when the cited passage really exists. A reliable example from the PDF checks is finding the training corpus. A common failure on unfamiliar papers is returning a sentence about a comparison that never names the models.

## Independent questions

The external sample uses [QASPER](https://aclanthology.org/2021.naacl-main.365/) dev v0.3. Its questions, answers and supporting evidence were written outside CiteFlow. Sort the question IDs by SHA-256 and take the first 60, spanning 55 NLP papers. No filtering by outcome or difficulty. The title and abstract form the first input block. Each later block contains one section. Citations here point to blocks, **not original PDF page numbers**. Figure images, tables outside the section text and their captions were excluded. Formula and citation placeholders remain. The resulting scores are specific to this reader test and are not official QASPER leaderboard metrics.

| Run | Supported answer / 56 | Incomplete or wrong | No answer on answerable | Correct declines / 3 |
| --- | ---: | ---: | ---: | ---: |
| Previous reader c6182cc | 3 | 40 | 13 | 1 |
| First external run 3489efa | 3 | 40 | 13 | 1 |
| Retest after inspecting errors 9582a0d | 5 | 33 | 18 | 2 |

One additional question had conflicting annotations on answerability. It remains in [the review log](external-reviews.jsonl) as disputed. The first two runs got different questions right. The retest recovered a named baseline and a relative F1 result. It also declined more answerable questions. Retrieving lists, combining multiple passages and handling missing tables remain important weaknesses. No general improvement on unseen questions has been established.

## Searching for additional evidence

[The retrieval check](ranking.py) excludes all 55 papers in the answer audit. It takes one question from each of 60 other QASPER dev papers in SHA-256 order by question ID. It skips questions where any annotator marked the question unanswerable or where no reference paragraph has eight or more tokens. The same section text is available to both methods. A hit requires that a returned passage contain a reference paragraph or be contained in one after token normalization. For every returned passage, the script checks the offsets against the input block.

| Method | Reference match in first result | Reference match in first three |
| --- | ---: | ---: |
| BM25 | 14/60 | 24/60 |
| BM25 followed by MS MARCO MiniLM on up to 12 candidates | 13/60 | 29/60 |

On this sample, reranking helped when readers can inspect several options. It did slightly worse at rank one. For that reason the extra search runs on request and leaves the main answer alone. These are passage matches, not complete answers. Partial paragraph matches can miss key facts. This test uses section text, so it does not measure PDF layout or extraction errors. Replaying it after adjusting the passage boundaries for PDF citations gave the same counts.

## Testing PDF uploads

The [questions and reference facts](cases.json) cover 16 public arXiv papers. Google Scholar declined automated access. The files came directly from arXiv. Each paper has five answerable questions and two questions whose requested facts were judged absent. The reference pages are examples of where to check a fact. Other pages can support the same fact. Node runs the same PDF.js text extraction procedure as the browser upload path, including for small PDFs. This tests text-based temporary uploads through FastAPI, not the alternate server PDF parser or the full browser UI.

Each cell lists supported answers out of 20 followed by correct declines out of 8. The first pass uses the revision shown, before inspecting reader results on that group. Fresh sets were added when earlier groups exposed issues. The final column replays cases that guided fixes.

| Group | Papers | Previous reader | First pass on new papers | Retest |
| --- | --- | --- | --- | --- |
| dev | BERT, ResNet, gravitational waves, NLP energy use | 11/20 · 0/8 | Development only | 20/20 · 8/8 |
| test | SQuAD, Adam, TRAPPIST-1, geography of happiness | 14/20 · 1/8 | 16/20 · 5/8 at c9ff241 | 20/20 · 8/8 |
| final | YOLO, collaboration networks, word vectors, M87 | 15/20 · 2/8 | 15/20 · 7/8 at c7ecf50 | 20/20 · 8/8 |
| release | Atari, artistic style, Kepler-186, labor exposure | 14/20 · 2/8 | 14/20 · 7/8 at 2a1d03c | 20/20 · 8/8 |

All 112 PDF questions are now **regression checks**. Reporting the retest as 100% accuracy on new papers would be misleading. The answer keys were committed in f1b11d2, 4e441ba and 5a16218 before the respective evaluations. Only use 9582a0d for the last retest column. The separate five-paper [library benchmark](../README.md) evaluates a different API.

## How to read the scores

- The runs use one question at a time, the default server reader, no conversation history, no on-device rewrite and no paid inference service. Neither references nor answerability labels enter the request. The runner fails if a cited range does not exactly reproduce its source text. A passing range check establishes provenance only.
- One AI reviewer graded answers against the references and cited passages. No human reviewer independently graded the results. For the external comparison the two responses were presented in shuffled order per question, with version labels hidden. Authoring and grading the PDF cases in the same development session introduces bias.
- A supported answer must give the requested fact with the right subject, units and qualifications and agree with at least one substantive reference. Equivalent wording counts. A correct number for a different experiment, an incomplete list, a generic definition for a specific baseline or a restatement of the question fails. Minor extraction artifacts count against readability but do not invalidate an otherwise complete fact. For instance, the old Adam response clipped a trailing parenthetical after correctly stating the initial value and resulting bias.
- An empty answer on a question with an answer is a miss. On an absent question, only declining counts. If external annotators disagree on whether the question is answerable, the item is reported separately. The three unambiguously absent external cases are too few for estimating a population rate.
- The [PDF log](reviews.jsonl) and [external log](external-reviews.jsonl) contain question IDs, verdicts, source ranges and response digests. Ranges are one-based page or block numbers with zero-based, end-exclusive character offsets. The digest covers the ID, displayed text, source coordinates and table pointer. It excludes timing. Regrade changed outputs before drawing conclusions.

## Reproduce

Use Python 3.12 with the locked dependencies and Node 24. From the repository root run the following. The review summaries alone work without downloading any PDFs or models.

```sh
python evaluation/reader/review.py
python evaluation/reader/review.py --external
uv sync --locked
uv run python scripts/fetch_models.py
npm ci --prefix frontend
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false MALLOC_ARENA_MAX=2
work=$(mktemp -d)
curl -fLsS https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz -o "$work/qa.tgz"
tar -xOf "$work/qa.tgz" qasper-dev-v0.3.json > "$work/dev.json"
uv run python evaluation/reader/ranking.py "$work/dev.json"
uv run python evaluation/reader/external.py "$work/dev.json" > "$work/external.jsonl"
python evaluation/reader/review.py --external --verify "$work/external.jsonl"
```

To test the PDF cases, save the corresponding files as `$work/<key>.pdf` using the keys in [cases.json](cases.json). For example, use [the Atari PDF](https://arxiv.org/pdf/1312.5602) as `atari.pdf`. Each URL is `https://arxiv.org/pdf/<arxiv>` with the identifier in that file. If the current version has changed, use the arXiv version history. The runner checks each file hash and rejects mismatches.

```sh
for group in dev test final release; do
  uv run python evaluation/reader/run.py "$group" "$work" > "$work/$group.jsonl"
  python evaluation/reader/review.py --verify "$work/$group.jsonl"
done
```

For one paper add `--only atari` to the release run and inspect its JSONL directly. Verification requires complete groups. To rerun an earlier reader, extract that revision's src directory and keep the current runner. For example, this replays the previous reader on QASPER.

```sh
mkdir "$work/old"
git archive c6182cc src | tar -x -C "$work/old"
PYTHONPATH="$work/old/src" uv run python evaluation/reader/external.py "$work/dev.json" > "$work/old.jsonl"
python evaluation/reader/review.py --external --stage before --verify "$work/old.jsonl"
```

The next quality check should use new questions, a separate reviewer, table-aware evidence and explicit credit for useful partial answers alongside the strict score. Keep this sample for regressions.
