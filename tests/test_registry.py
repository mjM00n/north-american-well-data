from pathlib import Path

from na_well_data.registry import load_sources


def test_repository_registry_loads() -> None:
    root = Path(__file__).resolve().parents[1]
    sources = load_sources(root / "config" / "sources.yaml")

    assert "aer_well_licence_inventory" in sources
    assert "aer_well_casing_failures" in sources
    assert "aer_vent_flow_gas_migration" in sources
    assert "aer_general_well_data" in sources
    assert all(source.format == "csv" for source in sources.values())
    assert (
        sources["aer_general_well_data"].download_method
        == "tableau_csv_query"
    )
    assert sources["aer_general_well_data"].enabled is False
