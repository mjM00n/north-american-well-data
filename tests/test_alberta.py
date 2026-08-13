from pathlib import Path

import pandas as pd

from na_well_data.alberta import (
    curate_alberta,
    curate_casing_failures,
    curate_vent_flow_gas_migration,
    curate_well_inventory,
    normalize_aer_licence_number,
)


def test_normalize_aer_licence_number() -> None:
    assert normalize_aer_licence_number("W 0319903") == "0319903"
    assert normalize_aer_licence_number(" 0005406") == "0005406"
    assert normalize_aer_licence_number("W,939") == "0000939"
    assert normalize_aer_licence_number("") is None
    assert normalize_aer_licence_number("F 12345") is None


def test_curate_user_sample_rows() -> None:
    inventory = pd.DataFrame(
        {
            "source_id": ["aer_well_licence_inventory"],
            "source_jurisdiction": ["CA-AB"],
            "source_retrieved_at": ["2026-08-13T15:37:23+00:00"],
            "source_raw_sha256": ["abc"],
            "01_licence_number": ["W 0319903"],
            "02_company_name": ["439 Oil Corp.(A098)"],
            "03_latitude": ["55.393903"],
            "04_longitude": ["-118.540011"],
            "05_surface_location": ["08-09-074-04W6"],
            "06_energy_development_category_type": ["140"],
            "07_rating_level": ["J"],
            "08_licence_status": ["Abandoned"],
            "09_licence_status_date": ["30 Jan 2015"],
            "10_non_routine_licence_y_or_n": ["N"],
            "11_non_routine_status": [""],
        }
    )
    result = curate_well_inventory(inventory)
    assert result.loc[0, "licence_number"] == "0319903"
    assert result.loc[0, "licence_id"] == "W 0319903"
    assert result.loc[0, "licence_status_date"].strftime("%Y-%m-%d") == "2015-01-30"
    assert bool(result.loc[0, "non_routine_licence"]) is False


def test_quality_flags_from_user_examples() -> None:
    casing = pd.DataFrame(
        {
            "source_id": ["aer_well_casing_failures"],
            "source_jurisdiction": ["CA-AB"],
            "source_retrieved_at": ["2026-08-13T15:35:42+00:00"],
            "source_raw_sha256": ["def"],
            "01_licence_number": [" 0034631"],
            "02_current_licence_status": ["Abandoned"],
            "03_licensee_name": ["Ovintiv Canada ULC (0026)"],
            "04_orig_ba_code": ["0L31"],
            "05_surface_location": ["14-25-115-06W6"],
            "06_detection_date": ["Apr 02, 1993"],
            "07_report_date": ["Apr 02, 1993"],
            "08_report_status": ["Closed"],
            "09_failure_type": ["Hole"],
            "10_failure_top_depth_mkb": ["905"],
            "11_failure_depth_bottom_mkb": [""],
            "12_reported_resolution": ["Cement Squeeze/Plug"],
            "13_reported_resolution_date": ["Apr 05, 1993"],
            "14_steam_scheme_type": [""],
            "15_connection_type": [""],
            "16_final_drill_date": ["Nov 18, 2001"],
        }
    )
    casing_result = curate_casing_failures(casing)
    assert casing_result.loc[0, "licence_number"] == "0034631"
    assert bool(casing_result.loc[0, "detection_before_final_drill"]) is True

    vent = pd.DataFrame(
        {
            "source_id": ["aer_vent_flow_gas_migration"],
            "source_jurisdiction": ["CA-AB"],
            "source_retrieved_at": ["2026-08-13T15:35:57+00:00"],
            "source_raw_sha256": ["ghi"],
            "01_report_date": ["1/25/1996 00:00:00"],
            "02_licence_number": ["W 0123230"],
            "03_current_licence_status": ["Cancelled"],
            "04_surface_location": ["07-20-045-07W4"],
            "05_bottom_location": [""],
            "06_original_ba_id": ["0BP8"],
            "07_licensee_at_reporting": ["Obsidian Energy Ltd. (0BP8)"],
            "08_type": ["Vent Flow"],
            "09_classification": ["Non Serious"],
            "10_flow_substance": ["Gas"],
            "11_flow_rate_m3_day": [""],
            "12_stabilized_shut_in_pressure_kpa": [""],
            "13_source_depth_mkb": ["0"],
            "14_ground_water_base_mkb": ["0"],
            "15_resolution_date": ["12/7/1994 00:00:00"],
            "16_reported_resolution": ["Problem Repaired"],
        }
    )
    vent_result = curate_vent_flow_gas_migration(vent)
    assert vent_result.loc[0, "licence_number"] == "0123230"
    assert bool(vent_result.loc[0, "resolution_before_report"]) is True


def test_curate_alberta_writes_relational_outputs(tmp_path: Path) -> None:
    processed = tmp_path / "processed"
    curated = tmp_path / "curated"

    inventory_dir = processed / "aer_well_licence_inventory"
    casing_dir = processed / "aer_well_casing_failures"
    vent_dir = processed / "aer_vent_flow_gas_migration"
    for directory in (inventory_dir, casing_dir, vent_dir):
        directory.mkdir(parents=True)

    inventory_dir.joinpath("latest.csv").write_text(
        "source_id,source_jurisdiction,source_retrieved_at,source_raw_sha256,01_licence_number,02_company_name,03_latitude,04_longitude,05_surface_location,06_energy_development_category_type,07_rating_level,08_licence_status,09_licence_status_date,10_non_routine_licence_y_or_n,11_non_routine_status\n"
        "aer_well_licence_inventory,CA-AB,2026-08-13T15:37:23+00:00,abc,W 0005406,Imperial Oil,53,-113,05-20-047-27W4,140,J,Abandoned,30 Jan 2015,N,\n",
        encoding="utf-8",
    )
    casing_dir.joinpath("latest.csv").write_text(
        "source_id,source_jurisdiction,source_retrieved_at,source_raw_sha256,01_licence_number,02_current_licence_status,03_licensee_name,04_orig_ba_code,05_surface_location,06_detection_date,07_report_date,08_report_status,09_failure_type,10_failure_top_depth_mkb,11_failure_depth_bottom_mkb,12_reported_resolution,13_reported_resolution_date,14_steam_scheme_type,15_connection_type,16_final_drill_date\n"
        'aer_well_casing_failures,CA-AB,2026-08-13T15:35:42+00:00,def, 0005406,Abandoned,Imperial Oil,0007,05-20-047-27W4,"Apr 01, 1996","May 15, 1997",Closed,Hole,779,,Casing Patch,"Aug 15, 1996",,,"Dec 08, 1952"\n',
        encoding="utf-8",
    )
    vent_dir.joinpath("latest.csv").write_text(
        "source_id,source_jurisdiction,source_retrieved_at,source_raw_sha256,01_report_date,02_licence_number,03_current_licence_status,04_surface_location,05_bottom_location,06_original_ba_id,07_licensee_at_reporting,08_type,09_classification,10_flow_substance,11_flow_rate_m3_day,12_stabilized_shut_in_pressure_kpa,13_source_depth_mkb,14_ground_water_base_mkb,15_resolution_date,16_reported_resolution\n"
        'aer_vent_flow_gas_migration,CA-AB,2026-08-13T15:35:57+00:00,ghi,1/29/1996 00:00:00,W 0005406,Cancelled,05-20-047-27W4,,0007,Imperial Oil,Vent Flow,Serious,Gas,0,0,0,0,1/29/1996 00:00:00,Died Out\n',
        encoding="utf-8",
    )

    result = curate_alberta(processed, curated)
    assert result["wells_rows"] == 1
    assert result["casing_event_rows"] == 1
    assert result["vent_event_rows"] == 1
    assert (curated / "alberta" / "well_integrity_summary.csv").exists()
    assert result["join_quality"]["casing_failures"]["rows_not_matching_inventory"] == 0
    assert result["join_quality"]["vent_flow_gas_migration"]["rows_not_matching_inventory"] == 0
