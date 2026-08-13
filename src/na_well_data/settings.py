from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class ProjectRootNotFoundError(RuntimeError):
    """Raised when the repository root cannot be located."""


def find_project_root(start: Path | None = None) -> Path:
    """Find the nearest parent directory containing pyproject.toml."""
    configured_root = os.getenv("WELL_DATA_ROOT")
    if configured_root:
        root = Path(configured_root).expanduser().resolve()
        if not (root / "pyproject.toml").exists():
            raise ProjectRootNotFoundError(
                f"WELL_DATA_ROOT does not contain pyproject.toml: {root}"
            )
        return root

    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "pyproject.toml").exists():
            return candidate

    raise ProjectRootNotFoundError(
        "Could not find pyproject.toml. Run the command from inside the repository "
        "or set WELL_DATA_ROOT."
    )


@dataclass(frozen=True)
class ProjectPaths:
    root: Path
    registry: Path
    raw: Path
    processed: Path
    curated: Path

    @classmethod
    def from_root(cls, root: Path) -> "ProjectPaths":
        return cls(
            root=root,
            registry=root / "config" / "sources.yaml",
            raw=root / "data" / "raw",
            processed=root / "data" / "processed",
            curated=root / "data" / "curated",
        )
