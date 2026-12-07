# Corpus and labels

Five unmodified Journal of Open Source Software PDFs form the demonstration library. Each article carries its authors' CC BY 4.0 notice. The original paper includes the full author list. The manifest records titles, years, DOIs and SHA-256 fingerprints. The extracted text and quoted answers derive from these articles. [License](https://creativecommons.org/licenses/by/4.0/)

| File | Original work |
| --- | --- |
| umap.pdf | McInnes, Healy, Saul & Großberger (2018). [UMAP](https://doi.org/10.21105/joss.00861) |
| hdbscan.pdf | McInnes, Healy & Astels (2017). [hdbscan](https://doi.org/10.21105/joss.00205) |
| arviz.pdf | Kumar, Carroll, Hartikainen & Martin (2019). [ArviZ](https://doi.org/10.21105/joss.01143) |
| corner.pdf | Foreman-Mackey (2016). [corner.py](https://doi.org/10.21105/joss.00024) |
| emcee.pdf | Foreman-Mackey et al. (2019). [emcee v3](https://doi.org/10.21105/joss.01864) |

The 20 project-authored questions were labeled against exact strings from the pinned PDFs before measuring retrieval. Development uses UMAP and hdbscan. Answerable test questions use emcee, corner and ArviZ. All five papers stay in the index throughout. Negative questions include near misses with a real library name. Each cross-paper question requires two distinct evidence anchors. The two splits have 7 and 13 questions. They measure this small, English software-paper collection. Related papers, author overlap and possible pretraining exposure limit generalization.

Run from the repository root after model setup.

```sh
uv run python evaluation/run.py --split dev --output evaluation/dev-results.json
uv run python evaluation/run.py --split test --output evaluation/results.json
```

Each row in the output includes retrieved chunk IDs, per-anchor ranks, accepted quotes and offsets. Recall@5 counts unique required anchors fully contained in the first five chunks, averaged by question. MRR@5 averages the reciprocal rank of the first chunk containing any anchor. Both exclude unanswerable questions. One repeated overlapping chunk cannot earn a second hit for the same anchor.

Token F1 measures multiset word overlap with each reference answer from its own paper. Missing claims score zero. The report averages across required facts, then answerable questions. Citation overlap precision is the fraction of emitted quotes overlapping a labeled span on the correct page, including claims on unanswerable questions in the denominator. This proxy can reward a partial or irrelevant phrase within a long span. Read the actual answers to assess meaning. Answer coverage and correct abstentions expose the cost of a strict quote policy.

Latency uses a warm CPU process, one request at a time, with models and corpus already resident. Search time includes query embedding when required. Answer time includes hybrid retrieval, sentence scoring, generation and span matching. Index initialization is timed separately. Median timings depend on the host.
