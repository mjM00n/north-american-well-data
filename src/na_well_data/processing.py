from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from na_well_data.registry import Source


class ProcessingError(RuntimeError):
    """Raised when raw data cannot be converted to the first cleaned layer."""


def normalize_column_name(value: object) -> str:
    """Convert a source column name to lowercase snake_case."""
    text = str(value).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text or "unnamed_column"


def normalize_columns(columns: list[object]) -> list[str]:
    """Normalize names and make duplicates deterministic."""
    seen: dict[str, int] = {}
    output: list[str] = []

    for column in columns:
        base = normalize_column_name(column)
        seen[base] = seen.get(base, 0) + 1
        suffix = seen[base]
        output.append(base if suffix == 1 else f"{base}_{suffix}")

    return output


def read_csv_safely(path: Path) -> pd.DataFrame:
    """Read a regulator CSV while handling common encodings."""
    errors: list[str] = []
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return pd.read_csv(
                path,
                encoding=encoding,
                dtype="string",
                keep_default_na=False,
                low_memory=False,
            )
        except UnicodeDecodeError as exc:
            errors.append(f"{encoding}: {exc}")
        except pd.errors.ParserError as exc:
            errors.append(f"{encoding}: {exc}")
            break

    raise ProcessingError(
        f"Could not parse CSV {path}. Attempts: {' | '.join(errors)}"
    )


def find_latest_manifest(raw_root: Path, source_id: str) -> Path:
    manifests = sorted((raw_root / source_id).glob("retrieved_at=*/manifest.json"))
    if not manifests:
        raise ProcessingError(
            f"No raw download found for {source_id}. "
            f"Run 'well-data download {source_id}'."
        )
    return manifests[-1]


def process_manifest(
    source: Source,
    manifest_path: Path,
    processed_root: Path,
) -> dict[str, Any]:
    """Create a minimally cleaned, provenance-aware CSV from one raw snapshot."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw_path = manifest_path.parent / manifest["raw_file"]
    if not raw_path.exists():
        raise ProcessingError(f"Raw file listed in manifest does not exist: {raw_path}")

    frame = read_csv_safely(raw_path)
    original_columns = [str(column) for column in frame.columns]
    frame.columns = normalize_columns(list(frame.columns))

    # Keep source values intact. This first cleaning layer only standardizes headers
    # and attaches provenance fields.
    frame.insert(0, "source_id", source.source_id)
    frame.insert(1, "source_jurisdiction", source.jurisdiction)
    frame.insert(2, "source_retrieved_at", manifest["retrieved_at"])
    frame.insert(3, "source_raw_sha256", manifest["sha256"])

    run_id = datetime.fromisoformat(manifest["retrieved_at"]).astimezone(UTC).strftime(
        "%Y%m%dT%H%M%SZ"
    )
    destination = processed_root / source.source_id
    destination.mkdir(parents=True, exist_ok=True)

    versioned_path = destination / f"processed_at={run_id}.csv"
    latest_path = destination / "latest.csv"
    summary_path = destination / "latest.summary.json"

    frame.to_csv(versioned_path, index=False)
    frame.to_csv(latest_path, index=False)

    summary = {
        "schema_version": 1,
        "source_id": source.source_id,
        "raw_manifest": str(manifest_path),
        "raw_sha256": manifest["sha256"],
        "processed_at": datetime.now(UTC).isoformat(),
        "row_count": int(len(frame)),
        "column_count": int(len(frame.columns)),
        "original_columns": original_columns,
        "processed_columns": list(frame.columns),
        "versioned_file": str(versioned_path),
        "latest_file": str(latest_path),
    }
    summary_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8"
    )
    return summary


def process_latest(
    source: Source,
    raw_root: Path,
    processed_root: Path,
) -> dict[str, Any]:
    manifest_path = find_latest_manifest(raw_root, source.source_id)
    return process_manifest(source, manifest_path, processed_root)
