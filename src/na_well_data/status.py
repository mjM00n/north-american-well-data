from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from na_well_data.registry import Source


def _latest_json(paths: list[Path]) -> dict[str, Any] | None:
    if not paths:
        return None
    return json.loads(sorted(paths)[-1].read_text(encoding="utf-8"))


def source_status(
    source: Source,
    raw_root: Path,
    processed_root: Path,
) -> dict[str, Any]:
    raw_manifests = list(
        (raw_root / source.source_id).glob("retrieved_at=*/manifest.json")
    )
    latest_raw = _latest_json(raw_manifests)

    summary_path = processed_root / source.source_id / "latest.summary.json"
    latest_processed = (
        json.loads(summary_path.read_text(encoding="utf-8"))
        if summary_path.exists()
        else None
    )

    return {
        "source_id": source.source_id,
        "enabled": source.enabled,
        "raw_snapshots": len(raw_manifests),
        "latest_retrieved_at": (
            latest_raw.get("retrieved_at") if latest_raw else None
        ),
        "latest_processed_at": (
            latest_processed.get("processed_at") if latest_processed else None
        ),
        "processed_rows": (
            latest_processed.get("row_count") if latest_processed else None
        ),
    }
