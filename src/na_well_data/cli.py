from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from pathlib import Path

from na_well_data.alberta import AlbertaCurationError, curate_alberta
from na_well_data.downloader import DownloadError, download_source
from na_well_data.processing import ProcessingError, process_latest
from na_well_data.registry import Source, load_sources
from na_well_data.settings import ProjectPaths, find_project_root
from na_well_data.status import source_status
from na_well_data.tableau import (
    TableauQuery,
    TableauQueryError,
    download_tableau_queries,
    load_queries_csv,
)


def _selected_sources(
    sources: dict[str, Source], selection: str
) -> Iterable[Source]:
    if selection == "all":
        return [source for source in sources.values() if source.enabled]
    if selection not in sources:
        choices = ", ".join(sorted(sources))
        raise ValueError(f"Unknown source '{selection}'. Available: {choices}")
    return [sources[selection]]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="well-data",
        description="Collect and minimally clean public well datasets.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("sources", help="List configured sources.")

    download = subparsers.add_parser("download", help="Download raw source data.")
    download.add_argument("source", help="A source_id or 'all'.")

    process = subparsers.add_parser("process", help="Process the latest raw data.")
    process.add_argument("source", help="A source_id or 'all'.")

    general = subparsers.add_parser(
        "aer-general-well",
        help="Run targeted AER General Well Data Tableau lookups.",
    )
    general.add_argument(
        "--well-identifier",
        action="append",
        default=[],
        help="A current AER well identifier/UWI. Repeat for multiple values.",
    )
    general.add_argument(
        "--historical-well-identifier",
        action="append",
        default=[],
        help="A historical AER well identifier. Repeat for multiple values.",
    )
    general.add_argument(
        "--licence-number",
        action="append",
        default=[],
        help="An AER well licence number. Repeat for multiple values.",
    )
    general.add_argument(
        "--input",
        type=Path,
        help="CSV containing lookup_type and lookup_value columns.",
    )
    general.add_argument(
        "--delay-seconds",
        type=float,
        default=2.0,
        help="Pause between requests. Default: 2 seconds.",
    )
    general.add_argument(
        "--max-requests",
        type=int,
        default=25,
        help="Safety cap for one run. Default: 25 requests.",
    )

    subparsers.add_parser(
        "curate-alberta",
        help="Build joined Alberta well and integrity-event research tables.",
    )

    subparsers.add_parser("status", help="Show local raw and processed data status.")
    return parser


def _print_sources(sources: dict[str, Source]) -> None:
    for source in sources.values():
        state = "enabled" if source.enabled else "on-demand"
        print(
            f"{source.source_id:32} {source.jurisdiction:6} {state:9} "
            f"{source.download_method:18} {source.name}"
        )


def _run_download(selected: Iterable[Source], paths: ProjectPaths) -> int:
    failures = 0
    for source in selected:
        print(f"Downloading {source.source_id}...")
        try:
            manifest = download_source(source, paths.raw)
            print(
                f"  saved {manifest['byte_count']:,} bytes; "
                f"sha256={manifest['sha256'][:12]}..."
            )
        except DownloadError as exc:
            failures += 1
            print(f"  ERROR: {exc}", file=sys.stderr)
    return 1 if failures else 0


def _run_process(selected: Iterable[Source], paths: ProjectPaths) -> int:
    failures = 0
    for source in selected:
        print(f"Processing {source.source_id}...")
        try:
            summary = process_latest(source, paths.raw, paths.processed)
            print(
                f"  wrote {summary['row_count']:,} rows and "
                f"{summary['column_count']} columns"
            )
        except ProcessingError as exc:
            failures += 1
            print(f"  ERROR: {exc}", file=sys.stderr)
    return 1 if failures else 0


def _queries_from_args(args: argparse.Namespace) -> list[TableauQuery]:
    queries: list[TableauQuery] = []
    queries.extend(
        TableauQuery("well_identifier", value)
        for value in args.well_identifier
    )
    queries.extend(
        TableauQuery("historical_well_identifier", value)
        for value in args.historical_well_identifier
    )
    queries.extend(
        TableauQuery("licence_number", value) for value in args.licence_number
    )
    if args.input:
        queries.extend(load_queries_csv(args.input))
    if not queries:
        raise TableauQueryError(
            "Provide --well-identifier, --historical-well-identifier, "
            "--licence-number, or --input."
        )
    return queries


def _run_aer_general_well(
    args: argparse.Namespace,
    sources: dict[str, Source],
    paths: ProjectPaths,
) -> int:
    source_id = "aer_general_well_data"
    if source_id not in sources:
        raise TableauQueryError(
            f"The source registry does not contain {source_id}."
        )

    queries = _queries_from_args(args)
    print(f"Querying {len(queries)} AER General Well Data lookup(s)...")
    manifest = download_tableau_queries(
        sources[source_id],
        paths.raw,
        queries,
        delay_seconds=args.delay_seconds,
        max_requests=args.max_requests,
    )
    unmatched = sum(
        not response["query_value_found_in_export"]
        for response in manifest["responses"]
    )
    print(
        f"  wrote {manifest['row_count']:,} raw rows from "
        f"{manifest['query_count']} unique lookup(s); "
        f"sha256={manifest['sha256'][:12]}..."
    )
    if unmatched:
        print(
            f"  WARNING: {unmatched} export(s) did not visibly contain the requested "
            "identifier. Inspect the response CSVs and manifest.",
            file=sys.stderr,
        )
    print("  Next: well-data process aer_general_well_data")
    return 0


def _print_status(sources: dict[str, Source], paths: ProjectPaths) -> None:
    header = (
        f"{'source_id':32} {'raw':>5} {'rows':>12} "
        f"{'latest retrieval':26} {'latest processing':26}"
    )
    print(header)
    print("-" * len(header))
    for source in sources.values():
        item = source_status(source, paths.raw, paths.processed)
        rows = item["processed_rows"]
        rows_text = f"{rows:,}" if isinstance(rows, int) else "-"
        print(
            f"{source.source_id:32} "
            f"{item['raw_snapshots']:>5} "
            f"{rows_text:>12} "
            f"{(item['latest_retrieved_at'] or '-'):26.26} "
            f"{(item['latest_processed_at'] or '-'):26.26}"
        )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = find_project_root()
    paths = ProjectPaths.from_root(root)
    paths.raw.mkdir(parents=True, exist_ok=True)
    paths.processed.mkdir(parents=True, exist_ok=True)
    paths.curated.mkdir(parents=True, exist_ok=True)
    sources = load_sources(paths.registry)

    try:
        if args.command == "sources":
            _print_sources(sources)
            return 0
        if args.command == "download":
            return _run_download(_selected_sources(sources, args.source), paths)
        if args.command == "process":
            return _run_process(_selected_sources(sources, args.source), paths)
        if args.command == "aer-general-well":
            return _run_aer_general_well(args, sources, paths)
        if args.command == "curate-alberta":
            result = curate_alberta(paths.processed, paths.curated)
            print(
                f"Curated Alberta data: {result['wells_rows']:,} wells, "
                f"{result['casing_event_rows']:,} casing events, "
                f"{result['vent_event_rows']:,} vent/gas-migration events."
            )
            print(f"  output: {result['output_directory']}")
            quality = result["join_quality"]
            print(
                "  unmatched event rows: "
                f"casing={quality['casing_failures']['rows_not_matching_inventory']:,}, "
                f"vent/gas migration="
                f"{quality['vent_flow_gas_migration']['rows_not_matching_inventory']:,}"
            )
            return 0
        if args.command == "status":
            _print_status(sources, paths)
            return 0
    except (ValueError, TableauQueryError, AlbertaCurationError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
