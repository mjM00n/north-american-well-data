from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from na_well_data.registry import Source


class DownloadError(RuntimeError):
    """Raised when a source cannot be downloaded safely."""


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


def download_source(
    source: Source,
    raw_root: Path,
    *,
    user_agent: str | None = None,
    timeout_seconds: float = 180.0,
) -> dict[str, Any]:
    """Download one direct source into an immutable, timestamped raw directory."""
    if source.download_method != "direct_csv":
        raise DownloadError(
            f"{source.source_id} requires targeted Tableau queries. "
            "Use 'well-data aer-general-well --help'."
        )

    retrieved_at = datetime.now(UTC)
    run_id = retrieved_at.strftime("%Y%m%dT%H%M%S%fZ")
    destination = raw_root / source.source_id / f"retrieved_at={run_id}"
    destination.mkdir(parents=True, exist_ok=False)

    temporary_path = destination / f".{source.filename}.part"
    final_path = destination / source.filename

    headers = {
        "User-Agent": user_agent
        or os.getenv(
            "WELL_DATA_USER_AGENT",
            "north-american-well-data/0.1 educational-research",
        ),
        "Accept": "text/csv,application/csv,text/plain,*/*",
    }

    try:
        with httpx.stream(
            "GET",
            source.download_url,
            headers=headers,
            follow_redirects=True,
            timeout=httpx.Timeout(timeout_seconds, connect=30.0),
        ) as response:
            response.raise_for_status()

            with temporary_path.open("wb") as output:
                for chunk in response.iter_bytes():
                    if chunk:
                        output.write(chunk)

            response_headers = {
                key.lower(): response.headers.get(key)
                for key in (
                    "Content-Type",
                    "Content-Length",
                    "ETag",
                    "Last-Modified",
                )
            }
            final_url = str(response.url)
    except Exception as exc:
        temporary_path.unlink(missing_ok=True)
        try:
            destination.rmdir()
        except OSError:
            pass
        raise DownloadError(f"Failed to download {source.source_id}: {exc}") from exc

    if temporary_path.stat().st_size == 0:
        raise DownloadError(f"Downloaded file is empty for {source.source_id}.")

    if _looks_like_html(temporary_path):
        raise DownloadError(
            f"{source.source_id} returned HTML instead of CSV. The source page or "
            "download endpoint may have changed."
        )

    temporary_path.replace(final_path)
    checksum = _sha256(final_path)

    manifest = {
        "schema_version": 1,
        "source": asdict(source),
        "retrieved_at": retrieved_at.isoformat(),
        "request_url": source.download_url,
        "final_url": final_url,
        "raw_file": final_path.name,
        "byte_count": final_path.stat().st_size,
        "sha256": checksum,
        "http_headers": response_headers,
    }

    manifest_path = destination / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    return manifest
