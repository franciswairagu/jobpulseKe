#!/usr/bin/env python3
"""Run JobPulse scraping, data processing, analytics, and RAG indexing.

This data-only runner does not start web services or update a running backend
database. Generated datasets, analytics, and the RAG index are preserved.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Callable, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"


def _build_pipeline_command(args: argparse.Namespace) -> list[str]:
    command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "run_pipeline.py"),
        "--max-pages",
        str(args.max_pages),
        "--nlp-batch-size",
        str(args.nlp_batch_size),
    ]
    if args.no_scrape:
        command.append("--no-scrape")
    if args.scrape_only:
        command.append("--scrape-only")
    if args.dry_run:
        command.append("--dry-run")
    return command


def _build_index_command(args: argparse.Namespace) -> list[str]:
    return [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "build_rag_index.py"),
        "--embedder",
        args.embedder,
    ]


def _run(command: Sequence[str], runner: Callable = subprocess.run) -> None:
    print(f"\n$ {' '.join(command)}", flush=True)
    runner(command, cwd=PROJECT_ROOT, check=True)


def run_pipeline(args: argparse.Namespace, runner: Callable = subprocess.run) -> int:
    pipeline_command = _build_pipeline_command(args)

    if args.dry_run:
        _run(pipeline_command, runner)
        if not args.scrape_only:
            print(f"\nWould then build the RAG index with embedder: {args.embedder}")
        return 0

    if args.scrape_only:
        _run(pipeline_command, runner)
        return 0

    marker = PROCESSED_DATA_DIR / ".last_stage1_output"
    previous_marker = marker.read_bytes() if marker.exists() else None
    try:
        _run(pipeline_command, runner)
        _run(_build_index_command(args), runner)
    finally:
        if previous_marker is None:
            marker.unlink(missing_ok=True)
        else:
            marker.write_bytes(previous_marker)

    print("\nData pipeline complete.")
    print(f"  Backend source snapshot: {PROJECT_ROOT / 'data' / 'processed' / 'master_full.csv'}")
    print(f"  RAG index:               {PROJECT_ROOT / 'data' / 'rag'}")
    print("  Web services and the active backend database were not started or changed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog=(
            "Stages: scrape → TechMap/master merge → ingestion → cleaning → "
            "NLP → analytics → RAG index. Existing outputs are preserved. "
            "This mode does not start or ingest into the backend service."
        ),
    )
    parser.add_argument("--no-scrape", action="store_true", help="Reuse existing scraper and TechMap data.")
    parser.add_argument("--scrape-only", action="store_true", help="Run scrapers only; skip processing and indexing.")
    parser.add_argument("--max-pages", type=int, default=15, help="Maximum pages per scraper (default: 15).")
    parser.add_argument("--nlp-batch-size", type=int, default=1000, help="NLP batch size (default: 1000).")
    parser.add_argument(
        "--embedder",
        choices=("auto", "sentence-transformer", "tfidf"),
        default="auto",
        help="Embedding backend for the rebuilt RAG index.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show the pipeline stages without running them.")
    args = parser.parse_args(argv)

    if args.scrape_only and args.no_scrape:
        parser.error("--scrape-only cannot be combined with --no-scrape")
    if args.max_pages < 1:
        parser.error("--max-pages must be at least 1")
    if args.nlp_batch_size < 1:
        parser.error("--nlp-batch-size must be at least 1")

    try:
        return run_pipeline(args)
    except subprocess.CalledProcessError as exc:
        print(
            f"\nPipeline stopped: command exited with status {exc.returncode}: "
            f"{' '.join(exc.cmd)}",
            file=sys.stderr,
        )
        return exc.returncode
    except KeyboardInterrupt:
        print("\nPipeline interrupted. Generated outputs have been preserved.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
