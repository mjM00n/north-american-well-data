from pathlib import Path

from na_well_data.settings import find_project_root


def test_find_project_root_from_nested_directory() -> None:
    root = Path(__file__).resolve().parents[1]
    nested = root / "src" / "na_well_data"
    assert find_project_root(nested) == root
