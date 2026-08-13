from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
import pandas as pd

from na_well_data.processing import read_csv_safely
from na_well_data.registry import Source


class TableauQueryError(RuntimeError):
    """Raised when a Tableau CSV lookup cannot be completed safely."""


@dataclass(frozen=True)
class TableauQuery:
    lookup_type: str
    lookup_value: str


def load_queries_csv(path: Path) -> list[TableauQuery]:
    """Read lookup_type and lookup_value pairs from a small request CSV."""
    try:
        frame = pd.read_csv(
            path,
            dtype="string",
            keep_default_na=False,
            encoding="utf-8-sig",
        )
    except (OSError, pd.errors.ParserError) as exc:
        raise TableauQueryError(f"Could not read query file {path}: {exc}") from exc

    required = {"lookup_type", "lookup_value"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise TableauQueryError(
            f"Query file {path} is missing columns: {', '.join(missing)}"
        )

    queries: list[TableauQuery] = []
    for row_number, row in frame.iterrows():
        lookup_type = str(row["lookup_type"]).strip()
        lookup_value = str(row["lookup_value"]).strip()
        if not lookup_type and not lookup_value:
            continue
        if not lookup_type or not lookup_value:
            raise TableauQueryError(
                f"Query file {path} row {row_number + 2} must include both values."
            )
        if lookup_value.startswith("REPLACE_WITH_"):
            raise TableauQueryError(
                f"Edit the example query file before running it; row {row_number + 2} "
                "still contains a placeholder."
            )
        queries.append(TableauQuery(lookup_type, lookup_value))

    if not queries:
        raise TableauQueryError(f"Query file {path} contains no requests.")
    return queries


def deduplicate_queries(queries: list[TableauQuery]) -> list[TableauQuery]:
    """Remove duplicate lookups while preserving their original order."""
    seen: set[tuple[str, str]] = set()
    output: list[TableauQuery] = []
    for query in queries:
        key = (query.lookup_type, query.lookup_value)
        if key not in seen:
            seen.add(key)
            output.append(query)
    return output


def build_tableau_csv_url(source: Source, query: TableauQuery) -> str:
    """Build a documented Tableau CSV export URL with one view filter."""
    if source.download_method != "tableau_csv_query":
        raise TableauQueryError(
            f"{source.source_id} is not configured as a Tableau query source."
        )
    if query.lookup_type not in source.query_fields:
        allowed = ", ".join(sorted(source.query_fields))
        raise TableauQueryError(
            f"Unsupported lookup_type '{query.lookup_type}'. Allowed: {allowed}."
        )
    if not query.lookup_value.strip():
        raise TableauQueryError("lookup_value cannot be blank.")

    parts = urlsplit(source.download_url)
    parameters = parse_qsl(parts.query, keep_blank_values=True)
    parameters.extend(
        [
            (":showVizHome", "no"),
            (":refresh", "yes"),
            (source.query_fields[query.lookup_type], query.lookup_value.strip()),
        ]
    )
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(parameters), parts.fragment)
    )


def _looks_like_html(path: Path) -> bool:
    with path.open("rb") as stream:
        beginning = stream.read(512).lstrip().lower()
    return beginning.startswith(b"<!doctype html") or beginning.startswith(b"<html")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_stem(value: str, maximum_length: int = 64) -> str:
    stem = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").lower()
    return (stem or "lookup")[:maximum_length]


def _query_value_found(frame: pd.DataFrame, lookup_value: str) -> bool:
    """Use a loose check to flag exports that appear unrelated to the request."""
    if frame.empty:
        return False
    target = re.sub(r"[^a-z0-9]", "", lookup_value.lower())
    if not target:
        return False
    for column in frame.columns:
        for value in frame[column].astype("string"):
            candidate = re.sub(r"[^a-z0-9]", "", str(value).lower())
            if candidate and (target in candidate or candidate in target):
                return True
    return False


def download_tableau_queries(
    source: Source,
    raw_root: Path,
    queries: list[TableauQuery],
    *,
    user_agent: str | None = None,
    timeout_seconds: float = 180.0,
    delay_seconds: float = 2.0,
    max_requests: int = 25,
) -> dict[str, Any]:
    """Download targeted Tableau CSV exports and combine them into one snapshot."""
    if source.download_method != "tableau_csv_query":
        raise TableauQueryError(
            f"{source.source_id} does not use the tableau_csv_query method."
        )
    if delay_seconds < 0:
        raise TableauQueryError("delay_seconds cannot be negative.")
    if max_requests < 1:
        raise TableauQueryError("max_requests must be at least 1.")

    unique_queries = deduplicate_queries(queries)
    if not unique_queries:
        raise TableauQueryError("At least one query is required.")
    if len(unique_queries) > max_requests:
        raise TableauQueryError(
            f"Refusing {len(unique_queries)} requests because max_requests is "
            f"{max_requests}. Split the batch or explicitly raise the limit."
        )

    retrieved_at = datetime.now(UTC)
    run_id = retrieved_at.strftime("%Y%m%dT%H%M%S%fZ")
    destination = raw_root / source.source_id / f"retrieved_at={run_id}"
    responses_dir = destination / "responses"
    responses_dir.mkdir(parents=True, exist_ok=False)

    headers = {
        "User-Agent": user_agent
        or os.getenv(
            "WELL_DATA_USER_AGENT",
            "north-american-well-data/0.2 educational-research",
        ),
        "Accept": "text/csv,application/csv,text/plain,*/*",
    }

    combined_frames: list[pd.DataFrame] = []
    response_records: list[dict[str, Any]] = []

    try:
        with httpx.Client(
            headers=headers,
            follow_redirects=True,
            timeout=httpx.Timeout(timeout_seconds, connect=30.0),
        ) as client:
            for index, query in enumerate(unique_queries, start=1):
                if index > 1 and delay_seconds:
                    time.sleep(delay_seconds)

                request_url = build_tableau_csv_url(source, query)
                response = client.get(request_url)
                response.raise_for_status()

                response_path = responses_dir / (
                    f"{index:04d}_{query.lookup_type}_"
                    f"{_safe_stem(query.lookup_value)}.csv"
                )
                response_path.write_bytes(response.content)

                if response_path.stat().st_size == 0:
                    raise TableauQueryError(
                        f"Tableau returned an empty file for {query.lookup_value}."
                    )
                if _looks_like_html(response_path):
                    raise TableauQueryError(
                        "Tableau returned HTML instead of CSV. The workbook, export "
                        "permissions, or view URL may have changed."
                    )

                frame = read_csv_safely(response_path)
                match_found = _query_value_found(frame, query.lookup_value)
                frame.insert(0, "requested_lookup_type", query.lookup_type)
                frame.insert(1, "requested_lookup_value", query.lookup_value)
                frame.insert(
                    2,
                    "tableau_filter_name",
                    source.query_fields[query.lookup_type],
                )
                combined_frames.append(frame)

                response_records.append(
                    {
                        "lookup_type": query.lookup_type,
                        "lookup_value": query.lookup_value,
                        "tableau_filter_name": source.query_fields[
                            query.lookup_type
                        ],
                        "request_url": request_url,
                        "final_url": str(response.url),
                        "response_file": str(response_path.relative_to(destination)),
                        "byte_count": response_path.stat().st_size,
                        "row_count": int(len(frame)),
                        "column_count": int(len(frame.columns)),
                        "query_value_found_in_export": match_found,
                        "http_headers": {
                            key.lower(): response.headers.get(key)
                            for key in (
                                "Content-Type",
                                "Content-Length",
                                "ETag",
                                "Last-Modified",
                            )
                        },
                    }
                )

        combined = pd.concat(combined_frames, ignore_index=True, sort=False)
        combined_path = destination / source.filename
        combined.to_csv(combined_path, index=False)
        checksum = _sha256(combined_path)

        manifest = {
            "schema_version": 1,
            "source": asdict(source),
            "retrieved_at": retrieved_at.isoformat(),
            "request_url": source.download_url,
            "final_url": None,
            "raw_file": combined_path.name,
            "byte_count": combined_path.stat().st_size,
            "sha256": checksum,
            "query_count": len(unique_queries),
            "row_count": int(len(combined)),
            "responses": response_records,
            "notes": [
                "The AER Tableau report is a targeted single/multiple-well service, "
                "not the paid bulk All-Alberta General Well Data file.",
                "A Tableau dashboard CSV export may represent one worksheet rather "
                "than every worksheet in the dashboard.",
            ],
        }
        (destination / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
        )
        return manifest
    except Exception as exc:
        shutil.rmtree(destination, ignore_errors=True)
        if isinstance(exc, TableauQueryError):
            raise
        raise TableauQueryError(
            f"Failed to query {source.source_id}: {exc}"
        ) from exc
