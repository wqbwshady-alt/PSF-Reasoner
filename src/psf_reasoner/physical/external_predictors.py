"""Sandbox for external affinity predictors.

Installed tools are probed and skipped when they are not enabled or have no
result file. Caller-supplied results and an explicit FoldX output file become
computed evidence with tool name, method limits, and provenance. Nothing in
this module is labeled as a PSF binding free energy.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from psf_reasoner.identifiers import make_id
from psf_reasoner.schemas.common import CalibrationStatus, Direction, Provenance, ProvenanceKind
from psf_reasoner.schemas.evidence import (
    EvidenceStatus,
    EvidenceType,
    ExternalPredictorRecord,
    Measurement,
    PhysicalEvidence,
)
from psf_reasoner.schemas.inputs import AnalysisRequest, SuppliedExternalPrediction
from psf_reasoner.schemas.report import ExternalPredictorStatus

_NOT_PSF = "Sandboxed external predictor output. Not a PSF binding free energy and not a calibrated ΔΔG."

# tool name -> candidate executables. Empty means the tool is not run locally.
_LOCAL_BINARIES: dict[str, tuple[str, ...]] = {
    "foldx": ("foldx",),
    "rosetta": ("rosetta_scripts", "score_jd2"),
    "prempli": (),
    "mcsm-lig": (),
}


class ExternalPredictorEvidenceProvider:
    """Collect sandboxed external results. Missing tools contribute nothing."""

    def collect(self, request: AnalysisRequest) -> tuple[PhysicalEvidence, ...]:
        evidence = [_from_supplied(request, item) for item in request.external_predictions]
        foldx = _foldx_output_evidence(request)
        if foldx is not None:
            evidence.append(foldx)
        return tuple(evidence)


def probe_external_predictors(request: AnalysisRequest | None = None) -> tuple[ExternalPredictorStatus, ...]:
    """Record availability without inventing a score for a tool that did not run."""
    supplied = set()
    if request is not None:
        supplied = {item.tool_name.strip().lower() for item in request.external_predictions}
    statuses: list[ExternalPredictorStatus] = []
    for tool_name, binaries in _LOCAL_BINARIES.items():
        available = _binary_available(tool_name, binaries)
        invoked = tool_name in supplied or (tool_name == "foldx" and _foldx_output_path() is not None)
        statuses.append(
            ExternalPredictorStatus(
                tool_name=tool_name,
                available=available,
                invoked=invoked,
                note=_status_note(tool_name, available, invoked, binaries),
            )
        )
    return tuple(statuses)


def parse_foldx_output(path: Path) -> tuple[float, str, Direction] | None:
    """Read one explicit FoldX result. Ambiguous files are skipped."""
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return None
    if path.suffix.lower() == ".json":
        payload = json.loads(text)
        if "value" not in payload:
            return None
        unit = str(payload.get("unit") or "kcal/mol")
        direction = Direction(str(payload.get("direction") or Direction.UNKNOWN.value))
        return float(payload["value"]), unit, direction
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]
    if len(lines) != 1:
        return None
    parts = lines[0].split()
    if not parts:
        return None
    value = float(parts[0])
    unit = parts[1] if len(parts) > 1 else "kcal/mol"
    direction = Direction(parts[2]) if len(parts) > 2 else Direction.UNKNOWN
    return value, unit, direction


def _from_supplied(
    request: AnalysisRequest,
    supplied: SuppliedExternalPrediction,
) -> PhysicalEvidence:
    mutation = request.mutation.notation if request.mutation is not None else "none"
    limitations = (_NOT_PSF, *supplied.limitations, "PSF does not recalibrate this tool.")
    return _evidence(
        mutation=mutation,
        ligand=request.ligand.identifier,
        tool_name=supplied.tool_name,
        tool_version=supplied.tool_version or "unspecified",
        method=supplied.method,
        value=supplied.result_value,
        unit=supplied.result_unit,
        direction=supplied.direction,
        limitations=limitations,
        source_note="caller-supplied external result",
    )


def _foldx_output_evidence(request: AnalysisRequest) -> PhysicalEvidence | None:
    path = _foldx_output_path()
    if path is None:
        return None
    try:
        parsed = parse_foldx_output(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    if parsed is None:
        return None
    value, unit, direction = parsed
    mutation = request.mutation.notation if request.mutation is not None else "none"
    return _evidence(
        mutation=mutation,
        ligand=request.ligand.identifier,
        tool_name="foldx",
        tool_version="output-file",
        method=f"Imported FoldX result file {path.name}. The file was not recomputed by PSF.",
        value=value,
        unit=unit,
        direction=direction,
        limitations=(
            _NOT_PSF,
            "FoldX empirical energies depend on its version, repair protocol, and prepared structure.",
            "A positive FoldX ΔΔG is the tool's own score, not a PSF binding free energy.",
        ),
        source_note=str(path),
    )


def _evidence(
    *,
    mutation: str,
    ligand: str,
    tool_name: str,
    tool_version: str,
    method: str,
    value: float,
    unit: str,
    direction: Direction,
    limitations: tuple[str, ...],
    source_note: str,
) -> PhysicalEvidence:
    slug = _slug(tool_name)
    record = ExternalPredictorRecord(
        tool_name=tool_name,
        tool_version=tool_version,
        method=method,
        limitations=limitations,
    )
    return PhysicalEvidence(
        id=make_id("evidence", "external", slug, mutation, ligand, f"{value:g}", unit),
        title=f"External {tool_name} output (sandboxed)",
        description=(
            f"{tool_name} reported {value:g} {unit} (affinity direction={direction.value}). "
            "This is external computed evidence. It is not a PSF-Reasoner binding free energy "
            "and it is not a calibrated ΔΔG."
        ),
        evidence_type=EvidenceType.ENERGY_COMPONENT,
        status=EvidenceStatus.COMPUTED,
        entities=(mutation, ligand, tool_name),
        measurement=Measurement(
            name=f"external_{slug}_score",
            value=value,
            unit=unit,
            direction=direction,
        ),
        confidence=0.45,
        provenance=(
            Provenance(
                kind=ProvenanceKind.COMPUTATION,
                source=tool_name,
                method=method,
                parameters={"origin": source_note, "unit": unit},
                notes=_NOT_PSF,
            ),
        ),
        limitations=limitations,
        calibration_status=CalibrationStatus.HEURISTIC,
        external_predictor=record,
    )


def _foldx_output_path() -> Path | None:
    if os.environ.get("PSF_FOLDX") != "1":
        return None
    raw = os.environ.get("PSF_FOLDX_OUTPUT", "").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_file():
        return None
    return path


def _binary_available(tool_name: str, binaries: tuple[str, ...]) -> bool:
    if tool_name == "foldx":
        override = os.environ.get("PSF_FOLDX_PATH", "").strip()
        if override and Path(override).is_file():
            return True
    if tool_name == "rosetta":
        override = os.environ.get("PSF_ROSETTA_PATH", "").strip()
        if override and Path(override).is_file():
            return True
    return any(shutil.which(binary) is not None for binary in binaries)


def _status_note(tool_name: str, available: bool, invoked: bool, binaries: tuple[str, ...]) -> str:
    if invoked:
        return (
            f"{tool_name} contributed a sandboxed result. "
            "The number is external computed evidence, not a PSF binding free energy."
        )
    if not binaries:
        return (
            f"{tool_name} is not bundled and was not called. "
            "Supply a result on the request to record it as sandboxed evidence."
        )
    if not available:
        return f"{tool_name} is not installed. Skipped; no score was invented."
    if tool_name == "foldx":
        return (
            "FoldX is installed but no result was imported. "
            "Set PSF_FOLDX=1 and PSF_FOLDX_OUTPUT to a result file to record a sandboxed score. "
            "BuildModel, when enabled separately, produces a mutant model, not a PSF ΔΔG."
        )
    return f"{tool_name} is installed but was not run. Skipped; no score was invented."


def _slug(tool_name: str) -> str:
    cleaned = "".join(character.lower() if character.isalnum() else "_" for character in tool_name)
    return "_".join(part for part in cleaned.split("_") if part) or "tool"
