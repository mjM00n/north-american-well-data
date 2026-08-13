from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd


class AlbertaCurationError(RuntimeError):
    """Raised when the Alberta curated layer cannot be built."""


PROVENANCE_COLUMNS = [
    "source_id",
    "source_jurisdiction",
    "source_retrieved_at",
    "source_raw_sha256",
]


# -----------------------------------------------------------------------------
# AER licence parsing
# -----------------------------------------------------------------------------

def parse_aer_licence(value: object) -> dict[str, str | None] | None:
    """
    Parse an AER well licence into canonical component fields.

    Handles:
    - Standard inventory licences:
        W 0319903
        WX0000170
        W50000169
        W 0089585C
        WJ00057280

    - Report licences without the leading W:
        0005406
        B0000261
        A0000086
        0062205B
        0048293H

    - Older abbreviated numeric representations:
        W,939
    """

    if value is None or pd.isna(value):
        return None

    raw = str(value).strip().upper()

    if not raw:
        return None

    # ---------------------------------------------------------
    # 1. Full AER inventory representation
    #
    # W + prefix position + 7-digit sequence + optional suffix
    #
    # Examples:
    # W 0319903
    # WX0000170
    # W50000169
    # W 0089585C
    # WJ00057280
    # ---------------------------------------------------------
    match = re.fullmatch(
        r"W(?P<prefix>.)(?P<sequence>\d{7})(?P<suffix>.)?",
        raw,
    )

    if match:
        prefix = match.group("prefix")
        sequence = match.group("sequence")
        suffix = match.group("suffix")

        # A literal blank prefix position means no prefix.
        prefix = None if prefix.isspace() else prefix

        if suffix is not None:
            suffix = None if suffix.isspace() else suffix

        return {
            "raw": raw,
            "licence_type": "W",
            "prefix": prefix,
            "sequence": sequence,
            "suffix": suffix,
            "licence_key": _build_licence_key(
                prefix,
                sequence,
                suffix,
            ),
            "licence_id": _build_licence_id(
                prefix,
                sequence,
                suffix,
            ),
        }

    # ---------------------------------------------------------
    # 2. Historical PREFIX licence without leading W
    #
    # Examples:
    # B0000261
    # A0000086
    # X0000170
    # ---------------------------------------------------------
    match = re.fullmatch(
        r"(?P<prefix>[A-Z])(?P<sequence>\d{7})",
        raw,
    )

    if match:
        prefix = match.group("prefix")
        sequence = match.group("sequence")

        return {
            "raw": raw,
            "licence_type": "W",
            "prefix": prefix,
            "sequence": sequence,
            "suffix": None,
            "licence_key": _build_licence_key(
                prefix,
                sequence,
                None,
            ),
            "licence_id": _build_licence_id(
                prefix,
                sequence,
                None,
            ),
        }

    # ---------------------------------------------------------
    # 3. Historical SUFFIX licence without leading W
    #
    # Examples:
    # 0062205B
    # 0055993F
    # 0048293H
    # ---------------------------------------------------------
    match = re.fullmatch(
        r"(?P<sequence>\d{7})(?P<suffix>[A-Z])",
        raw,
    )

    if match:
        sequence = match.group("sequence")
        suffix = match.group("suffix")

        return {
            "raw": raw,
            "licence_type": "W",
            "prefix": None,
            "sequence": sequence,
            "suffix": suffix,
            "licence_key": _build_licence_key(
                None,
                sequence,
                suffix,
            ),
            "licence_id": _build_licence_id(
                None,
                sequence,
                suffix,
            ),
        }

    # ---------------------------------------------------------
    # 4. Plain seven-digit licence sequence
    #
    # Examples:
    # 0005406
    # W0005406
    # ---------------------------------------------------------
    match = re.fullmatch(
        r"W?(?P<sequence>\d{7})",
        raw,
    )

    if match:
        sequence = match.group("sequence")

        return {
            "raw": raw,
            "licence_type": "W",
            "prefix": None,
            "sequence": sequence,
            "suffix": None,
            "licence_key": _build_licence_key(
                None,
                sequence,
                None,
            ),
            "licence_id": _build_licence_id(
                None,
                sequence,
                None,
            ),
        }

    # ---------------------------------------------------------
    # 5. Abbreviated numeric representation
    #
    # Example:
    # W,939 -> 0000939
    # ---------------------------------------------------------
    loose = re.sub(
        r"^W\s*[,\-:]?\s*",
        "",
        raw,
    )
    loose = re.sub(r"\s+", "", loose)

    if loose.isdigit() and len(loose) <= 7:
        sequence = loose.zfill(7)

        return {
            "raw": raw,
            "licence_type": "W",
            "prefix": None,
            "sequence": sequence,
            "suffix": None,
            "licence_key": _build_licence_key(
                None,
                sequence,
                None,
            ),
            "licence_id": _build_licence_id(
                None,
                sequence,
                None,
            ),
        }

    return None


def _build_licence_key(
    prefix: str | None,
    sequence: str,
    suffix: str | None,
) -> str:
    """Build an unambiguous internal key for an AER well licence."""
    return f"{prefix or ''}|{sequence}|{suffix or ''}"


def _build_licence_id(
    prefix: str | None,
    sequence: str,
    suffix: str | None,
) -> str:
    """Build a readable canonical AER licence identifier."""
    prefix_position = prefix if prefix is not None else " "
    return f"W{prefix_position}{sequence}{suffix or ''}"


def normalize_aer_licence_number(value: object) -> str | None:
    """Return only the seven-digit AER licence sequence.

    This function is retained for backward compatibility with the v0.3 tests
    and notebooks. New joins should use ``licence_key`` produced by
    :func:`parse_aer_licence`, because prefix/suffix characters can distinguish
    different historical licences that share a seven-digit sequence.
    """
    parsed = parse_aer_licence(value)
    if parsed is None:
        return None
    return parsed["sequence"]


# -----------------------------------------------------------------------------
# Generic cleaning helpers
# -----------------------------------------------------------------------------

def _strip_number_prefix(name: str) -> str:
    """Convert AER numbered headers such as 01_licence_number to licence_number."""
    return re.sub(r"^\d+_", "", name)


def _read_processed(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise AlbertaCurationError(
            f"Required processed file not found: {path}. Run 'well-data process all'."
        )
    return pd.read_csv(path, dtype="string", keep_default_na=False, low_memory=False)


def _prepare_source(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame.columns = [
        column if column in PROVENANCE_COLUMNS else _strip_number_prefix(column)
        for column in frame.columns
    ]
    return frame


def _blank_to_na(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip().replace("", pd.NA)


def _parse_date(series: pd.Series, formats: tuple[str, ...]) -> pd.Series:
    """Parse a source date using known formats, leaving unparseable values as NaT."""
    source = _blank_to_na(series)
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    for date_format in formats:
        remaining = parsed.isna() & source.notna()
        if not remaining.any():
            break
        parsed.loc[remaining] = pd.to_datetime(
            source.loc[remaining], format=date_format, errors="coerce"
        )

    return parsed


def _to_float(series: pd.Series) -> pd.Series:
    return pd.to_numeric(_blank_to_na(series), errors="coerce").astype("Float64")


def _canonicalize_licence(frame: pd.DataFrame) -> pd.DataFrame:
    """Add parsed AER licence fields to a source dataframe.

    ``licence_key`` is the canonical join key for Alberta.

    ``licence_number`` is retained as a backwards-compatible alias for the
    seven-digit ``licence_sequence``. Do not use ``licence_number`` alone for
    joins involving historical licences because it omits prefix/suffix fields.
    """
    if "licence_number" not in frame.columns:
        raise AlbertaCurationError("Expected a licence_number column after cleaning.")

    frame = frame.copy()
    frame = frame.rename(columns={"licence_number": "licence_number_raw"})

    parsed = frame["licence_number_raw"].map(parse_aer_licence)

    def component(name: str) -> pd.Series:
        return parsed.map(
            lambda item: item[name] if item is not None else None
        ).astype("string")

    insert_at = len(PROVENANCE_COLUMNS)

    frame.insert(insert_at, "licence_key", component("licence_key"))
    frame.insert(insert_at + 1, "licence_id", component("licence_id"))
    frame.insert(insert_at + 2, "licence_type", component("licence_type"))
    frame.insert(insert_at + 3, "licence_prefix", component("prefix"))
    frame.insert(insert_at + 4, "licence_sequence", component("sequence"))
    frame.insert(insert_at + 5, "licence_suffix", component("suffix"))

    # Backwards-compatible alias from v0.3. The sequence is NOT the canonical
    # join key when a historical prefix or suffix is present.
    frame.insert(insert_at + 6, "licence_number", frame["licence_sequence"].copy())

    return frame


# -----------------------------------------------------------------------------
# Source-specific curation
# -----------------------------------------------------------------------------

def curate_well_inventory(frame: pd.DataFrame) -> pd.DataFrame:
    """Create a typed Alberta well-licence inventory."""
    frame = _canonicalize_licence(_prepare_source(frame))

    frame = frame.rename(columns={"company_name": "licensee_name"})
    frame["latitude"] = _to_float(frame["latitude"])
    frame["longitude"] = _to_float(frame["longitude"])
    frame["licence_status_date"] = _parse_date(
        frame["licence_status_date"], ("%d %b %Y", "%b %d, %Y")
    )
    frame["non_routine_licence"] = (
        _blank_to_na(frame["non_routine_licence_y_or_n"])
        .str.upper()
        .map({"Y": True, "N": False})
        .astype("boolean")
    )

    return frame


def _event_id(prefix: str, values: list[object]) -> str:
    canonical = "|".join("" if pd.isna(value) else str(value) for value in values)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:20]
    return f"{prefix}_{digest}"


def curate_casing_failures(frame: pd.DataFrame) -> pd.DataFrame:
    """Create one row per reported casing-failure event."""
    frame = _canonicalize_licence(_prepare_source(frame))

    frame = frame.rename(
        columns={
            "current_licence_status": "licence_status_current",
            "orig_ba_code": "original_ba_code",
            "failure_top_depth_mkb": "failure_top_depth_m_kb",
            "failure_depth_bottom_mkb": "failure_bottom_depth_m_kb",
        }
    )

    frame["detection_date"] = _parse_date(frame["detection_date"], ("%b %d, %Y",))
    frame["report_date"] = _parse_date(frame["report_date"], ("%b %d, %Y",))
    frame["reported_resolution_date"] = _parse_date(
        frame["reported_resolution_date"], ("%b %d, %Y",)
    )
    frame["final_drill_date"] = _parse_date(frame["final_drill_date"], ("%b %d, %Y",))
    frame["failure_top_depth_m_kb"] = _to_float(frame["failure_top_depth_m_kb"])
    frame["failure_bottom_depth_m_kb"] = _to_float(frame["failure_bottom_depth_m_kb"])

    frame["detection_before_final_drill"] = (
        frame["detection_date"].notna()
        & frame["final_drill_date"].notna()
        & (frame["detection_date"] < frame["final_drill_date"])
    ).astype("boolean")
    frame["resolution_before_detection"] = (
        frame["reported_resolution_date"].notna()
        & frame["detection_date"].notna()
        & (frame["reported_resolution_date"] < frame["detection_date"])
    ).astype("boolean")

    frame.insert(
        len(PROVENANCE_COLUMNS) + 7,
        "event_id",
        [
            _event_id(
                "casing",
                [
                    row.licence_key,
                    row.detection_date,
                    row.report_date,
                    row.failure_type,
                    row.failure_top_depth_m_kb,
                    row.failure_bottom_depth_m_kb,
                ],
            )
            for row in frame.itertuples(index=False)
        ],
    )
    return frame


def curate_vent_flow_gas_migration(frame: pd.DataFrame) -> pd.DataFrame:
    """Create one row per reported vent-flow or gas-migration event."""
    frame = _canonicalize_licence(_prepare_source(frame))

    frame = frame.rename(
        columns={
            "current_licence_status": "licence_status_current",
            "original_ba_id": "original_ba_code",
            "type": "event_type",
            "flow_rate_m3_day": "flow_rate_m3_per_day",
            "source_depth_mkb": "source_depth_m_kb",
            "ground_water_base_mkb": "groundwater_base_m_kb",
        }
    )

    vent_formats = ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y")
    frame["report_date"] = _parse_date(frame["report_date"], vent_formats)
    frame["resolution_date"] = _parse_date(frame["resolution_date"], vent_formats)
    frame["flow_rate_m3_per_day"] = _to_float(frame["flow_rate_m3_per_day"])
    frame["stabilized_shut_in_pressure_kpa"] = _to_float(
        frame["stabilized_shut_in_pressure_kpa"]
    )
    frame["source_depth_m_kb"] = _to_float(frame["source_depth_m_kb"])
    frame["groundwater_base_m_kb"] = _to_float(frame["groundwater_base_m_kb"])

    frame["resolution_before_report"] = (
        frame["resolution_date"].notna()
        & frame["report_date"].notna()
        & (frame["resolution_date"] < frame["report_date"])
    ).astype("boolean")

    frame.insert(
        len(PROVENANCE_COLUMNS) + 7,
        "event_id",
        [
            _event_id(
                "vent",
                [
                    row.licence_key,
                    row.report_date,
                    row.event_type,
                    row.classification,
                    row.flow_substance,
                ],
            )
            for row in frame.itertuples(index=False)
        ],
    )
    return frame


# -----------------------------------------------------------------------------
# Cross-source summaries and quality checks
# -----------------------------------------------------------------------------

def _event_summary(
    wells: pd.DataFrame,
    casing: pd.DataFrame,
    vent: pd.DataFrame,
) -> pd.DataFrame:
    """Create one summary row per valid canonical AER licence key."""
    base_columns = [
        "licence_key",
        "licence_id",
        "licence_prefix",
        "licence_sequence",
        "licence_suffix",
        "licence_number",
    ]

    base = (
        wells.dropna(subset=["licence_key"])[base_columns]
        .drop_duplicates(subset=["licence_key"])
        .copy()
    )

    casing_summary = (
        casing.dropna(subset=["licence_key"])
        .groupby("licence_key", as_index=False)
        .agg(
            casing_failure_count=("event_id", "count"),
            first_casing_failure_date=("detection_date", "min"),
            latest_casing_failure_date=("detection_date", "max"),
        )
    )

    vent_summary = (
        vent.dropna(subset=["licence_key"])
        .groupby("licence_key", as_index=False)
        .agg(
            vent_flow_gas_migration_count=("event_id", "count"),
            first_vent_flow_gas_migration_date=("report_date", "min"),
            latest_vent_flow_gas_migration_date=("report_date", "max"),
        )
    )

    output = base.merge(casing_summary, how="left", on="licence_key")
    output = output.merge(vent_summary, how="left", on="licence_key")

    output["casing_failure_count"] = (
        output["casing_failure_count"].fillna(0).astype("Int64")
    )
    output["vent_flow_gas_migration_count"] = (
        output["vent_flow_gas_migration_count"].fillna(0).astype("Int64")
    )
    output["has_casing_failure"] = output["casing_failure_count"] > 0
    output["has_vent_flow_gas_migration"] = (
        output["vent_flow_gas_migration_count"] > 0
    )
    output["has_integrity_event"] = (
        output["has_casing_failure"] | output["has_vent_flow_gas_migration"]
    )

    return output


def _join_quality(
    wells: pd.DataFrame,
    casing: pd.DataFrame,
    vent: pd.DataFrame,
) -> dict[str, Any]:
    """Measure licence parsing quality and event-to-inventory join coverage."""
    well_keys = set(wells["licence_key"].dropna().astype(str))

    def stats(frame: pd.DataFrame) -> dict[str, int]:
        valid = frame["licence_key"].dropna().astype(str)
        invalid_count = int(frame["licence_key"].isna().sum())

        return {
            "rows": int(len(frame)),
            # Keep the old JSON field name for compatibility with v0.3.
            "rows_with_invalid_licence_number": invalid_count,
            "rows_with_invalid_licence_key": invalid_count,
            "unique_wells": int(valid.nunique()),
            "rows_matching_inventory": int(valid.isin(well_keys).sum()),
            "rows_not_matching_inventory": int((~valid.isin(well_keys)).sum()),
        }

    valid_well_keys = wells.loc[wells["licence_key"].notna(), "licence_key"]
    duplicate_well_keys = int(valid_well_keys.duplicated().sum())
    invalid_inventory_count = int(wells["licence_key"].isna().sum())

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "inventory": {
            "rows": int(len(wells)),
            # Keep the old JSON field name for compatibility with v0.3.
            "rows_with_invalid_licence_number": invalid_inventory_count,
            "rows_with_invalid_licence_key": invalid_inventory_count,
            "duplicate_canonical_licence_numbers": duplicate_well_keys,
            "duplicate_canonical_licence_keys": duplicate_well_keys,
            "unique_wells": int(valid_well_keys.nunique()),
        },
        "casing_failures": stats(casing),
        "vent_flow_gas_migration": stats(vent),
        "quality_flags": {
            "casing_detection_before_final_drill": int(
                casing["detection_before_final_drill"].fillna(False).sum()
            ),
            "casing_resolution_before_detection": int(
                casing["resolution_before_detection"].fillna(False).sum()
            ),
            "vent_resolution_before_report": int(
                vent["resolution_before_report"].fillna(False).sum()
            ),
        },
    }


# -----------------------------------------------------------------------------
# Public pipeline entry point
# -----------------------------------------------------------------------------

def curate_alberta(processed_root: Path, curated_root: Path) -> dict[str, Any]:
    """Build the first relational Alberta research layer from three AER sources."""
    paths = {
        "inventory": processed_root / "aer_well_licence_inventory" / "latest.csv",
        "casing": processed_root / "aer_well_casing_failures" / "latest.csv",
        "vent": processed_root / "aer_vent_flow_gas_migration" / "latest.csv",
    }

    wells = curate_well_inventory(_read_processed(paths["inventory"]))
    casing = curate_casing_failures(_read_processed(paths["casing"]))
    vent = curate_vent_flow_gas_migration(_read_processed(paths["vent"]))
    summary = _event_summary(wells, casing, vent)
    quality = _join_quality(wells, casing, vent)

    destination = curated_root / "alberta"
    destination.mkdir(parents=True, exist_ok=True)

    outputs = {
        "wells": destination / "wells.csv",
        "casing_failure_events": destination / "casing_failure_events.csv",
        "vent_flow_gas_migration_events": destination / "vent_flow_gas_migration_events.csv",
        "well_integrity_summary": destination / "well_integrity_summary.csv",
        "join_quality": destination / "join_quality.json",
    }

    wells.to_csv(outputs["wells"], index=False, date_format="%Y-%m-%d")
    casing.to_csv(outputs["casing_failure_events"], index=False, date_format="%Y-%m-%d")
    vent.to_csv(
        outputs["vent_flow_gas_migration_events"], index=False, date_format="%Y-%m-%d"
    )
    summary.to_csv(outputs["well_integrity_summary"], index=False, date_format="%Y-%m-%d")
    outputs["join_quality"].write_text(
        json.dumps(quality, indent=2, sort_keys=True), encoding="utf-8"
    )

    return {
        "wells_rows": int(len(wells)),
        "casing_event_rows": int(len(casing)),
        "vent_event_rows": int(len(vent)),
        "summary_rows": int(len(summary)),
        "output_directory": str(destination),
        "join_quality": quality,
    }