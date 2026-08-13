from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Source:
    source_id: str
    name: str
    publisher: str
    jurisdiction: str
    landing_page: str
    download_url: str
    format: str
    filename: str
    enabled: bool
    expected_update_frequency: str
    description: str
    data_terms_note: str
    download_method: str = "direct_csv"
    query_fields: dict[str, str] = field(default_factory=dict)


_REQUIRED_FIELDS = {
    "source_id",
    "name",
    "publisher",
    "jurisdiction",
    "landing_page",
    "download_url",
    "format",
    "filename",
}
_SUPPORTED_DOWNLOAD_METHODS = {"direct_csv", "tableau_csv_query"}
_SUPPORTED_QUERY_TYPES = {
    "well_identifier",
    "historical_well_identifier",
    "licence_number",
}


def _validate_source(item: dict[str, Any], index: int) -> None:
    missing = sorted(_REQUIRED_FIELDS - item.keys())
    if missing:
        raise ValueError(f"Source #{index} is missing fields: {', '.join(missing)}")

    source_id = str(item["source_id"])
    if not source_id.replace("_", "").isalnum() or source_id.lower() != source_id:
        raise ValueError(
            f"Invalid source_id '{source_id}'. Use lowercase letters, "
            "numbers, and underscores."
        )

    if item["format"] not in {"csv"}:
        raise ValueError(
            f"Unsupported format '{item['format']}' for {source_id}. "
            "This milestone supports CSV only."
        )

    download_method = str(item.get("download_method", "direct_csv"))
    if download_method not in _SUPPORTED_DOWNLOAD_METHODS:
        supported = ", ".join(sorted(_SUPPORTED_DOWNLOAD_METHODS))
        raise ValueError(
            f"Unsupported download_method '{download_method}' for {source_id}. "
            f"Supported methods: {supported}."
        )

    query_fields = item.get("query_fields", {})
    if download_method == "tableau_csv_query":
        if not isinstance(query_fields, dict) or not query_fields:
            raise ValueError(
                f"{source_id} must define query_fields for tableau_csv_query."
            )
        unknown = sorted(set(query_fields) - _SUPPORTED_QUERY_TYPES)
        if unknown:
            raise ValueError(
                f"{source_id} has unsupported query types: {', '.join(unknown)}"
            )


def load_sources(registry_path: Path) -> dict[str, Source]:
    """Load and validate the YAML source registry."""
    payload = yaml.safe_load(registry_path.read_text(encoding="utf-8")) or {}
    items = payload.get("sources", [])
    if not isinstance(items, list):
        raise ValueError("config/sources.yaml must contain a top-level 'sources' list.")

    sources: dict[str, Source] = {}
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Source #{index} must be a mapping.")
        _validate_source(item, index)

        raw_query_fields = item.get("query_fields", {})
        source = Source(
            source_id=str(item["source_id"]),
            name=str(item["name"]),
            publisher=str(item["publisher"]),
            jurisdiction=str(item["jurisdiction"]),
            landing_page=str(item["landing_page"]),
            download_url=str(item["download_url"]),
            format=str(item["format"]),
            filename=str(item["filename"]),
            enabled=bool(item.get("enabled", True)),
            expected_update_frequency=str(
                item.get("expected_update_frequency", "unknown")
            ),
            description=str(item.get("description", "")),
            data_terms_note=str(item.get("data_terms_note", "")),
            download_method=str(item.get("download_method", "direct_csv")),
            query_fields={
                str(key): str(value) for key, value in raw_query_fields.items()
            },
        )

        if source.source_id in sources:
            raise ValueError(f"Duplicate source_id: {source.source_id}")
        sources[source.source_id] = source

    return sources
