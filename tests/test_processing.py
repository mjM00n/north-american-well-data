import hashlib
import json
from pathlib import Path

import pandas as pd

from na_well_data.processing import normalize_columns, process_manifest
from na_well_data.registry import Source


def test_normalize_columns_handles_duplicates() -> None:
    result = normalize_columns(["Licence Number", "Licence-Number", "Depth (m)"])
    assert result == ["licence_number", "licence_number_2", "depth_m"]


def test_process_manifest_adds_provenance(tmp_path: Path) -> None:
    fixture = Path(__file__).parent / "fixtures" / "aer_sample.csv"
    raw_dir = tmp_path / "raw" / "retrieved_at=20260101T000000Z"
    raw_dir.mkdir(parents=True)
    raw_file = raw_dir / "sample.csv"
    raw_file.write_bytes(fixture.read_bytes())
    checksum = hashlib.sha256(raw_file.read_bytes()).hexdigest()

    manifest = {
        "raw_file": raw_file.name,
        "retrieved_at": "2026-01-01T00:00:00+00:00",
        "sha256": checksum,
    }
    manifest_path = raw_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    source = Source(
        source_id="test_source",
        name="Test Source",
        publisher="Test Publisher",
        jurisdiction="CA-AB",
        landing_page="https://example.com",
        download_url="https://example.com/data.csv",
        format="csv",
        filename="sample.csv",
        enabled=True,
        expected_update_frequency="daily",
        description="Test",
        data_terms_note="Test",
    )

    summary = process_manifest(source, manifest_path, tmp_path / "processed")
    output = pd.read_csv(summary["latest_file"], dtype={"licence_number": "string"})

    assert summary["row_count"] == 2
    assert "source_id" in output.columns
    assert "licence_number" in output.columns
    assert output.loc[0, "source_id"] == "test_source"
    assert output.loc[0, "licence_number"] == "0001234"
