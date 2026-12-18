# Should the reader see neighboring sentences?

**Decision: keep the single-sentence reader.** These are development observations on five positive and two negative questions. No held-out examples were used in this comparison.

We tested whether adding the sentences before and after a candidate would supply context for short questions. Both runs used the same five papers, labels, top-five hybrid retrieval, MiniLM and FLAN-T5-small weights. In the experimental run, candidates were expanded before sentence scoring and decoding. Duplicate windows were collapsed. Expansion stops at chunk boundaries and explicit section separators. The comparison tests these changes together.

| Development metric | [Single](single.json) | [Neighbors](neighbors.json) |
| --- | ---: | ---: |
| Answer token F1 | 0.586 | 0.200 |
| Quotes overlapping a reference | 4/6 | 1/6 |
| Correct abstentions | 2/2 | 2/2 |
| Hybrid recall at five | 1.000 | 1.000 |
| Median answer time, one CPU run | 297 ms | 693 ms |

For q4, both runs quoted “a number of useful features” when the question asked for an estimator interface. The source says “scikit-learn compatible API”. For q3, the short context produced “a pretrained embedding space” but the expanded version quoted a speed comparison. Source offsets verify where the quote came from, not whether it answered the question.

Time varies by host. This small experiment cannot establish which context length is best for other corpora. A useful follow-up would hold ranking fixed and expand only the decoder input.

## Reproduce from the experiment/reader-context branch

Run from the repository root with Python 3.12 and uv. Choose new output filenames on repeat runs.

```sh
uv sync --locked
uv run python scripts/fetch_models.py
uv run python evaluation/run.py --split dev --output single-run.json
uv run python evaluation/run.py --split dev --neighbors --output neighbor-run.json
```
