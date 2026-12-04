"""Bundled demo structures the public workbench may serve by id.

Callers reference these by ``fixture_id``. The server path stays internal
and is never accepted as a client-supplied filesystem path.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

FIXTURES_DIR_ENV = "PSF_FIXTURES_DIR"


@dataclass(frozen=True)
class DemoFixture:
    """One explicitly bundled structure."""

    fixture_id: str
    filename: str
    format: str
    description: str


# Ids are the public contract. Filenames are resolved only on the server.
DEMO_FIXTURES: tuple[DemoFixture, ...] = (
    DemoFixture(
        fixture_id="hiv1-protease-wt-1sdt",
        filename="1sdt.cif",
        format="mmcif",
        description="Bundled HIV-1 protease WT complex with MK1 (RCSB 1SDT).",
    ),
    DemoFixture(
        fixture_id="hiv1-protease-v82a-1sdv",
        filename="1sdv.cif",
        format="mmcif",
        description="Bundled HIV-1 protease V82A complex with MK1 (RCSB 1SDV).",
    ),
)


def default_fixtures_dir() -> Path:
    """Locate bundled example structures for this checkout or image."""
    configured = os.environ.get(FIXTURES_DIR_ENV, "").strip()
    if configured:
        return Path(configured)
    packaged = Path(__file__).resolve().parents[3] / "examples" / "data"
    cwd_examples = Path.cwd() / "examples" / "data"
    for candidate in (packaged, cwd_examples):
        if candidate.is_dir():
            return candidate
    return packaged


def resolve_demo_fixtures(directory: Path | None = None) -> dict[str, Path]:
    """Map fixture ids to files that exist inside *directory*.

    Missing files are omitted. A fixture id whose file is not in the
    directory is unknown to the API rather than looked up elsewhere.
    """
    root = (directory if directory is not None else default_fixtures_dir()).resolve()
    found: dict[str, Path] = {}
    if not root.is_dir():
        return found
    for spec in DEMO_FIXTURES:
        candidate = (root / spec.filename).resolve()
        if not candidate.is_file():
            continue
        if root not in candidate.parents:
            continue
        found[spec.fixture_id] = candidate
    return found


def demo_fixture_index() -> dict[str, DemoFixture]:
    """Public catalog metadata, keyed by fixture id."""
    return {spec.fixture_id: spec for spec in DEMO_FIXTURES}
