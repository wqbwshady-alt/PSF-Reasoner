"""Analysis input contracts."""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import Field, model_validator

from psf_reasoner.schemas.common import Direction, ScientificModel

MUTATION_PATTERN = re.compile(r"^(?P<wild>[A-Z])(?P<number>[1-9][0-9]*)(?P<icode>[A-Z]?)(?P<mutant>[A-Z])$")
MULTI_MUTATION_SEPARATOR = re.compile(r"[/+]")


class StructureFormat(StrEnum):
    AUTO = "auto"
    PDB = "pdb"
    MMCIF = "mmcif"


class StructureInput(ScientificModel):
    path: str | None = Field(default=None, min_length=1)
    upload_id: str | None = Field(default=None, min_length=1, max_length=128)
    format: StructureFormat = StructureFormat.AUTO
    model_index: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def require_path_or_upload_id(self) -> StructureInput:
        if self.path is None and self.upload_id is None:
            raise ValueError("at least one of 'path' or 'upload_id' is required")
        return self


class LigandSpec(ScientificModel):
    identifier: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_.+-]+$")
    chain: str | None = Field(default=None, min_length=1, max_length=4)
    residue_number: int | None = None


class MutationSpec(ScientificModel):
    notation: str = Field(pattern=r"^[A-Z][1-9][0-9]*[A-Z]?[A-Z]$")
    chain: str | None = Field(default=None, min_length=1, max_length=4)
    wild_type: str = ""
    residue_number: int = 0
    insertion_code: str | None = None
    mutant: str = ""

    @model_validator(mode="before")
    @classmethod
    def parse_notation(cls, data: object) -> object:
        if not isinstance(data, dict) or "notation" not in data:
            return data
        match = MUTATION_PATTERN.fullmatch(str(data["notation"]).upper())
        if match is None:
            return data
        parsed = dict(data)
        parsed["notation"] = str(data["notation"]).upper()
        parsed["wild_type"] = match.group("wild")
        parsed["residue_number"] = int(match.group("number"))
        parsed["insertion_code"] = match.group("icode") or None
        parsed["mutant"] = match.group("mutant")
        return parsed


class PhenotypeSpec(ScientificModel):
    name: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_]*$")
    direction: Direction = Direction.INCREASE
    description: str | None = None


class SuppliedExternalPrediction(ScientificModel):
    """A caller-supplied external predictor result.

    ``direction`` is the affinity effect, not the sign of an arbitrary score:
    ``decrease`` means the tool reports weaker ligand binding, ``increase``
    means tighter ligand binding, and ``unknown`` is not used to assign a
    resistance class. The value stays sandboxed evidence.
    """

    tool_name: str = Field(min_length=1, max_length=64)
    method: str = Field(min_length=1)
    result_value: float
    result_unit: str = Field(min_length=1, max_length=32)
    direction: Direction = Direction.UNKNOWN
    tool_version: str = ""
    limitations: tuple[str, ...] = ()
    result_kind: str = Field(default="external_score", min_length=1, max_length=64)


class AnalysisMode(StrEnum):
    FORWARD = "forward"
    REVERSE = "reverse"
    BIDIRECTIONAL = "bidirectional"


def parse_multi_mutations(notation: str) -> list[MutationSpec]:
    """Parse a multi-mutation notation like 'V82A/I84V' or 'V82A+L90M'.

    Each individual mutation is validated against MUTATION_PATTERN.
    Returns a list of MutationSpec objects, one per mutation.
    """
    parts = MULTI_MUTATION_SEPARATOR.split(notation.upper().strip())
    if len(parts) <= 1:
        # Try as single mutation
        match = MUTATION_PATTERN.fullmatch(notation.upper().strip())
        if match:
            return [MutationSpec(notation=notation.upper().strip())]
        return []

    results = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        match = MUTATION_PATTERN.fullmatch(part)
        if match:
            results.append(MutationSpec(notation=part))
    return results if results else []


class AnalysisRequest(ScientificModel):
    structure: StructureInput
    mutant_structure: StructureInput | None = None
    ligand: LigandSpec
    mutation: MutationSpec | None = None
    phenotype: PhenotypeSpec | None = None
    study_context: str | None = None
    # Optional comparison partner. Presence alone does not establish a class.
    substrate_structure: StructureInput | None = None
    endogenous_ligand: LigandSpec | None = None
    external_predictions: tuple[SuppliedExternalPrediction, ...] = ()

    @model_validator(mode="after")
    def require_reasoning_anchor(self) -> AnalysisRequest:
        if self.mutation is None and self.phenotype is None:
            raise ValueError("at least one of mutation or phenotype is required")
        return self

    @property
    def mode(self) -> AnalysisMode:
        if self.mutation is not None and self.phenotype is not None:
            return AnalysisMode.BIDIRECTIONAL
        if self.mutation is not None:
            return AnalysisMode.FORWARD
        return AnalysisMode.REVERSE
