# Milestone 2: chunks with source references

## Goal

Split extracted page text into smaller passages for future retrieval while
keeping each passage traceable to its source. This milestone adds a simple,
deterministic baseline. It does not yet search, calculate embeddings, or generate
answers.

## Run it

Start in the repository root after applying the milestone 2 patch. Use the
ingestion report you already created; no additional dependencies are needed.
Enter each command separately.

```bash
uv run citeflow chunk data/processed/citeflow-demo.json --output data/processed/citeflow-demo-chunks.json --chunk-size 200 --overlap 40
```

```bash
uv run python -m json.tool data/processed/citeflow-demo-chunks.json
```

```bash
uv run pytest -q
```

The output path must be new: existing files are preserved. For another experiment,
choose another output filename so you can compare the results.

## Understand the windows

`chunk_size` is the maximum number of characters in a passage. `overlap` is the
number repeated between neighboring windows on the same page. The next window
starts `chunk_size - overlap` characters after the previous start.

For a hypothetical 450-character page, size 200 and overlap 40 give:

| Window | Start, inclusive | End, exclusive | Length |
| --- | --- | --- | --- |
| 1 | 0 | 200 | 200 |
| 2 | 160 | 360 | 200 |
| 3 | 320 | 450 | 130 |

The step is 160. Processing stops when a window reaches the page's end; it does
not add another redundant final window. Wholly whitespace windows are omitted.
Each new page starts its own windows at offset zero, so a chunk never crosses
physical pages.

The defaults are 1,000 characters with 150 characters of overlap. These are
initial comparison settings, not measured optima. The smaller 200/40 example
makes the boundaries easier to inspect.

## Source references

The output identifies itself with `artifact_type: "chunks"` and
`schema_version: 1`. It preserves the document ID, source filename, parser
information, chunking configuration, and review warnings.

Each chunk contains:

- `chunk_id`: a deterministic ID derived from the document ID, page number,
  offsets, and exact chunk text. Renaming the source alone does not change it.
- `document_id`: the original PDF's content identity from ingestion.
- `page_number`: the one-based physical PDF page.
- `char_start` and `char_end`: zero-based offsets into that page's extracted text.
- `text`: the exact source substring, without rewriting or trimming.

The central invariant is this Python expression:

```python
chunk["text"] == page["text"][chunk["char_start"] : chunk["char_end"]]
```

Offsets count Python string characters: Unicode code points. They are not byte
offsets, model tokens, or necessarily complete visible characters such as a
letter combined with an accent. The end offset is excluded from the slice.
See [Python's text sequence documentation](https://docs.python.org/3.12/library/stdtypes.html#text-sequence-type-str).

## Review and failure behavior

Pages marked `empty` or `error` are skipped and listed in `skipped_pages`; their
physical page numbers remain unchanged. A source report that needs review keeps
that status after chunking. Its warnings remain visible even if other pages
produce useful chunks.

Exit `0` means an `ok` report was saved. Exit `3` means a report was saved and
needs review. Invalid input, invalid settings, no usable chunks, or an output
failure produces exit `1`. Invalid command syntax produces exit `2`.

## Limits to investigate

Fixed character boundaries can split words or sentences. Evidence spanning two
pages remains in separate chunks. Overlap repeats evidence, so future retrieval
will need to handle duplicate hits and citations. Character limits do not ensure
that an embedding model's token limit is respected; check the selected model's
tokenizer later. No retrieval-quality improvement has been measured yet.

## Learning checkpoint

1. Why is the step 160 when size is 200 and overlap is 40?
2. Locate a chunk's exact substring in its source page. Does the invariant hold?
3. What happens if overlap equals chunk size?
4. Find a boundary that splits a sentence. What information could retrieval lose?
5. Why can a valid chunk report still require review?
