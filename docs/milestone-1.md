# Milestone 1: inspectable PDF ingestion

## Goal

Convert one local PDF into JSON that a person can audit before its text reaches
search or a language model. Preserve every physical page, including pages whose
text extraction is empty or fails. This milestone uses Python 3.12, standard
library `argparse` and JSON, and `pypdf`.

It records file provenance, not bibliographic metadata such as authors, titles,
DOIs, or publication dates.

`argparse` keeps the command interface small and explicit. JSON makes page
records easy to inspect and consume later. `pypdf` provides PDF parsing and text
extraction without adding an ML model to this first stage. ReportLab is a
development dependency for generating synthetic PDF examples and test fixtures.

## Run it

From the repository root, install the locked dependencies:

```bash
uv sync --locked
```

Generate the synthetic demo, then ingest it:

```bash
uv run python examples/make_demo_pdf.py
uv run citeflow ingest data/raw/citeflow-demo.pdf --output data/processed/citeflow-demo.json
```

The synthetic demo has two text pages; a successful run should save an `ok`
report with two page records.

The general interface is:

```bash
uv run citeflow ingest INPUT --output OUTPUT
```

Use a new output filename for each run: the command refuses to overwrite an
existing file. Run the tests with `uv run pytest`.

## Output contract

The report uses `schema_version: 1`.

| Field | Meaning |
| --- | --- |
| `document_id` | SHA-256 of the original PDF bytes. This identifies exact file content, not the scholarly identity of a paper. |
| `source_filename` | Input filename. |
| `source_bytes` | Size of the original input in bytes. |
| `parser` | Parser name (`pypdf`), installed version, and `text_extraction_mode` (`plain`). |
| `pages` | One record per physical PDF page, in document order. |
| `page_count` | Total physical pages. |
| `pages_with_text` | Number of pages whose extracted text contains non-whitespace characters. |
| `empty_pages` | Number of pages whose extraction contains no non-whitespace text. |
| `failed_pages` | Number of pages whose extraction raised an error. |
| `warnings` | Report-level extraction warnings. |
| `status` | `ok` or `needs_review`. |

Each page record contains:

- `page_number`: one-based **physical PDF page number**. This may differ from the
  number printed on the page, such as a cover page followed by page “1”.
- `text`: raw text returned by the extractor; this stage does not rewrite it.
- `status`: `ok`, `empty`, or `error`.
- `error`: an error description when extraction failed, otherwise `null`.

Page-level failures retain their page record so that later pages do not shift
position. Empty or failed pages cause a `needs_review` report. A report marked
`ok` means the extraction checks passed; it does not establish that reading order
or scientific content was recovered correctly.

## Failures and exit codes

Encrypted PDFs, unreadable inputs, documents that cannot be parsed, and zero-page
PDFs are rejected. Page-level text extraction errors in an otherwise readable
document are recorded in the report.

| Exit code | Meaning |
| --- | --- |
| `0` | An `ok` report was saved. |
| `3` | A `needs_review` report was saved; inspect its page flags and warnings. |
| `1` | A fatal ingestion or output error prevented successful completion. |
| `2` | Command-line usage was invalid. |

## Inspect the first real paper

This stage performs **no OCR**. An image-only page can produce empty text, but
empty extraction alone does not prove that a page is scanned: it may be blank or
otherwise unsuitable for extraction. Non-empty text can still be incorrect.

Open a real paper beside its JSON and check:

1. Does `page_count` match the PDF viewer, including covers and appendices?
2. Do a few page records correspond to the same physical pages in the viewer?
3. On two-column pages, does the extracted paragraph order make sense?
4. Are equations, symbols, table cells, and figure captions recoverable enough
   for the intended task? Note concrete losses rather than assuming fidelity.
5. Do headers, footers, references, or broken words contaminate the content?
6. For each empty/error page, inspect the PDF and record the likely cause.

Synthetic fixtures check behavior reproducibly; manual inspection of actual
papers checks limitations those fixtures do not represent.

## Learner exercises

- Rename a copy of a PDF. Why should its document ID remain the same?
- Resave the PDF. Why can the ID change even when it is the same research paper?
- Explain why a blank page must remain in `pages` rather than being discarded.
- Explain why exit `3` saves a report while a fatal error uses exit `1`.
- Identify one extraction defect that could later cause an incorrect citation.

## References

- [uv project workflow](https://docs.astral.sh/uv/guides/projects/)
- [pypdf text extraction and limitations](https://pypdf.readthedocs.io/en/stable/user/extract-text.html)
