"""Small command-line entry point; ingestion remains usable independently."""

import argparse
import sys
from pathlib import Path

from citeflow.chunking import ChunkingError, chunk_document, load_ingestion_report
from citeflow.ingest import IngestionError, ingest_pdf, write_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="citeflow", description="Inspect research papers with traceable source evidence."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Extract one local PDF into a JSON report.")
    ingest.add_argument("source", type=Path, help="Path to the input PDF.")
    ingest.add_argument("--output", "-o", type=Path, required=True, help="New JSON output path.")
    chunk = commands.add_parser("chunk", help="Split an ingestion report into traceable passages.")
    chunk.add_argument("source", type=Path, help="Path to an ingestion JSON report.")
    chunk.add_argument("--output", "-o", type=Path, required=True, help="New chunks JSON path.")
    chunk.add_argument("--chunk-size", type=int, default=1000, help="Maximum characters per chunk.")
    chunk.add_argument(
        "--overlap", type=int, default=150, help="Shared characters between windows."
    )
    args = parser.parse_args(argv)

    try:
        if args.command == "ingest":
            report = ingest_pdf(args.source)
        else:
            report = chunk_document(
                load_ingestion_report(args.source),
                chunk_size=args.chunk_size,
                overlap=args.overlap,
            )
        write_report(report, args.output)
    except (IngestionError, ChunkingError) as exc:
        print(f"{args.command.capitalize()} failed: {exc}", file=sys.stderr)
        return 1
    except FileExistsError:
        print(
            f"Output already exists: {args.output}. Choose a new path to preserve it.",
            file=sys.stderr,
        )
        return 1
    except OSError as exc:
        print(f"Could not write the report: {exc}", file=sys.stderr)
        return 1

    if args.command == "ingest":
        print(
            f"Pages: {report['page_count']} | with text: {report['pages_with_text']} | "
            f"empty: {report['empty_pages']} | errors: {report['failed_pages']}"
        )
    else:
        print(
            f"Chunks: {report['chunk_count']} | pages used: {report['pages_chunked']} | "
            f"pages skipped: {len(report['skipped_pages'])}"
        )
    print(f"Document ID: {report['document_id']}")
    print(f"Status: {report['status']}")
    print(f"Report: {args.output}")
    for warning in report["warnings"]:
        print(f"Review: {warning}", file=sys.stderr)
    return 3 if report["status"] == "needs_review" else 0
