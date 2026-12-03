"""Small command-line entry point; ingestion remains usable independently."""

import argparse
import sys
from pathlib import Path

from citeflow.ingest import IngestionError, ingest_pdf, write_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="citeflow", description="Inspect research papers with traceable source evidence."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="Extract one local PDF into a JSON report.")
    ingest.add_argument("source", type=Path, help="Path to the input PDF.")
    ingest.add_argument("--output", "-o", type=Path, required=True, help="New JSON output path.")
    args = parser.parse_args(argv)

    try:
        report = ingest_pdf(args.source)
        write_report(report, args.output)
    except IngestionError as exc:
        print(f"Ingestion failed: {exc}", file=sys.stderr)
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

    print(
        f"Pages: {report['page_count']} | with text: {report['pages_with_text']} | "
        f"empty: {report['empty_pages']} | errors: {report['failed_pages']}"
    )
    print(f"Document ID: {report['document_id']}")
    print(f"Status: {report['status']}")
    print(f"Report: {args.output}")
    for warning in report["warnings"]:
        print(f"Review: {warning}", file=sys.stderr)
    return 3 if report["status"] == "needs_review" else 0
